/*
 * MAHDRL Version 3 — Complete Zephyr RTOS BLE 5.3 Sensor Node (nRF52840-DK)
 *
 * Uses official Zephyr Bluetooth LE stack (GATT peripheral, 0 dBm TX cap,
 * matching Version 3 UUIDs, 12-byte packed <IQ payload, 5 Hz ICU cadence,
 * automatic advertising restart on disconnect for failure recovery).
 */
#include <stdint.h>
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/uuid.h>

#define V3_TX_POWER_DBM  0
#define ICU_PERIOD_MS    200

/* Matching Version 3 UUIDs:
 * Service: 4fafc201-1fb5-459e-8fcc-c5c9c331914b
 * Char:    beb5483e-36e1-4688-b7f5-ea07361b26a8
 */
static struct bt_uuid_128 v3_svc_uuid = BT_UUID_INIT_128(
    BT_UUID_128_ENCODE(0x4fafc201, 0x1fb5, 0x459e, 0x8fcc, 0xc5c9c331914b));

static struct bt_uuid_128 v3_chr_uuid = BT_UUID_INIT_128(
    BT_UUID_128_ENCODE(0xbeb5483e, 0x36e1, 0x4688, 0xb7f5, 0xea07361b26a8));

struct __attribute__((packed)) v3_sensor_payload {
    uint32_t seq;
    uint64_t ts_us;
};

static struct bt_conn *active_conn;
static bool notify_enabled;
static uint32_t g_seq;
static struct v3_sensor_payload last_pkt;

static ssize_t read_sensor(struct bt_conn *conn, const struct bt_gatt_attr *attr,
                           void *buf, uint16_t len, uint16_t offset) {
    return bt_gatt_attr_read(conn, attr, buf, len, offset, &last_pkt, sizeof(last_pkt));
}

static void ccc_cfg_changed(const struct bt_gatt_attr *attr, uint16_t value) {
    ARG_UNUSED(attr);
    notify_enabled = (value == BT_GATT_CCC_NOTIFY);
    printk("V3_SENSOR: notify=%d\n", notify_enabled ? 1 : 0);
}

BT_GATT_SERVICE_DEFINE(v3_svc,
    BT_GATT_PRIMARY_SERVICE(&v3_svc_uuid),
    BT_GATT_CHARACTERISTIC(&v3_chr_uuid.uuid,
                           BT_GATT_CHRC_READ | BT_GATT_CHRC_NOTIFY,
                           BT_GATT_PERM_READ,
                           read_sensor, NULL, &last_pkt),
    BT_GATT_CCC(ccc_cfg_changed, BT_GATT_PERM_READ | BT_GATT_PERM_WRITE),
);

static const struct bt_data ad[] = {
    BT_DATA_BYTES(BT_DATA_FLAGS, (BT_LE_AD_GENERAL | BT_LE_AD_NO_BREDR)),
    BT_DATA_BYTES(BT_DATA_UUID128_ALL,
                  BT_UUID_128_ENCODE(0x4fafc201, 0x1fb5, 0x459e, 0x8fcc, 0xc5c9c331914b)),
};

static int start_adv(void) {
    int err = bt_le_adv_start(BT_LE_ADV_CONN_FAST_1, ad, ARRAY_SIZE(ad), NULL, 0);
    if (err) {
        printk("V3_SENSOR: adv start failed err=%d\n", err);
    } else {
        printk("V3_SENSOR: advertising (0dBm, 5Hz ICU cadence)\n");
    }
    return err;
}

static void connected(struct bt_conn *conn, uint8_t err) {
    if (err) {
        printk("V3_SENSOR: connect failed err=%u\n", err);
        return;
    }
    active_conn = bt_conn_ref(conn);
    printk("V3_SENSOR: connected\n");
}

static void disconnected(struct bt_conn *conn, uint8_t reason) {
    ARG_UNUSED(conn);
    printk("V3_SENSOR: disconnected reason=0x%02x, restarting adv\n", reason);
    if (active_conn) {
        bt_conn_unref(active_conn);
        active_conn = NULL;
    }
    notify_enabled = false;
    (void)start_adv();
}

BT_CONN_CB_DEFINE(conn_callbacks) = {
    .connected = connected,
    .disconnected = disconnected,
};

int main(void) {
    int err = bt_enable(NULL);
    if (err) {
        printk("V3_SENSOR: bt_enable failed err=%d\n", err);
        return err;
    }
    printk("BOOT: MAHDRL V3 nRF52840 Zephyr BLE Sensor (payload=%uB, tx=%ddBm)\n",
           (unsigned)sizeof(struct v3_sensor_payload), V3_TX_POWER_DBM);

    (void)start_adv();

    while (1) {
        last_pkt.seq = g_seq++;
        last_pkt.ts_us = (uint64_t)k_uptime_get() * 1000ULL;

        if (active_conn && notify_enabled) {
            err = bt_gatt_notify(active_conn, &v3_svc.attrs[1], &last_pkt, sizeof(last_pkt));
            if (err && err != -ENOTCONN) {
                printk("V3_SENSOR: notify err=%d seq=%u\n", err, last_pkt.seq);
            }
        }
        k_sleep(K_MSEC(ICU_PERIOD_MS));
    }
}
