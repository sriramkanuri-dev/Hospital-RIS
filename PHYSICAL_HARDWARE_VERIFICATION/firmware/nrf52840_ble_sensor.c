// Version 3 Optional Bench Firmware — Nordic nRF52840 BLE 5.3 Sensor Node (Skeleton)
// Target: nRF Connect SDK / Zephyr RTOS (nRF52840-DK, 3.0 V DC-DC enabled)
// STATUS: NOT VERIFIED — SDK/toolchain and physical nRF52840-DK absent in this session.
#include <stdint.h>
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/uuid.h>

#define V3_TX_POWER_DBM    0      // 0 dBm (strictly <= 17.0 dBm cap)
#define ICU_PERIOD_MS      200    // 5 Hz ICU monitoring cadence

// Matching Version 3 UUIDs (4fafc201-... / beb5483e-...)
static struct bt_uuid_128 v3_svc_uuid = BT_UUID_INIT_128(
    BT_UUID_128_ENCODE(0x4fafc201, 0x1fb5, 0x459e, 0x8fcc, 0xc5c9c331914b));
static struct bt_uuid_128 v3_chr_uuid = BT_UUID_INIT_128(
    BT_UUID_128_ENCODE(0xbeb5483e, 0x36e1, 0x4688, 0xb7f5, 0xea07361b26a8));

struct __attribute__((packed)) V3SensorPayload {
    uint32_t seq;
    uint64_t ts_us;
};

static uint32_t g_seq = 0;

void v3_encode_payload(struct V3SensorPayload* out, uint32_t seq, uint64_t ts_us) {
    out->seq = seq;
    out->ts_us = ts_us;
}

void v3_sensor_main(void) {
    int err = bt_enable(NULL);
    if (err) { return; }
    while (1) {
        struct V3SensorPayload pkt;
        v3_encode_payload(&pkt, g_seq++, (uint64_t)k_uptime_get() * 1000ULL);
        // bt_gatt_notify(...) executed inside active BLE connection event
        k_sleep(K_MSEC(ICU_PERIOD_MS));
    }
}
