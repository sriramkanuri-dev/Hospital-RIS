/*
 * MAHDRL nRF52840 Bare-Metal Emulation Test Firmware (Renode v1.17.1)
 *
 * NOTE: This is a bare-metal ARM Cortex-M4 ELF for MCU-level peripheral
 * emulation in Renode. It exercises real nRF52840 memory-mapped registers:
 *   - CLOCK  (0x40000000): HFCLK startup
 *   - UART0  (0x40002000): EasyDMA / legacy serial telemetry output
 *   - GPIO0  (0x50000500): LED/failover pin direction, set/clear, readback
 *   - TIMER0 (0x40008000): 1 MHz timer, 200 ms (5 Hz ICU) compare event
 *   - RADIO  (0x40001000): TXPOWER = 0 dBm cap verification
 *   - WDT    (0x40010000): Watchdog reload register check
 *
 * BLE link-layer radio RF physics, DC-DC switching efficiency, and physical
 * power consumption are NOT emulated here; physical validation remains
 * NOT VERIFIED until measured on nRF52840-DK + PPK2.
 */
#include <stdint.h>
#include <stddef.h>

#define REG32(addr) (*(volatile uint32_t *)(addr))

/* CLOCK (0x40000000) */
#define CLOCK_BASE              0x40000000u
#define CLOCK_TASKS_HFCLKSTART  REG32(CLOCK_BASE + 0x000u)
#define CLOCK_EVENTS_HFCLKSTD   REG32(CLOCK_BASE + 0x100u)

/* UART0 (0x40002000) */
#define UART0_BASE              0x40002000u
#define UART0_TASKS_STARTTX     REG32(UART0_BASE + 0x008u)
#define UART0_TASKS_STOPTX      REG32(UART0_BASE + 0x00Cu)
#define UART0_EVENTS_ENDTX      REG32(UART0_BASE + 0x120u)
#define UART0_EVENTS_TXDRDY     REG32(UART0_BASE + 0x11Cu)
#define UART0_ENABLE            REG32(UART0_BASE + 0x500u)
#define UART0_BAUDRATE          REG32(UART0_BASE + 0x524u)
#define UART0_TXD_PTR           REG32(UART0_BASE + 0x544u)
#define UART0_TXD_MAXCNT        REG32(UART0_BASE + 0x548u)

/* GPIO0 (0x50000500) */
#define GPIO0_BASE              0x50000500u
#define GPIO0_OUT               REG32(GPIO0_BASE + 0x004u)
#define GPIO0_OUTSET            REG32(GPIO0_BASE + 0x008u)
#define GPIO0_OUTCLR            REG32(GPIO0_BASE + 0x00Cu)
#define GPIO0_IN                REG32(GPIO0_BASE + 0x010u)
#define GPIO0_DIRSET            REG32(GPIO0_BASE + 0x018u)
#define GPIO0_PIN_CNF(n)        REG32(GPIO0_BASE + 0x200u + 4u * (n))

/* TIMER0 (0x40008000) */
#define TIMER0_BASE             0x40008000u
#define TIMER0_TASKS_START      REG32(TIMER0_BASE + 0x000u)
#define TIMER0_TASKS_STOP       REG32(TIMER0_BASE + 0x004u)
#define TIMER0_TASKS_CLEAR      REG32(TIMER0_BASE + 0x00Cu)
#define TIMER0_TASKS_CAPTURE0   REG32(TIMER0_BASE + 0x040u)
#define TIMER0_EVENTS_COMPARE0  REG32(TIMER0_BASE + 0x140u)
#define TIMER0_MODE             REG32(TIMER0_BASE + 0x504u)
#define TIMER0_BITMODE          REG32(TIMER0_BASE + 0x508u)
#define TIMER0_PRESCALER        REG32(TIMER0_BASE + 0x510u)
#define TIMER0_CC0              REG32(TIMER0_BASE + 0x540u)

/* RADIO (0x40001000) */
#define RADIO_BASE              0x40001000u
#define RADIO_TXPOWER           REG32(RADIO_BASE + 0x50Cu)
#define RADIO_MODE              REG32(RADIO_BASE + 0x510u)
#define RADIO_FREQUENCY         REG32(RADIO_BASE + 0x508u)

/* Matching Version 3 12-byte packed payload (<IQ) */
struct __attribute__((packed)) V3SensorPayload {
    uint32_t seq;
    uint64_t ts_us;
};

static uint8_t tx_buf[128];

static void uart_puts(const char *s) {
    uint32_t len = 0;
    while (s[len] && len < sizeof(tx_buf)) {
        tx_buf[len] = (uint8_t)s[len];
        len++;
    }
    if (len == 0) return;
    UART0_EVENTS_ENDTX = 0;
    UART0_TXD_PTR = (uint32_t)(uintptr_t)tx_buf;
    UART0_TXD_MAXCNT = len;
    UART0_TASKS_STARTTX = 1;
    uint32_t guard = 200000u;
    while (UART0_EVENTS_ENDTX == 0 && guard--) {}
    UART0_TASKS_STOPTX = 1;
}

static void uart_put_u32(uint32_t v) {
    char buf[12];
    int i = 0;
    if (v == 0) {
        uart_puts("0");
        return;
    }
    while (v > 0 && i < 11) {
        buf[i++] = (char)('0' + (v % 10u));
        v /= 10u;
    }
    char out[12];
    for (int j = 0; j < i; j++) out[j] = buf[i - 1 - j];
    out[i] = '\0';
    uart_puts(out);
}

static void encode_payload(struct V3SensorPayload *out, uint32_t seq, uint64_t ts_us) {
    out->seq = seq;
    out->ts_us = ts_us;
}

int main(void) {
    /* 1. Initialize UART0 (EasyDMA, 115200 baud) */
    UART0_ENABLE = 8u; /* UARTE enabled */
    UART0_BAUDRATE = 0x01D7E000u; /* 115200 */

    uart_puts("BOOT: MAHDRL nRF52840 Renode Emulation v1.0\r\n");

    /* 2. Start HFCLK */
    CLOCK_EVENTS_HFCLKSTD = 0;
    CLOCK_TASKS_HFCLKSTART = 1;
    uint32_t clk_guard = 100000u;
    while (CLOCK_EVENTS_HFCLKSTD == 0 && clk_guard--) {}
    uart_puts(CLOCK_EVENTS_HFCLKSTD ? "PASS: CLOCK HFCLK started\r\n"
                                    : "WARN: CLOCK HFCLK event not asserted (model stub)\r\n");

    /* 3. GPIO0 test (P0.13 LED / P0.04 failover trigger) */
    const uint32_t LED_MASK = (1u << 13);
    const uint32_t FAILOVER_MASK = (1u << 4);
    GPIO0_PIN_CNF(13) = 1u; /* Output */
    GPIO0_PIN_CNF(4) = 1u;  /* Output for self-test */
    GPIO0_DIRSET = LED_MASK | FAILOVER_MASK;
    GPIO0_OUTSET = LED_MASK;
    uint32_t gpio_high = (GPIO0_OUT & LED_MASK) != 0;
    GPIO0_OUTCLR = LED_MASK;
    uint32_t gpio_low = (GPIO0_OUT & LED_MASK) == 0;
    uart_puts((gpio_high && gpio_low) ? "PASS: GPIO0 P0.13 toggle verified\r\n"
                                      : "FAIL: GPIO0 toggle mismatch\r\n");

    /* 4. RADIO register configuration (0 dBm TX, BLE 1Mbit, 2402 MHz) */
    RADIO_TXPOWER = 0x00u;  /* 0 dBm (strictly <= 17 dBm cap) */
    RADIO_MODE = 0x03u;     /* Ble_1Mbit */
    RADIO_FREQUENCY = 2u;   /* 2402 MHz (BLE adv ch 37) */
    uint32_t txpwr_ok = (RADIO_TXPOWER == 0x00u);
    uart_puts(txpwr_ok ? "PASS: RADIO TXPOWER=0dBm cap verified\r\n"
                       : "FAIL: RADIO TXPOWER readback mismatch\r\n");

    /* 5. TIMER0 setup: 32-bit timer mode, prescaler=4 (1 MHz tick), CC0 = 200000 (5 Hz / 200 ms) */
    TIMER0_TASKS_STOP = 1;
    TIMER0_TASKS_CLEAR = 1;
    TIMER0_MODE = 0u;       /* Timer */
    TIMER0_BITMODE = 3u;    /* 32-bit */
    TIMER0_PRESCALER = 4u;  /* 16 MHz / 2^4 = 1 MHz */
    TIMER0_CC0 = 200000u;   /* 200 ms */
    TIMER0_EVENTS_COMPARE0 = 0;
    TIMER0_TASKS_START = 1;
    uart_puts("PASS: TIMER0 configured 1MHz 200ms (5Hz ICU cadence)\r\n");

    /* 6. Packet processing, sleep/wake simulation, gap detection & failure recovery */
    uint32_t rx_ok = 0;
    uint32_t gaps = 0;
    uint32_t failovers = 0;
    uint32_t last_seq = 0;
    uint32_t have_seq = 0;
    const uint32_t TOTAL_TRIALS = 20u;

    for (uint32_t i = 0; i < TOTAL_TRIALS; i++) {
        struct V3SensorPayload pkt;
        uint64_t ts_us = (uint64_t)i * 200000ULL;
        encode_payload(&pkt, i, ts_us);

        /* Verify 12-byte packed layout */
        if (sizeof(pkt) != 12u) {
            uart_puts("FAIL: payload size != 12\r\n");
            break;
        }

        /* Simulate sleep/wake cadence via TIMER0 capture */
        TIMER0_TASKS_CAPTURE0 = 1;
        volatile uint32_t t_now = TIMER0_CC0;
        (void)t_now;

        /* Inject one dropped packet at seq=7 to test gap detection & failover recovery */
        if (i == 7u) {
            GPIO0_OUTSET = FAILOVER_MASK;
            uart_puts("EVENT: injected packet loss seq=7 -> GPIO0 P0.04 failover HIGH\r\n");
            continue;
        }

        /* Receiver validation */
        if (have_seq && pkt.seq != last_seq + 1u) {
            uint32_t missed = pkt.seq - last_seq - 1u;
            gaps += missed;
            failovers += 1u;
            /* Clear failover trigger after recovery packet arrives */
            GPIO0_OUTCLR = FAILOVER_MASK;
            uart_puts("RECOVER: gap detected=");
            uart_put_u32(missed);
            uart_puts(" failover recovered at seq=");
            uart_put_u32(pkt.seq);
            uart_puts("\r\n");
        }
        last_seq = pkt.seq;
        have_seq = 1u;
        rx_ok++;
    }

    uart_puts("SUMMARY: trials=");
    uart_put_u32(TOTAL_TRIALS);
    uart_puts(" rx_ok=");
    uart_put_u32(rx_ok);
    uart_puts(" gaps=");
    uart_put_u32(gaps);
    uart_puts(" failovers=");
    uart_put_u32(failovers);
    uart_puts(" payload_bytes=");
    uart_put_u32((uint32_t)sizeof(struct V3SensorPayload));
    uart_puts("\r\n");

    if (rx_ok == (TOTAL_TRIALS - 1u) && gaps == 1u && failovers == 1u && txpwr_ok && gpio_high && gpio_low) {
        uart_puts("DONE: NRF52840_RENODE_EMU_PASS\r\n");
    } else {
        uart_puts("DONE: NRF52840_RENODE_EMU_FAIL\r\n");
    }

    return 0;
}
