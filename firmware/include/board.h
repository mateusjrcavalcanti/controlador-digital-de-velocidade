/**
 * board.h — Mapeamento de pinos da WeAct STM32H723VGT6 para o projeto G2.
 * Documentado em docs/firmware.md e docs/SPEC_APLICACAO_CONTROLE_DIGITAL_G2.md
 * (interface via protoboard com a PICDEM DM163029).
 */
#ifndef BOARD_H
#define BOARD_H

#include "stm32h7xx_hal.h"

/* LED de status da placa WeAct (PE3). */
#define LED_PORT            GPIOE
#define LED_PIN             GPIO_PIN_3

/* PWM do motor: TIM15_CH1 em PA2 (AF4) -> conversor BC547 Q1-Q2 -> J1 N2. */
#define PWM_TIMER           TIM15
#define PWM_PORT            GPIOA
#define PWM_PIN             GPIO_PIN_2
#define PWM_AF              GPIO_AF4_TIM15

/* Controle fixo da ponte H: PA1 (GPIO saída) -> conversor BC547 Q3-Q4 -> J1 P1. */
#define BRIDGE_FIXED_PORT   GPIOA
#define BRIDGE_FIXED_PIN    GPIO_PIN_1

/* Sensor óptico: TIM2_CH1 (32 bits) em PA0 (AF1), GPIO_NOPULL <- divisor R1/R2 <- J7 Optical. */
#define ENC_PORT            GPIOA
#define ENC_PIN             GPIO_PIN_0
#define ENC_AF              GPIO_AF1_TIM2

/* USB OTG HS com PHY FS interno: PA11 (DM) / PA12 (DP). */
#define USB_PORT            GPIOA
#define USB_PINS            (GPIO_PIN_11 | GPIO_PIN_12)
#define USB_AF              GPIO_AF10_OTG1_FS

/* Endereço do bootloader de sistema DFU (AN2606, STM32H72x/H73x). */
#define SYSMEM_BOOT_ADDR    0x1FF09800u

/* Helpers de clock real dos timers (implementados em main.c). */
uint32_t board_tim_apb1_clk(void);
uint32_t board_tim_apb2_clk(void);

#endif /* BOARD_H */
