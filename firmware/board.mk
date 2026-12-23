# Invoke from the repository root: make -f firmware/board.mk
.DEFAULT_GOAL := all
TARGET := g2_h723
OUT := firmware/build/board
OBJ := $(OUT)/obj
VENDOR := firmware/vendor
CC := arm-none-eabi-gcc
OBJCOPY := arm-none-eabi-objcopy
HAL := $(VENDOR)/stm32h7xx_hal_driver
USB := $(VENDOR)/stm32_mw_usb_device
CMSIS := $(VENDOR)/cmsis_device_h7
CPU := -mcpu=cortex-m7 -mthumb -mfpu=fpv5-d16 -mfloat-abi=hard
INC := -Ifirmware/include -I$(VENDOR)/cmsis_core/CMSIS/Core/Include -I$(CMSIS)/Include -I$(HAL)/Inc -I$(USB)/Core/Inc -I$(USB)/Class/CDC/Inc
CFLAGS := $(CPU) $(INC) -DSTM32H723xx -DUSE_HAL_DRIVER -DUSE_PWR_LDO_SUPPLY -O2 -g3 -std=gnu11 -ffunction-sections -fdata-sections -fno-common -MMD -MP -Wall -Wextra
HAL_MODULES := stm32h7xx_hal stm32h7xx_hal_cortex stm32h7xx_hal_rcc stm32h7xx_hal_rcc_ex stm32h7xx_hal_pwr stm32h7xx_hal_pwr_ex stm32h7xx_hal_gpio stm32h7xx_hal_tim stm32h7xx_hal_tim_ex stm32h7xx_hal_pcd stm32h7xx_hal_pcd_ex stm32h7xx_ll_usb stm32h7xx_hal_dma stm32h7xx_hal_dma_ex
SOURCES := firmware/src/g2.c firmware/src/main.c firmware/src/app.c firmware/src/pwm.c firmware/src/stm32h7xx_it.c firmware/src/syscalls.c firmware/src/usbd_conf.c firmware/src/usbd_cdc_if.c firmware/src/usbd_desc.c $(addprefix $(HAL)/Src/,$(addsuffix .c,$(HAL_MODULES))) $(filter-out %_template.c,$(wildcard $(USB)/Core/Src/*.c)) $(USB)/Class/CDC/Src/usbd_cdc.c $(CMSIS)/Source/Templates/system_stm32h7xx_singlecore.c
ASM := $(CMSIS)/Source/Templates/gcc/startup_stm32h723xx.s
OBJECTS := $(addprefix $(OBJ)/,$(notdir $(SOURCES:.c=.o))) $(OBJ)/startup_stm32h723xx.o
vpath %.c $(sort $(dir $(SOURCES)))
vpath %.s $(dir $(ASM))
.PHONY: all
all: $(OUT)/$(TARGET).bin
$(OBJ):
	mkdir -p "$@"
$(OBJ)/%.o: %.c | $(OBJ)
	$(CC) $(CFLAGS) -c "$<" -o "$@"
$(OBJ)/%.o: %.s | $(OBJ)
	$(CC) $(CPU) -c "$<" -o "$@"
$(OUT)/$(TARGET).elf: $(OBJECTS) firmware/linker/STM32H723VGTx_FLASH.ld
	$(CC) $(CPU) $(OBJECTS) -specs=nano.specs -u _printf_float -Tfirmware/linker/STM32H723VGTx_FLASH.ld -Wl,--gc-sections,--print-memory-usage,-Map=$(OUT)/$(TARGET).map -lm -lc -o "$@"
	arm-none-eabi-size "$@"
$(OUT)/$(TARGET).bin: $(OUT)/$(TARGET).elf
	$(OBJCOPY) -O binary -S "$<" "$@"
-include $(OBJECTS:.o=.d)
