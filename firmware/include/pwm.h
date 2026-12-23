/**
 * pwm.h — Acionamento da ponte H do PICDEM (um sentido de rotação).
 */
#ifndef PWM_H
#define PWM_H

#include <stdint.h>

/* Coloca TODOS os pinos da ponte em estado seguro e configura o PWM (duty 0). */
void pwm_init(void);
/* duty em % [0,100] (é limitado internamente). */
void pwm_set_duty(float duty_pct);
/* Liga/desliga o braço fixo da ponte H. Desligar também zera o PWM. */
void pwm_enable_bridge(uint8_t on);

#endif /* PWM_H */
