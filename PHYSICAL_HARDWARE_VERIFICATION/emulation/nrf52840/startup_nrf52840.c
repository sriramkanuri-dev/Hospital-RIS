#include <stdint.h>

extern uint32_t _estack;
extern uint32_t _sidata, _sdata, _edata;
extern uint32_t _sbss, _ebss;

extern int main(void);

void Default_Handler(void) {
    while (1) { __asm volatile("wfi"); }
}

void Reset_Handler(void) {
    uint32_t *src = &_sidata;
    uint32_t *dst = &_sdata;
    while (dst < &_edata) {
        *dst++ = *src++;
    }
    dst = &_sbss;
    while (dst < &_ebss) {
        *dst++ = 0;
    }
    (void)main();
    while (1) { __asm volatile("wfi"); }
}

__attribute__((section(".isr_vector"), used))
const void *vector_table[] = {
    (void *)&_estack,   /* Initial SP */
    Reset_Handler,      /* Reset */
    Default_Handler,    /* NMI */
    Default_Handler,    /* HardFault */
    Default_Handler,    /* MemManage */
    Default_Handler,    /* BusFault */
    Default_Handler,    /* UsageFault */
    0, 0, 0, 0,
    Default_Handler,    /* SVCall */
    Default_Handler,    /* DebugMon */
    0,
    Default_Handler,    /* PendSV */
    Default_Handler     /* SysTick */
};
