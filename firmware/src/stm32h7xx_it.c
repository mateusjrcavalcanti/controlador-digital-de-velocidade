/**
 * stm32h7xx_it.c — Tratadores de exceções do Cortex-M7 e SysTick.
 *
 * Em caso de falha grave (HardFault/MemManage/BusFault/UsageFault), os pinos
 * da ponte H (PA1 e PA2) e o CCR1 do TIM15 são zerados imediatamente.
 */
#include "stm32h7xx_hal.h"
#include "board.h"

static void safe_shutdown(void)
{
    GPIOA->BSRR = (uint32_t)(BRIDGE_FIXED_PIN | PWM_PIN) << 16u;
    if (RCC->APB2ENR & RCC_APB2ENR_TIM15EN) {
        PWM_TIMER->CCR1 = 0u;
        PWM_TIMER->BDTR &= ~TIM_BDTR_MOE;
    }
}

void NMI_Handler(void)
{
    safe_shutdown();
    while (1) { }
}

void HardFault_Handler(void)
{
    safe_shutdown();
    while (1) { }
}

void MemManage_Handler(void)
{
    safe_shutdown();
    while (1) { }
}

void BusFault_Handler(void)
{
    safe_shutdown();
    while (1) { }
}

void UsageFault_Handler(void)
{
    safe_shutdown();
    while (1) { }
}

void SysTick_Handler(void)
{
    HAL_IncTick();
}
