/**
 * usbd_desc.c — Descritores USB do dispositivo CDC do G2.
 */
#include "usbd_core.h"
#include "usbd_desc.h"
#include "usbd_conf.h"

#define USBD_VID                0x0483U   /* STMicroelectronics */
#define USBD_PID                0x5740U   /* Virtual COM Port */
#define USBD_LANGID_STRING      1033U
#define USBD_MANUFACTURER_STR   "UNIVASF G2"
#define USBD_PRODUCT_STR        "G2 H723 Controle Digital"
#define USBD_CONFIG_STR         "CDC Config"
#define USBD_INTERFACE_STR      "CDC Interface"

#define USB_SIZ_STRING_SERIAL   0x1AU
#define DEVICE_ID1              (UID_BASE)
#define DEVICE_ID2              (UID_BASE + 0x4U)
#define DEVICE_ID3              (UID_BASE + 0x8U)

static uint8_t *dev_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *langid_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *mfc_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *product_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *serial_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *config_desc(USBD_SpeedTypeDef speed, uint16_t *length);
static uint8_t *iface_desc(USBD_SpeedTypeDef speed, uint16_t *length);

USBD_DescriptorsTypeDef G2_Desc = {
    dev_desc, langid_desc, mfc_desc, product_desc, serial_desc, config_desc, iface_desc,
};

__ALIGN_BEGIN static uint8_t s_dev_desc[USB_LEN_DEV_DESC] __ALIGN_END = {
    0x12, USB_DESC_TYPE_DEVICE,
    0x00, 0x02,                 /* bcdUSB 2.00 */
    0x02, 0x02, 0x00,           /* classe CDC */
    USB_MAX_EP0_SIZE,
    LOBYTE(USBD_VID), HIBYTE(USBD_VID),
    LOBYTE(USBD_PID), HIBYTE(USBD_PID),
    0x00, 0x01,                 /* bcdDevice 1.00 */
    USBD_IDX_MFC_STR, USBD_IDX_PRODUCT_STR, USBD_IDX_SERIAL_STR,
    USBD_MAX_NUM_CONFIGURATION
};

__ALIGN_BEGIN static uint8_t s_langid[USB_LEN_LANGID_STR_DESC] __ALIGN_END = {
    USB_LEN_LANGID_STR_DESC, USB_DESC_TYPE_STRING,
    LOBYTE(USBD_LANGID_STRING), HIBYTE(USBD_LANGID_STRING)
};

__ALIGN_BEGIN static uint8_t s_str[USBD_MAX_STR_DESC_SIZ] __ALIGN_END;
__ALIGN_BEGIN static uint8_t s_serial[USB_SIZ_STRING_SERIAL] __ALIGN_END = {
    USB_SIZ_STRING_SERIAL, USB_DESC_TYPE_STRING,
};

static uint8_t *dev_desc(USBD_SpeedTypeDef speed, uint16_t *length)
{
    (void)speed; *length = sizeof(s_dev_desc); return s_dev_desc;
}

static uint8_t *langid_desc(USBD_SpeedTypeDef speed, uint16_t *length)
{
    (void)speed; *length = sizeof(s_langid); return s_langid;
}

static uint8_t *str(const char *s, uint16_t *length)
{
    USBD_GetString((uint8_t *)s, s_str, length);
    return s_str;
}

static uint8_t *mfc_desc(USBD_SpeedTypeDef speed, uint16_t *length)     { (void)speed; return str(USBD_MANUFACTURER_STR, length); }
static uint8_t *product_desc(USBD_SpeedTypeDef speed, uint16_t *length) { (void)speed; return str(USBD_PRODUCT_STR, length); }
static uint8_t *config_desc(USBD_SpeedTypeDef speed, uint16_t *length)  { (void)speed; return str(USBD_CONFIG_STR, length); }
static uint8_t *iface_desc(USBD_SpeedTypeDef speed, uint16_t *length)   { (void)speed; return str(USBD_INTERFACE_STR, length); }

static void int_to_unicode(uint32_t value, uint8_t *pbuf, uint8_t len)
{
    for (uint8_t i = 0; i < len; i++) {
        uint8_t nib = (uint8_t)(value >> 28);
        pbuf[2U * i] = (nib < 0xAU) ? (uint8_t)(nib + '0') : (uint8_t)(nib + 'A' - 10U);
        pbuf[2U * i + 1U] = 0U;
        value <<= 4;
    }
}

static uint8_t *serial_desc(USBD_SpeedTypeDef speed, uint16_t *length)
{
    (void)speed;
    uint32_t s0 = *(uint32_t *)DEVICE_ID1;
    uint32_t s1 = *(uint32_t *)DEVICE_ID2;
    uint32_t s2 = *(uint32_t *)DEVICE_ID3;
    s0 += s2;
    if (s0 != 0U) {
        int_to_unicode(s0, &s_serial[2], 8U);
        int_to_unicode(s1, &s_serial[18], 4U);
    }
    *length = USB_SIZ_STRING_SERIAL;
    return s_serial;
}
