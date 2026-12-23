/**
 * app.h — Laço de controle em tempo real e interpretador de comandos.
 */
#ifndef APP_H
#define APP_H

#include <stdint.h>

typedef enum { MODE_IDLE = 0, MODE_OL = 1, MODE_CL = 2 } run_mode_t;

void app_init(void);        /* configura TIM6 (período Ts) e o estado inicial */
void app_poll(void);        /* chamado continuamente no laço principal */
run_mode_t app_mode(void);

#endif /* APP_H */
