/**
 * usbd_cdc_if.c — Implementação da interface CDC (porta serial virtual).
 */
#include "usbd_cdc_if.h"
#include "usbd_core.h"
#include "usbd_desc.h"

USBD_HandleTypeDef hUsbDevice;

#define RX_RING_SIZE 1024u

static uint8_t s_rx_pkt[CDC_DATA_FS_MAX_PACKET_SIZE];
static uint8_t s_rx_ring[RX_RING_SIZE];
static volatile uint32_t s_rx_head, s_rx_tail;
static volatile uint8_t  s_dtr;
static volatile uint32_t s_dtr_drops;
static volatile uint32_t s_rx_overflow;
static USBD_CDC_LineCodingTypeDef s_line = { 115200, 0, 0, 8 };

static int8_t cdc_init(void)
{
    USBD_CDC_SetTxBuffer(&hUsbDevice, NULL, 0);
    USBD_CDC_SetRxBuffer(&hUsbDevice, s_rx_pkt);
    return USBD_OK;
}

static int8_t cdc_deinit(void)
{
    s_dtr = 0;
    return USBD_OK;
}

static int8_t cdc_control(uint8_t cmd, uint8_t *pbuf, uint16_t length)
{
    (void)length;
    switch (cmd) {
    case CDC_SET_LINE_CODING:
        s_line.bitrate = (uint32_t)(pbuf[0] | (pbuf[1] << 8) | (pbuf[2] << 16) | (pbuf[3] << 24));
        s_line.format = pbuf[4];
        s_line.paritytype = pbuf[5];
        s_line.datatype = pbuf[6];
        break;
    case CDC_GET_LINE_CODING:
        pbuf[0] = (uint8_t)(s_line.bitrate);
        pbuf[1] = (uint8_t)(s_line.bitrate >> 8);
        pbuf[2] = (uint8_t)(s_line.bitrate >> 16);
        pbuf[3] = (uint8_t)(s_line.bitrate >> 24);
        pbuf[4] = s_line.format;
        pbuf[5] = s_line.paritytype;
        pbuf[6] = s_line.datatype;
        break;
    case CDC_SET_CONTROL_LINE_STATE: {
        USBD_SetupReqTypedef *req = (USBD_SetupReqTypedef *)pbuf;
        uint8_t dtr = (uint8_t)(req->wValue & 0x0001U);
        if (s_dtr && !dtr) s_dtr_drops++;
        s_dtr = dtr;
        break;
    }
    default:
        break;
    }
    return USBD_OK;
}

static int8_t cdc_receive(uint8_t *buf, uint32_t *len)
{
    for (uint32_t i = 0; i < *len; i++) {
        uint32_t next = (s_rx_head + 1u) % RX_RING_SIZE;
        if (next == s_rx_tail) { s_rx_overflow++; break; }              /* cheio: descarta o resto */
        s_rx_ring[s_rx_head] = buf[i];
        s_rx_head = next;
    }
    USBD_CDC_SetRxBuffer(&hUsbDevice, s_rx_pkt);
    USBD_CDC_ReceivePacket(&hUsbDevice);
    return USBD_OK;
}

static int8_t cdc_tx_cplt(uint8_t *buf, uint32_t *len, uint8_t epnum)
{
    (void)buf; (void)len; (void)epnum;
    return USBD_OK;
}

USBD_CDC_ItfTypeDef G2_CDC_fops = { cdc_init, cdc_deinit, cdc_control, cdc_receive, cdc_tx_cplt };

void usb_device_init(void)
{
    USBD_Init(&hUsbDevice, &G2_Desc, DEVICE_FS);
    USBD_RegisterClass(&hUsbDevice, &USBD_CDC);
    USBD_CDC_RegisterInterface(&hUsbDevice, &G2_CDC_fops);
    USBD_Start(&hUsbDevice);
}

uint8_t CDC_TxReady(void)
{
    if (hUsbDevice.dev_state != USBD_STATE_CONFIGURED) return 0;
    USBD_CDC_HandleTypeDef *h = (USBD_CDC_HandleTypeDef *)hUsbDevice.pClassData;
    if (h == NULL) return 0;
    return h->TxState == 0U;
}

uint8_t CDC_Transmit(uint8_t *buf, uint16_t len)
{
    if (!CDC_TxReady()) return USBD_BUSY;
    USBD_CDC_SetTxBuffer(&hUsbDevice, buf, len);
    return USBD_CDC_TransmitPacket(&hUsbDevice);
}

uint32_t CDC_Read(uint8_t *dst, uint32_t max)
{
    uint32_t n = 0;
    while (n < max && s_rx_tail != s_rx_head) {
        dst[n++] = s_rx_ring[s_rx_tail];
        s_rx_tail = (s_rx_tail + 1u) % RX_RING_SIZE;
    }
    return n;
}

uint8_t  CDC_HostDTR(void)      { return s_dtr; }
uint32_t CDC_DTRDropCount(void) { return s_dtr_drops; }

uint32_t CDC_RxOverflowCount(void) { return s_rx_overflow; }
