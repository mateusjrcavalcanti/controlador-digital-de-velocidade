/**
 * usbd_cdc_if.h — Porta serial virtual (USB CDC) do G2.
 */
#ifndef USBD_CDC_IF_H
#define USBD_CDC_IF_H

#include <stdint.h>
#include "usbd_cdc.h"

extern USBD_HandleTypeDef hUsbDevice;
extern USBD_CDC_ItfTypeDef G2_CDC_fops;

void     usb_device_init(void);
uint8_t  CDC_TxReady(void);                       /* 1 se pode transmitir agora */
uint8_t  CDC_Transmit(uint8_t *buf, uint16_t len);
/* Lê até max bytes recebidos do PC (buffer circular preenchido na ISR do USB). */
uint32_t CDC_Read(uint8_t *dst, uint32_t max);
uint8_t  CDC_HostDTR(void);                       /* estado do sinal DTR do PC */
/* Contador incrementado a cada queda de DTR (PC fechou a porta). */
uint32_t CDC_DTRDropCount(void);

uint32_t CDC_RxOverflowCount(void);

#endif /* USBD_CDC_IF_H */
