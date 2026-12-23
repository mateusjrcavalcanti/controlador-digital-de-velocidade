/* STM32H723VGT6 adapter: TIM2 capture, TIM6 scheduler and deferred USB CDC. */
#include "g2.h"
#include "board.h"
#include "app.h"
#include "pwm.h"
#include "usbd_cdc_if.h"
#include <stdio.h>
#include <string.h>
#include <math.h>
#include <stdatomic.h>

static G2 controller;
static char line[512];
static unsigned length;
static bool overflow;
static uint32_t dtr_drops, rx_overflows;
static TIM_HandleTypeDef capture_timer, control_timer;
static char tx[512]; /* Must stay unchanged until the USB completion callback. */
static bool boot_pending;
static uint32_t boot_at;
extern void boot_request_dfu(void);

static void apply(float duty, bool enable) {
    if (!enable) pwm_enable_bridge(0);
    pwm_set_duty(enable ? duty*100.0f : 0.0f);
    if (enable) pwm_enable_bridge(1);
}
static bool sampling(float seconds) {
    uint32_t us=(uint32_t)lroundf(seconds*1000000.0f);
    if (us<1000 || us>1000000) return false;
    /* TIM6 is 16 bits: choose a counter divider that can represent this Ts. */
    uint32_t divider=(us+65535u)/65536u;
    uint32_t ticks=(us+divider/2)/divider;
    float actual=(float)(ticks*divider)*1e-6f;
    if (fabsf(actual-seconds)>fmaxf(2e-6f, seconds*.0001f)) return false;
    uint32_t timer_clk=board_tim_apb1_clk();
    TIM6->CR1 &= ~TIM_CR1_CEN;
    TIM6->PSC = (timer_clk/1000000u)*divider-1u;
    TIM6->ARR = ticks-1u;
    TIM6->EGR = TIM_EGR_UG;
    TIM6->SR = 0; TIM6->CNT=0;
    TIM6->CR1 |= TIM_CR1_CEN;
    return true;
}
static uint32_t enter_critical(void) {
    uint32_t mask=__get_PRIMASK(); __disable_irq(); return mask;
}
static void leave_critical(uint32_t mask) { __set_PRIMASK(mask); }
static void stop(void) {
    uint32_t mask=enter_critical(); g2_stop(&controller); leave_critical(mask);
}
void app_init(void) {
    __HAL_RCC_GPIOA_CLK_ENABLE(); __HAL_RCC_TIM2_CLK_ENABLE(); __HAL_RCC_TIM6_CLK_ENABLE();
    g2_init(&controller, (G2Board){apply,sampling});
    if (!atomic_is_lock_free(&controller.head)) { while (1) {} }
    GPIO_InitTypeDef pin={0}; pin.Pin=ENC_PIN; pin.Mode=GPIO_MODE_AF_PP;
    pin.Pull=GPIO_NOPULL; pin.Speed=GPIO_SPEED_FREQ_LOW; pin.Alternate=ENC_AF;
    HAL_GPIO_Init(ENC_PORT, &pin);
    capture_timer.Instance=TIM2;
    capture_timer.Init.Prescaler=board_tim_apb1_clk()/1000000u-1u;
    capture_timer.Init.CounterMode=TIM_COUNTERMODE_UP;
    capture_timer.Init.Period=0xFFFFFFFFu;
    capture_timer.Init.ClockDivision=TIM_CLOCKDIVISION_DIV4;
    HAL_TIM_IC_Init(&capture_timer);
    TIM_IC_InitTypeDef ic={0}; ic.ICPolarity=TIM_ICPOLARITY_RISING;
    ic.ICSelection=TIM_ICSELECTION_DIRECTTI; ic.ICPrescaler=TIM_ICPSC_DIV1; ic.ICFilter=6;
    HAL_TIM_IC_ConfigChannel(&capture_timer,&ic,TIM_CHANNEL_1);
    HAL_NVIC_SetPriority(TIM2_IRQn,0,0); HAL_NVIC_EnableIRQ(TIM2_IRQn);
    HAL_TIM_IC_Start_IT(&capture_timer,TIM_CHANNEL_1);
    control_timer.Instance=TIM6;
    control_timer.Init.Prescaler=board_tim_apb1_clk()/1000000u-1u;
    control_timer.Init.CounterMode=TIM_COUNTERMODE_UP; control_timer.Init.Period=19999;
    control_timer.Init.AutoReloadPreload=TIM_AUTORELOAD_PRELOAD_DISABLE;
    HAL_TIM_Base_Init(&control_timer);
    HAL_NVIC_SetPriority(TIM6_DAC_IRQn,0,0); HAL_NVIC_EnableIRQ(TIM6_DAC_IRQn);
    HAL_TIM_Base_Start_IT(&control_timer);
}
void TIM2_IRQHandler(void) {
    if (TIM2->SR & TIM_SR_CC1IF) {
        uint32_t captured=TIM2->CCR1;
        TIM2->SR = ~(TIM_SR_CC1OF|TIM_SR_UIF);
        g2_capture(&controller,captured);
    }
}
void TIM6_DAC_IRQHandler(void) {
    TIM6->SR = ~TIM_SR_UIF;
    g2_tick(&controller,TIM2->CNT);
}
run_mode_t app_mode(void) {
    if (controller.mode==G2_OPEN_LOOP) return MODE_OL;
    if (controller.mode==G2_CLOSED_LOOP) return MODE_CL;
    return MODE_IDLE;
}
void app_poll(void) {
    uint32_t drops=CDC_DTRDropCount(), rx=CDC_RxOverflowCount();
    if (drops!=dtr_drops || rx!=rx_overflows) {
        stop(); length=0; overflow=false; dtr_drops=drops; rx_overflows=rx;
    }
    if (boot_pending) {
        stop();
        if (HAL_GetTick()-boot_at>150) boot_request_dfu();
        return;
    }
    if (!CDC_HostDTR()) {
        stop(); G2Sample discarded; while (g2_pop(&controller,&discarded)) {}
        return;
    }
    if (!CDC_TxReady()) return; /* Never overwrite an in-flight USB TX buffer. */
    uint8_t byte;
    while (CDC_Read(&byte,1)) {
        if (byte=='\r') continue;
        if (byte=='\n') {
            line[length]='\0';
            unsigned id=0; char command[40]={0}, extra;
            bool boot = !overflow && sscanf(line,"%u %39s %c",&id,command,&extra)==2 && strcmp(command,"BOOT")==0;
            if (boot && controller.mode==G2_IDLE) {
                snprintf(tx,sizeof(tx),"{\"id\":%u,\"ok\":true}\n",id);
                boot_pending=true; boot_at=HAL_GetTick();
            } else {
                uint32_t mask=enter_critical();
                g2_command(&controller,overflow?"":line,TIM2->CNT,tx,sizeof(tx));
                leave_critical(mask);
            }
            length=0; overflow=false;
            CDC_Transmit((uint8_t*)tx,(uint16_t)strlen(tx));
            return;
        }
        if (length+1<sizeof(line)) line[length++]=(char)byte;
        else { overflow=true; stop(); }
    }
    G2Sample sample;
    if (g2_pop(&controller,&sample)) {
        int n=snprintf(tx,sizeof(tx),"DATA,%lu,%.6f,%.6g,%.6g,%.7g,%u,%lu,%.8g,%.7g,%.7g,%u\n",
            (unsigned long)sample.k,sample.t,(double)sample.r,(double)sample.y,(double)sample.u,
            sample.sat?1:0,(unsigned long)sample.count,(double)sample.period,
            (double)sample.u_controller,(double)sample.disturbance,sample.startup?1:0);
        if (n>0 && (unsigned)n<sizeof(tx)) CDC_Transmit((uint8_t*)tx,(uint16_t)n);
    }
}
