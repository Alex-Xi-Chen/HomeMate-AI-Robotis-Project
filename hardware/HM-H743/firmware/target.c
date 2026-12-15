/*
 * HomeMate HM-H743 VIT6. HSI64, no PLL or bus prescalers.
 * A single polling loop owns RX, control and TX. No DMA or interrupts.
 * Compile only against STM32H743xx CMSIS headers. Verify on an unloaded bench.
 */
#include "stm32h743xx.h"
#include "control.h"
#include "wire.h"

enum { TIMER_HZ = 64000000u, PERIOD_US = 5000u, PWM_COUNTS = TIMER_HZ / 20000u };
static TIM_TypeDef *const counter[4] = {TIM2, TIM3, TIM4, TIM1};
static const int encoder_sign[4] = {1, 1, 1, 1};
static const int driver_sign[4] = {1, 1, 1, 1};
static uint16_t prev[4];
static hm_controller ctrl;
static hm_rx receiver;
static uint8_t telemetry[HM_TELEMETRY_LEN];
static unsigned tx_index = HM_TELEMETRY_LEN;

static void gpio(GPIO_TypeDef *port, unsigned pin, unsigned mode, unsigned af, unsigned pull) {
    unsigned b = pin * 2u, a = (pin & 7u) * 4u, i = pin >> 3;
    port->PUPDR = (port->PUPDR & ~(3u << b)) | (pull << b);
    port->AFR[i] = (port->AFR[i] & ~(15u << a)) | (af << a);
    port->MODER = (port->MODER & ~(3u << b)) | (mode << b);
}

static void disable_outputs(void) {
    GPIOD->BSRR = (1u << 20);
    TIM8->BDTR = 0;
    TIM8->CCR1 = 0;
    TIM8->CCR2 = 0;
    TIM8->CCR3 = 0;
    TIM8->CCR4 = 0;
    TIM8->EGR = TIM_EGR_UG;
}

static void configure(void) {
    RCC->AHB4ENR |= RCC_AHB4ENR_GPIOAEN | RCC_AHB4ENR_GPIOBEN | RCC_AHB4ENR_GPIOCEN |
                    RCC_AHB4ENR_GPIODEN | RCC_AHB4ENR_GPIOEEN;
    RCC->APB1LENR |= RCC_APB1LENR_TIM2EN | RCC_APB1LENR_TIM3EN | RCC_APB1LENR_TIM4EN |
                     RCC_APB1LENR_TIM5EN | RCC_APB1LENR_USART3EN;
    RCC->APB2ENR |= RCC_APB2ENR_TIM1EN | RCC_APB2ENR_TIM8EN;
    (void)RCC->APB2ENR;
    __DSB();
    disable_outputs();
    GPIOD->BSRR = 0x1fu << 16;
    for (unsigned j = 0; j < 5; ++j)
        gpio(GPIOD, j, 1, 0, 2);
    /* Both fault-good and permission must be driven high externally. */
    gpio(GPIOD, 5, 0, 0, 2);
    gpio(GPIOD, 6, 0, 0, 2);
    /* Active-high limits, NC switches connect to GND while clear. */
    gpio(GPIOC, 0, 0, 0, 1);
    gpio(GPIOC, 1, 0, 0, 1);
    gpio(GPIOC, 4, 0, 0, 1);
    gpio(GPIOC, 5, 0, 0, 1);
    gpio(GPIOA, 0, 2, 1, 0);
    gpio(GPIOA, 1, 2, 1, 0);
    gpio(GPIOA, 6, 2, 2, 0);
    gpio(GPIOA, 7, 2, 2, 0);
    gpio(GPIOB, 6, 2, 2, 0);
    gpio(GPIOB, 7, 2, 2, 0);
    gpio(GPIOE, 9, 2, 1, 0);
    gpio(GPIOE, 11, 2, 1, 0);
    for (unsigned i = 0; i < 4; ++i) {
        TIM_TypeDef *t = counter[i];
        t->PSC = 0;
        t->ARR = 65535;
        t->CCMR1 = 0x3131; /* paired direct inputs; filter eight samples, fCK_INT */
        t->CCER = TIM_CCER_CC1E | TIM_CCER_CC2E;
        t->SMCR = 3; /* x4 quadrature */
        t->EGR = TIM_EGR_UG;
        t->CR1 = TIM_CR1_CEN;
        prev[i] = (uint16_t)t->CNT;
    }
    TIM8->PSC = 0;
    TIM8->ARR = PWM_COUNTS - 1;
    TIM8->CCMR1 = 0x6868; /* PWM1, preload */
    TIM8->CCMR2 = 0x6868;
    TIM8->CCER = 0x1111;
    TIM8->EGR = TIM_EGR_UG;
    TIM8->CR1 = TIM_CR1_ARPE | TIM_CR1_CEN;
    for (unsigned i = 6; i <= 9; ++i)
        gpio(GPIOC, i, 2, 3, 2);
    gpio(GPIOD, 8, 2, 7, 1);
    gpio(GPIOD, 9, 2, 7, 1);
    USART3->BRR = (TIMER_HZ + 57600u) / 115200u;
    USART3->CR1 = USART_CR1_FIFOEN | USART_CR1_RE | USART_CR1_TE | USART_CR1_UE;
    TIM5->PSC = 63;
    TIM5->ARR = 0xffffffffu;
    TIM5->EGR = TIM_EGR_UG;
    TIM5->CR1 = TIM_CR1_CEN;
    /* Independent watchdog. Nominal 50 ms at 32 kHz LSI, time varies with LSI. */
    IWDG1->KR = 0xcccc;
    IWDG1->KR = 0x5555;
    IWDG1->PR = 0;
    IWDG1->RLR = 399;
    while (IWDG1->SR) {
    }
    IWDG1->KR = 0xaaaa;
}

static hm_inputs sample(void) {
    uint32_t pc = GPIOC->IDR, pd = GPIOD->IDR;
    hm_inputs in = {.drive_ok = (pd & (1u << 6)) != 0,
                    .driver_fault = !(pd & (1u << 5)),
                    .home = {pc & 1u, (pc >> 1) & 1u},
                    .end = {(pc >> 4) & 1u, (pc >> 5) & 1u}};
    for (unsigned i = 0; i < 4; ++i) {
        uint16_t now = (uint16_t)counter[i]->CNT;
        int32_t n = (uint16_t)(now - prev[i]);
        in.delta[i] = (n >= 32768 ? n - 65536 : n) * encoder_sign[i];
        prev[i] = now;
    }
    return in;
}

static void actuate(void) {
    static uint8_t polarity;
    static uint16_t last[4];
    volatile uint32_t *ccr[4] = {&TIM8->CCR1, &TIM8->CCR2, &TIM8->CCR3, &TIM8->CCR4};
    /* Latch any loss of drive permission also seen between sample() and output. */
    uint32_t pd = GPIOD->IDR;
    if (ctrl.enable && (pd & 0x60u) != 0x60u) {
        hm_fault(&ctrl, ((pd & 0x40u) ? 0u : HM_INTERLOCK) | ((pd & 0x20u) ? 0u : HM_DRIVE));
    }
    if (!ctrl.enable) {
        disable_outputs();
        for (unsigned i = 0; i < 4; ++i)
            last[i] = 0;
        return;
    }
    for (unsigned i = 0; i < 4; ++i) {
        float duty = ctrl.output[i] * driver_sign[i];
        unsigned dir = duty < 0;
        uint16_t compare = (uint16_t)((dir ? -duty : duty) * PWM_COUNTS);
        if (compare && dir != ((polarity >> i) & 1u)) {
            /* First clear duty, only change direction after a full control interval
               at zero. The new PWM value will latch on the next update event. */
            if (last[i]) {
                compare = 0;
            } else {
                polarity ^= 1u << i;
                GPIOD->BSRR = 1u << (i + (dir ? 0 : 16));
            }
        }
        *ccr[i] = compare;
        last[i] = compare;
    }
    TIM8->BDTR = TIM_BDTR_MOE;
    GPIOD->BSRR = (1u << 4);
}

static void uart_service(void) {
    uint32_t sr = USART3->ISR;
    if (sr & (USART_ISR_ORE | USART_ISR_NE | USART_ISR_FE | USART_ISR_PE)) {
        USART3->ICR = USART_ICR_ORECF | USART_ICR_NECF | USART_ICR_FECF | USART_ICR_PECF;
        USART3->RQR = USART_RQR_RXFRQ;
        receiver.size = 0;
        disable_outputs();
        hm_fault(&ctrl, HM_UART);
        return;
    }
    if (sr & USART_ISR_RXNE_RXFNE) {
        hm_command c;
        if (hm_byte(&receiver, (uint8_t)USART3->RDR, &c) && hm_accept(&ctrl, &c)) {
            if (!ctrl.enable || c.op == HM_HOME) {
                if (ctrl.mode != HM_HOMING || ctrl.tick == ctrl.home_start)
                    disable_outputs();
            }
        }
    }
    if ((sr & USART_ISR_TXE_TXFNF) && tx_index < HM_TELEMETRY_LEN) {
        USART3->TDR = telemetry[tx_index++];
    }
}

void board_main(void) {
    configure();
    uint32_t next = TIM5->CNT + PERIOD_US;
    for (;;) {
        uint32_t elapsed = TIM5->CNT - next;
        if (elapsed < 0x80000000u) {
            if (elapsed > 500u) {
                disable_outputs();
                hm_fault(&ctrl, HM_TIMING);
                next += elapsed;
            }
            next += PERIOD_US;
            hm_step(&ctrl, sample());
            actuate();
            if ((ctrl.tick & 3u) == 0) {
                if (tx_index != HM_TELEMETRY_LEN) {
                    disable_outputs();
                    hm_fault(&ctrl, HM_UART);
                }
                hm_report(&ctrl, telemetry);
                tx_index = 0;
            }
            IWDG1->KR = 0xaaaa;
        }
        uart_service();
    }
}
