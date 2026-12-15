# Native checks need only a C99 compiler and Python 3.
# Use "make cmsis" or supply CUBE=... pointing at a local STM32CubeH7 tree.
CC ?= cc
CROSS ?= arm-none-eabi-
OUT ?= build
CUBE ?= $(OUT)/cmsis
CORE = control.c wire.c
WARN = -Wall -Wextra -Werror
CPU = -mcpu=cortex-m7 -mthumb -mfpu=fpv5-d16 -mfloat-abi=hard
INCLUDES = -isystem $(CUBE)/Drivers/CMSIS/Include -isystem $(CUBE)/Drivers/CMSIS/Device/ST/STM32H7xx/Include
CFLAGS_ARM = -std=c11 $(WARN) -Os $(CPU) $(INCLUDES) -DSTM32H743xx -ffreestanding -fno-builtin -ffunction-sections -fdata-sections

.PHONY: check arm
check:
	mkdir -p $(OUT)
	$(CC) -std=c99 -O2 $(WARN) -pedantic -I. $(CORE) ../validation/check.c -o $(OUT)/check
	$(OUT)/check
	python3 ../validation/test_protocol.py
	python3 ../validation/test_closed_loop.py
arm:
	test -f "$(CUBE)/Drivers/CMSIS/Device/ST/STM32H7xx/Include/stm32h743xx.h"
	mkdir -p $(OUT)
	$(CROSS)gcc $(CFLAGS_ARM) $(CORE) target.c startup.c -nostdlib -T h743.ld -Wl,--gc-sections,-Map=$(OUT)/hm.map -lgcc -o $(OUT)/hm.elf
	$(CROSS)objcopy -O binary $(OUT)/hm.elf $(OUT)/hm.bin
	$(CROSS)size $(OUT)/hm.elf

# Optional download of pinned public headers into OUT, independent of the STM32 IDE.
.PHONY: cmsis
cmsis:
	mkdir -p "$(OUT)/cmsis"
	set -eu; cd "$(OUT)/cmsis"; \
	for h in cachel1_armv7.h cmsis_compiler.h cmsis_gcc.h cmsis_version.h core_cm7.h mpu_armv7.h; do \
	  curl -fsSL --retry 2 --create-dirs "https://raw.githubusercontent.com/ARM-software/CMSIS_5/5.9.0/CMSIS/Core/Include/$$h" -o "Drivers/CMSIS/Include/$$h"; \
	done; \
	for h in stm32h743xx.h system_stm32h7xx.h; do \
	  curl -fsSL --retry 2 --create-dirs "https://raw.githubusercontent.com/STMicroelectronics/cmsis-device-h7/v1.10.5/Include/$$h" -o "Drivers/CMSIS/Device/ST/STM32H7xx/Include/$$h"; \
	done; \
	sha256sum -c "$(CURDIR)/CMSIS.sha256"
