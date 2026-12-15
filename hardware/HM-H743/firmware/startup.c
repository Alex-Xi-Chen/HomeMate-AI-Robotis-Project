/* No vendor runtime. Boot from the reset clock configuration, no IRQ sources. */
#include "stm32h743xx.h"
#include <stddef.h>
#include <stdint.h>

extern uint32_t _stack_top, _data_start, _data_end, _data_image;
extern uint32_t _zero_start, _zero_end;
extern void board_main(void);
void Reset_Handler(void);

static void trap(void) {
    __disable_irq();
    GPIOD->BSRR = (1u << 20); /* drop drive permission */
    TIM8->BDTR = 0;
    for (;;) {
        __NOP();
    } /* hardware watchdog handles lockups */
}

typedef void (*handler)(void);
__attribute__((section(".vectors"), used)) const handler vectors[16] = {(handler)&_stack_top,
                                                                        Reset_Handler,
                                                                        trap,
                                                                        trap,
                                                                        trap,
                                                                        trap,
                                                                        trap,
                                                                        0,
                                                                        0,
                                                                        0,
                                                                        0,
                                                                        trap,
                                                                        trap,
                                                                        0,
                                                                        trap,
                                                                        trap};

/* Compiler-generated structure copies and initialization in freestanding mode. */
void *memcpy(void *dst, const void *src, size_t size) {
    unsigned char *out = dst;
    const unsigned char *in = src;
    while (size--)
        *out++ = *in++;
    return dst;
}
void *memset(void *dst, int value, size_t size) {
    unsigned char *out = dst;
    while (size--)
        *out++ = (unsigned char)value;
    return dst;
}

void Reset_Handler(void) {
    __disable_irq();
    SCB->VTOR = (uint32_t)vectors;
    SCB->CPACR |= 0xfu << 20;
    __DSB();
    __ISB();
    /* H743 with on-chip LDO and two external VCAP capacitors. */
    PWR->CR3 = (PWR->CR3 & ~0xffu) | PWR_CR3_LDOEN;
    while (!(PWR->CSR1 & PWR_CSR1_ACTVOSRDY)) {
    }
    uint32_t *src = &_data_image;
    for (uint32_t *p = &_data_start; p < &_data_end; ++p)
        *p = *src++;
    for (uint32_t *p = &_zero_start; p < &_zero_end; ++p)
        *p = 0;
    board_main();
    trap();
}
