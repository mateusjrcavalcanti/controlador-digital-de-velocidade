/**
 * main.c — Inicialização da WeAct STM32H723VGT6 para o projeto G2.
 *
 * - Checa palavra mágica em .noinit para entrar no bootloader DFU (comando BOOT).
 * - Coloca PA1 e PA2 em nível baixo imediatamente no boot (segurança da ponte H).
 * - Configura LDO + VOS1, HSE 25 MHz -> PLL1 400 MHz (fallback seguro HSI 64 MHz)
 *   e HSI48 + CRS para os 48 MHz do USB OTG HS (modo FS interno).
 * - Inicializa PWM (TIM15_CH1, 1 kHz), encoder (TIM2_CH1, PA0), USB CDC e TIM6.
 */
#include "stm32h7xx_hal.h"
#include "board.h"
#include "board_config.h"
#include "pwm.h"

#include "usbd_cdc_if.h"
#include "app.h"

#define DFU_MAGIC 0xB007DF00u

__attribute__((section(".noinit"))) static uint32_t s_dfu_magic;

const char *g_clock_source = "HSI-64M";

static void jump_to_sysmem_dfu(void)
{
    uint32_t msp = *(volatile uint32_t *)SYSMEM_BOOT_ADDR;
    uint32_t entry = *(volatile uint32_t *)(SYSMEM_BOOT_ADDR + 4u);
    void (*bootloader)(void) = (void (*)(void))entry;

    __disable_irq();
    SysTick->CTRL = 0u;
    SysTick->LOAD = 0u;
    SysTick->VAL  = 0u;

    for (uint32_t i = 0; i < 8u; i++) {
        NVIC->ICER[i] = 0xFFFFFFFFu;
        NVIC->ICPR[i] = 0xFFFFFFFFu;
    }

    __HAL_RCC_SYSCFG_CLK_ENABLE();
    SCB->VTOR = SYSMEM_BOOT_ADDR;
    __DSB();
    __ISB();
    __set_MSP(msp);
    __enable_irq();
    bootloader();
    while (1) { }
}

void boot_request_dfu(void)
{
    pwm_enable_bridge(0);
    s_dfu_magic = DFU_MAGIC;
    __DSB();
    NVIC_SystemReset();
}

static void early_safe_outputs(void)
{
    __HAL_RCC_GPIOA_CLK_ENABLE();
    GPIOA->BSRR = (uint32_t)(BRIDGE_FIXED_PIN | PWM_PIN) << 16u;
    GPIO_InitTypeDef g = {0};
    g.Pin   = BRIDGE_FIXED_PIN | PWM_PIN;
    g.Mode  = GPIO_MODE_OUTPUT_PP;
    g.Pull  = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOA, &g);
}

static void led_init(void)
{
    __HAL_RCC_GPIOE_CLK_ENABLE();
    GPIO_InitTypeDef g = {0};
    g.Pin   = LED_PIN;
    g.Mode  = GPIO_MODE_OUTPUT_PP;
    g.Pull  = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(LED_PORT, &g);
    HAL_GPIO_WritePin(LED_PORT, LED_PIN, GPIO_PIN_RESET);
}

uint32_t board_tim_apb1_clk(void)
{
    uint32_t hclk  = HAL_RCC_GetHCLKFreq();
    uint32_t pclk1 = HAL_RCC_GetPCLK1Freq();
    return (pclk1 == hclk) ? pclk1 : (pclk1 * 2u);
}

uint32_t board_tim_apb2_clk(void)
{
    uint32_t hclk  = HAL_RCC_GetHCLKFreq();
    uint32_t pclk2 = HAL_RCC_GetPCLK2Freq();
    return (pclk2 == hclk) ? pclk2 : (pclk2 * 2u);
}

static void usb_clock_hsi48_crs_enable(void)
{
    RCC_OscInitTypeDef osc = {0};
    osc.OscillatorType = RCC_OSCILLATORTYPE_HSI48;
    osc.HSI48State     = RCC_HSI48_ON;
    osc.PLL.PLLState   = RCC_PLL_NONE;
    if (HAL_RCC_OscConfig(&osc) != HAL_OK) return;

    RCC_PeriphCLKInitTypeDef pclk = {0};
    pclk.PeriphClockSelection = RCC_PERIPHCLK_USB;
    pclk.UsbClockSelection    = RCC_USBCLKSOURCE_HSI48;
    (void)HAL_RCCEx_PeriphCLKConfig(&pclk);

    __HAL_RCC_CRS_CLK_ENABLE();
    RCC_CRSInitTypeDef crs = {0};
    crs.Prescaler             = RCC_CRS_SYNC_DIV1;
    crs.Source                = RCC_CRS_SYNC_SOURCE_USB1;
    crs.Polarity              = RCC_CRS_SYNC_POLARITY_RISING;
    crs.ReloadValue           = __HAL_RCC_CRS_RELOADVALUE_CALCULATE(48000000u, 1000u);
    crs.ErrorLimitValue       = RCC_CRS_ERRORLIMIT_DEFAULT;
    crs.HSI48CalibrationValue = RCC_CRS_HSI48CALIBRATION_DEFAULT;
    HAL_RCCEx_CRSConfig(&crs);
}

static void system_clock_config(void)
{
    HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY);
    __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);
    while (!__HAL_PWR_GET_FLAG(PWR_FLAG_VOSRDY)) { }

    /* Tentativa principal: HSE 25 MHz -> PLL1 (VCO 800 MHz, SYSCLK 400 MHz, HCLK 200 MHz, APB 100 MHz). */
    RCC_OscInitTypeDef osc = {0};
    osc.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    osc.HSEState       = RCC_HSE_ON;
    osc.PLL.PLLState   = RCC_PLL_ON;
    osc.PLL.PLLSource  = RCC_PLLSOURCE_HSE;
    osc.PLL.PLLM       = 5u;
    osc.PLL.PLLN       = 160u;
    osc.PLL.PLLP       = 2u;
    osc.PLL.PLLQ       = 8u;
    osc.PLL.PLLR       = 2u;
    osc.PLL.PLLRGE     = RCC_PLL1VCIRANGE_2;
    osc.PLL.PLLVCOSEL  = RCC_PLL1VCOWIDE;
    osc.PLL.PLLFRACN   = 0u;

    if (HAL_RCC_OscConfig(&osc) == HAL_OK) {
        RCC_ClkInitTypeDef clk = {0};
        clk.ClockType = RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_HCLK
                      | RCC_CLOCKTYPE_D1PCLK1 | RCC_CLOCKTYPE_PCLK1
                      | RCC_CLOCKTYPE_PCLK2 | RCC_CLOCKTYPE_D3PCLK1;
        clk.SYSCLKSource   = RCC_SYSCLKSOURCE_PLLCLK;
        clk.SYSCLKDivider  = RCC_SYSCLK_DIV1;
        clk.AHBCLKDivider  = RCC_HCLK_DIV2;
        clk.APB3CLKDivider = RCC_APB3_DIV2;
        clk.APB1CLKDivider = RCC_APB1_DIV2;
        clk.APB2CLKDivider = RCC_APB2_DIV2;
        clk.APB4CLKDivider = RCC_APB4_DIV2;

        if (HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_3) == HAL_OK) {
            g_clock_source = "HSE-PLL-400M";
            usb_clock_hsi48_crs_enable();
            return;
        }
    }

    /* Fallback seguro: HSI 64 MHz direto, divisores /1. */
    RCC_OscInitTypeDef hsi = {0};
    hsi.OscillatorType      = RCC_OSCILLATORTYPE_HSI;
    hsi.HSIState            = RCC_HSI_DIV1;
    hsi.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;
    hsi.PLL.PLLState        = RCC_PLL_NONE;
    (void)HAL_RCC_OscConfig(&hsi);

    RCC_ClkInitTypeDef clk = {0};
    clk.ClockType = RCC_CLOCKTYPE_SYSCLK | RCC_CLOCKTYPE_HCLK
                  | RCC_CLOCKTYPE_D1PCLK1 | RCC_CLOCKTYPE_PCLK1
                  | RCC_CLOCKTYPE_PCLK2 | RCC_CLOCKTYPE_D3PCLK1;
    clk.SYSCLKSource   = RCC_SYSCLKSOURCE_HSI;
    clk.SYSCLKDivider  = RCC_SYSCLK_DIV1;
    clk.AHBCLKDivider  = RCC_HCLK_DIV1;
    clk.APB3CLKDivider = RCC_APB3_DIV1;
    clk.APB1CLKDivider = RCC_APB1_DIV1;
    clk.APB2CLKDivider = RCC_APB2_DIV1;
    clk.APB4CLKDivider = RCC_APB4_DIV1;
    (void)HAL_RCC_ClockConfig(&clk, FLASH_LATENCY_1);

    g_clock_source = "HSI-64M";
    usb_clock_hsi48_crs_enable();
}

int main(void)
{
    if (s_dfu_magic == DFU_MAGIC) {
        s_dfu_magic = 0u;
        jump_to_sysmem_dfu();
    }

    /* Segurança elétrica imediata antes de qualquer configuração adicional. */
    early_safe_outputs();

    HAL_Init();
    system_clock_config();
    led_init();

    pwm_init();
    app_init();
    usb_device_init();

    uint32_t t_led = HAL_GetTick();
    while (1) {
        app_poll();

        run_mode_t m = app_mode();
        uint32_t half_period = (m == MODE_CL) ? 50u : (m == MODE_OL) ? 125u : 500u;
        uint32_t now = HAL_GetTick();
        if ((now - t_led) >= half_period) {
            t_led = now;
            HAL_GPIO_TogglePin(LED_PORT, LED_PIN);
        }
    }
}
