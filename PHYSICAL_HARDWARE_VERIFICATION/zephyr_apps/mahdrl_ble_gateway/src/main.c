/*
 * MAHDRL Version 3 — Complete Zephyr RTOS BLE 5.3 Gateway (nRF52840-DK)
 *
 * Scans for the matching Version 3 service UUID, connects, discovers the
 * characteristic, subscribes to notifications, decodes 12-byte <IQ payloads,
 * detects sequence gaps, logs CSV telemetry, and auto-rescans on disconnect.
 */
#include <stdint.h>
#include <string.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/uuid.h>

static struct bt_uuid_128 v3_svc_uuid = BT_UUID_INIT_128(
    BT_UUID_128_ENCODE(0x4fafc201, 0x1fb5, 0x459e, 0x8fcc, 0xc5c9c331914b));

static struct bt_uuid_128 v3_chr_uuid = BT_UUID_INIT_128(
    BT_UUID_128_ENCODE(0xbeb5483e, 0x36e1, 0x4688, 0xb7f5, 0xea07361b26a8));

struct __attribute__((packed)) v3_sensor_payload {
    uint32_t seq;
    uint64_t ts_us;
};

static struct bt_conn *default_conn;
static struct bt_gatt_discover_params discover_params;
static struct bt_gatt_subscribe_params subscribe_params;

static uint32_t rx_count;
static uint32_t gap_count;
static uint32_t last_seq;
static uint64_t last_rx_us;
static bool have_seq;

static int start_scan(void);

static uint8_t notify_cb(struct bt_conn *conn, struct bt_gatt_subscribe_params *params,
                         const void *data, uint16_t length) {
    ARG_UNUSED(conn);
    if (!data) {
        params->value_handle = 0U;
        return BT_GATT_ITER_STOP;
    }
    if (length < sizeof(struct v3_sensor_payload)) {
        return BT_GATT_ITER_CONTINUE;
    }
    struct v3_sensor_payload pkt;
    memcpy(&pkt, data, sizeof(pkt));
    uint64_t now_us = (uint64_t)k_uptime_get() * 1000ULL;
    uint64_t dt_us = (last_rx_us > 0U) ? (now_us - last_rx_us) : 0U;
    last_rx_us = now_us;

    if (have_seq && pkt.seq != last_seq + 1U) {
        gap_count += (pkt.seq > last_seq + 1U) ? (pkt.seq - last_seq - 1U) : 0U;
    }
    last_seq = pkt.seq;
    have_seq = true;
    rx_count++;

    printk("%u,%u,%llu,%llu,%llu,%u\n",
           rx_count, pkt.seq,
           (unsigned long long)pkt.ts_us,
           (unsigned long long)now_us,
           (unsigned long long)dt_us,
           gap_count);
    return BT_GATT_ITER_CONTINUE;
}

static uint8_t discover_cb(struct bt_conn *conn, const struct bt_gatt_attr *attr,
                           struct bt_gatt_discover_params *params) {
    if (!attr) {
        return BT_GATT_ITER_STOP;
    }
    if (!bt_uuid_cmp(params->uuid, &v3_svc_uuid.uuid)) {
        discover_params.uuid = &v3_chr_uuid.uuid;
        discover_params.start_handle = attr->handle + 1;
        discover_params.type = BT_GATT_DISCOVER_CHARACTERISTIC;
        (void)bt_gatt_discover(conn, &discover_params);
        return BT_GATT_ITER_STOP;
    }
    if (!bt_uuid_cmp(params->uuid, &v3_chr_uuid.uuid)) {
        subscribe_params.notify = notify_cb;
        subscribe_params.value = BT_GATT_CCC_NOTIFY;
        subscribe_params.value_handle = bt_gatt_attr_value_handle(attr);
        subscribe_params.ccc_handle = attr->handle + 2;
        (void)bt_gatt_subscribe(conn, &subscribe_params);
        printk("V3_GW: subscribed to notifications\n");
        return BT_GATT_ITER_STOP;
    }
    return BT_GATT_ITER_CONTINUE;
}

static bool ad_match_svc(struct bt_data *data, void *user_data) {
    bool *matched = user_data;
    if (data->type == BT_DATA_UUID128_ALL && data->data_len == 16) {
        if (memcmp(data->data, v3_svc_uuid.val, 16) == 0) {
            *matched = true;
            return false;
        }
    }
    return true;
}

static void device_found(const bt_addr_le_t *addr, int8_t rssi, uint8_t type,
                         struct net_buf_simple *ad) {
    ARG_UNUSED(rssi);
    if (default_conn || (type != BT_GAP_ADV_TYPE_ADV_IND && type != BT_GAP_ADV_TYPE_ADV_DIRECT_IND)) {
        return;
    }
    bool matched = false;
    bt_data_parse(ad, ad_match_svc, &matched);
    if (!matched) {
        return;
    }
    (void)bt_le_scan_stop();
    int err = bt_conn_le_create(addr, BT_CONN_LE_CREATE_CONN,
                                BT_LE_CONN_PARAM_DEFAULT, &default_conn);
    if (err) {
        printk("V3_GW: create conn failed err=%d\n", err);
        (void)start_scan();
    }
}

static int start_scan(void) {
    int err = bt_le_scan_start(BT_LE_SCAN_ACTIVE, device_found);
    if (err) {
        printk("V3_GW: scan failed err=%d\n", err);
    } else {
        printk("V3_GW: scanning for MAHDRL-V3-ICU-NODE\n");
    }
    return err;
}

static void connected(struct bt_conn *conn, uint8_t err) {
    if (err) {
        printk("V3_GW: connect failed err=%u\n", err);
        if (default_conn) {
            bt_conn_unref(default_conn);
            default_conn = NULL;
        }
        (void)start_scan();
        return;
    }
    printk("V3_GW: connected, discovering V3 service\n");
    discover_params.uuid = &v3_svc_uuid.uuid;
    discover_params.func = discover_cb;
    discover_params.start_handle = BT_ATT_FIRST_ATTRIBUTE_HANDLE;
    discover_params.end_handle = BT_ATT_LAST_ATTRIBUTE_HANDLE;
    discover_params.type = BT_GATT_DISCOVER_PRIMARY;
    (void)bt_gatt_discover(conn, &discover_params);
}

static void disconnected(struct bt_conn *conn, uint8_t reason) {
    ARG_UNUSED(conn);
    printk("V3_GW: disconnected reason=0x%02x, rescanning\n", reason);
    if (default_conn) {
        bt_conn_unref(default_conn);
        default_conn = NULL;
    }
    have_seq = false;
    (void)start_scan();
}

BT_CONN_CB_DEFINE(conn_callbacks) = {
    .connected = connected,
    .disconnected = disconnected,
};

int main(void) {
    int err = bt_enable(NULL);
    if (err) {
        printk("V3_GW: bt_enable failed err=%d\n", err);
        return err;
    }
    printk("BOOT: MAHDRL V3 nRF52840 Zephyr BLE Gateway\n");
    printk("rx_count,seq,tx_ts_us,rx_ts_us,inter_arrival_us,gaps\n");
    (void)start_scan();
    while (1) {
        k_sleep(K_SECONDS(1));
    }
}
