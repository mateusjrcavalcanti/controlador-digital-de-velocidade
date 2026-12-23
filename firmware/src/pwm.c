/**
 * pwm.c — PWM de 1 kHz em TIM15_CH1 (PA2) + habilitação da ponte em PA1.
 *
 * Interface física (docs/firmware.md):
 *   PA2 (TIM15_CH1, AF4) -> Q1-Q2 (BC547, não inversor, 3,3->5 V) -> J1 N2
 *   PA1 (GPIO saída)     -> Q3-Q4 (BC547, não inversor, 3,3->5 V) -> J1 P1
 *
 * Ambos iniciam em nível lógico baixo (seguro) antes de entregar PA2 ao TIM15.
 * TIM15 é de 16 bits (ARR <= 65535), logo o prescaler é calculado dinamicamente
 * a partir do clock real de APB2.
 */
#include "pwm.h"
#include <math.h>
#include "board.h"
#include "board_config.h"


static TIM_HandleTypeDef htim15;
static uint32_t s_arr;

static void bridge_fixed_write(uint8_t on)
{
#if CFG_BRIDGE_FIXED_ACTIVE_HIGH
    GPIO_PinState st = on ? GPIO_PIN_SET : GPIO_PIN_RESET;
#else
    GPIO_PinState st = on ? GPIO_PIN_RESET : GPIO_PIN_SET;
#endif
    HAL_GPIO_WritePin(BRIDGE_FIXED_PORT, BRIDGE_FIXED_PIN, st);
}

void pwm_init(void)
{
    GPIO_InitTypeDef g = {0};
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_TIM15_CLK_ENABLE();

    /* 1) Estado seguro ANTES de tudo: PA1 e PA2 em nível baixo (ponte desligada). */
    bridge_fixed_write(0);
#if CFG_PWM_ACTIVE_HIGH
    HAL_GPIO_WritePin(PWM_PORT, PWM_PIN, GPIO_PIN_RESET);
#else
    HAL_GPIO_WritePin(PWM_PORT, PWM_PIN, GPIO_PIN_SET);
#endif
    g.Mode = GPIO_MODE_OUTPUT_PP;
    g.Pull = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    g.Pin = BRIDGE_FIXED_PIN | PWM_PIN;
    HAL_GPIO_Init(GPIOA, &g);

    /* 2) TIM15 (16 bits): escolhe menor prescaler que garanta ARR <= 65535. */
    uint32_t tclk = board_tim_apb2_clk();
    uint32_t ticks = tclk / CFG_PWM_FREQ_HZ;
    if (ticks < 2u) ticks = 2u;
    uint32_t psc = (ticks + 65535u) / 65536u;   /* divisor = psc */
    if (psc < 1u) psc = 1u;
    s_arr = (ticks / psc) - 1u;
    if (s_arr > 65535u) s_arr = 65535u;

    htim15.Instance = PWM_TIMER;
    htim15.Init.Prescaler = psc - 1u;
    htim15.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim15.Init.Period = s_arr;
    htim15.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;
    htim15.Init.RepetitionCounter = 0;
    htim15.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_ENABLE;
    HAL_TIM_PWM_Init(&htim15);

    TIM_OC_InitTypeDef oc = {0};
    oc.OCMode = TIM_OCMODE_PWM1;
    oc.Pulse = 0;
#if CFG_PWM_ACTIVE_HIGH
    oc.OCPolarity = TIM_OCPOLARITY_HIGH;
#else
    oc.OCPolarity = TIM_OCPOLARITY_LOW;
#endif
    oc.OCFastMode = TIM_OCFAST_DISABLE;
    oc.OCIdleState = TIM_OCIDLESTATE_RESET;
    HAL_TIM_PWM_ConfigChannel(&htim15, &oc, TIM_CHANNEL_1);

    /* 3) Só agora entrega PA2 ao TIM15 (duty 0). */
    g.Pin = PWM_PIN;
    g.Mode = GPIO_MODE_AF_PP;
    g.Pull = GPIO_NOPULL;
    g.Speed = GPIO_SPEED_FREQ_LOW;
    g.Alternate = PWM_AF;
    HAL_GPIO_Init(PWM_PORT, &g);

    PWM_TIMER->CCMR1 &= ~TIM_CCMR1_OC1PE;
    HAL_TIM_PWM_Start(&htim15, TIM_CHANNEL_1);   /* ativa MOE em TIM15->BDTR */
}

void pwm_set_duty(float duty_pct)
{
    float d = fminf(100.0f, fmaxf(0.0f, duty_pct));
    uint32_t ccr = (uint32_t)(d * (float)(s_arr + 1u) / 100.0f + 0.5f);
    if (ccr > s_arr + 1u) ccr = s_arr + 1u;
    PWM_TIMER->CCR1 = ccr;   /* OC1 preload disabled: apply within this timer interrupt. */
}

void pwm_enable_bridge(uint8_t on)
{
    if (!on) {
        PWM_TIMER->CCR1 = 0u;
    }
    bridge_fixed_write(on);
}
