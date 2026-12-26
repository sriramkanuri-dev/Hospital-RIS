/*
 * Diagnostic test for Renode v1.17.1 NRF52840_Timer behavior:
 *   - Verifies TIMER0 width (32-bit compare value 200000 > 65535),
 *     prescaler=4 (1 MHz), EVENTS_COMPARE[0], and real NVIC IRQ 8 ISR.
 */
#include <stdint.h>

#define REG32(a) (*(volatile uint32_t *)(a))

#define UART0_BASE             0x40002000u
#define UART0_TASKS_STARTTX    REG32(UART0_BASE + 0x008u)
#define UART0_TASKS_STOPTX     REG32(UART0_BASE + 0x00Cu)
#define UART0_EVENTS_ENDTX     REG32(UART0_BASE + 0x120u)
#define UART0_ENABLE           REG32(UART0_BASE + 0x500u)
#define UART0_BAUDRATE         REG32(UART0_BASE + 0x524u)
#define UART0_TXD_PTR          REG32(UART0_BASE + 0x544u)
#define UART0_TXD_MAXCNT       REG32(UART0_BASE + 0x548u)

#define TIMER0_BASE            0x40008000u
#define TIMER0_TASKS_START     REG32(TIMER0_BASE + 0x000u)
#define TIMER0_TASKS_STOP      REG32(TIMER0_BASE + 0x004u)
#define TIMER0_TASKS_CLEAR     REG32(TIMER0_BASE + 0x00Cu)
#define TIMER0_EVENTS_COMPARE0 REG32(TIMER0_BASE + 0x140u)
#define TIMER0_INTENSET        REG32(TIMER0_BASE + 0x304u)
#define TIMER0_MODE            REG32(TIMER0_BASE + 0x504u)
#define TIMER0_BITMODE         REG32(TIMER0_BASE + 0x508u)
#define TIMER0_PRESCALER       REG32(TIMER0_BASE + 0x510u)
#define TIMER0_CC0             REG32(TIMER0_BASE + 0x540u)

#define NVIC_ISER0             REG32(0xE000E100u)

extern uint32_t _estack;
extern uint32_t _sidata, _sdata, _edata, _sbss, _ebss;

static volatile uint32_t g_irq_hits = 0;
static uint8_t tx_buf[128];

static void uart_puts(const char *s) {
    uint32_t n = 0;
    while (s[n] && n < sizeof(tx_buf)) { tx_buf[n] = (uint8_t)s[n]; n++; }
    UART0_EVENTS_ENDTX = 0;
    UART0_TXD_PTR = (uint32_t)(uintptr_t)tx_buf;
    UART0_TXD_MAXCNT = n;
    UART0_TASKS_STARTTX = 1;
    uint32_t g = 200000u;
    while (UART0_EVENTS_ENDTX == 0 && g--) {}
    UART0_TASKS_STOPTX = 1;
}

static void uart_put_u32(uint32_t v) {
    char b[12], o[12];
    int i = 0;
    if (!v) { uart_puts("0"); return; }
    while (v && i < 11) { b[i++] = (char)('0' + (v % 10u)); v /= 10u; }
    for (int j = 0; j < i; j++) o[j] = b[i - 1 - j];
    o[i] = '\0';
    uart_puts(o);
}

void TIMER0_IRQHandler(void) {
    if (TIMER0_EVENTS_COMPARE0) {
        TIMER0_EVENTS_COMPARE0 = 0;
        g_irq_hits++;
        TIMER0_TASKS_CLEAR = 1;
    }
}

void Default_Handler(void) {
    while (1) { __asm volatile("wfi"); }
}

int main(void);

void Reset_Handler(void) {
    uint32_t *src = &_sidata, *dst = &_sdata;
    while (dst < &_edata) *dst++ = *src++;
    dst = &_sbss;
    while (dst < &_ebss) *dst++ = 0;
    (void)main();
    while (1) { __asm volatile("wfi"); }
}

__attribute__((section(".isr_vector"), used))
const void *vector_table[32] = {
    (void *)&_estack, Reset_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, 0,
    0, 0, 0, Default_Handler, Default_Handler, 0, Default_Handler, Default_Handler,
    /* External IRQs 0..15; IRQ 8 = TIMER0 */
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
    TIMER0_IRQHandler, Default_Handler, Default_Handler, Default_Handler,
    Default_Handler, Default_Handler, Default_Handler, Default_Handler,
};

int main(void) {
    UART0_ENABLE = 8u;
    UART0_BAUDRATE = 0x01D7E000u;
    uart_puts("TIMER0_DIAG: start\r\n");

    TIMER0_TASKS_STOP = 1;
    TIMER0_TASKS_CLEAR = 1;
    TIMER0_MODE = 0u;
    TIMER0_BITMODE = 3u;
    uint32_t bm_readback = TIMER0_BITMODE;
    TIMER0_PRESCALER = 4u;
    TIMER0_CC0 = 200000u;
    TIMER0_EVENTS_COMPARE0 = 0;
    TIMER0_INTENSET = (1u << 16);
    NVIC_ISER0 = (1u << 8);
    TIMER0_TASKS_START = 1;

    uart_puts("TIMER0_DIAG: bitmode_readback=");
    uart_put_u32(bm_readback);
    uart_puts(" cc0_readback=");
    uart_put_u32(TIMER0_CC0);
    uart_puts(" prescaler_readback=");
    uart_put_u32(TIMER0_PRESCALER);
    uart_puts("\r\n");

    for (uint32_t i = 0; i < 10u && g_irq_hits < 2u; i++) {
        __asm volatile("wfi");
    }
    uart_puts("TIMER0_DIAG: irq8_hits=");
    uart_put_u32(g_irq_hits);
    uart_puts("\r\n");
    return 0;
}
