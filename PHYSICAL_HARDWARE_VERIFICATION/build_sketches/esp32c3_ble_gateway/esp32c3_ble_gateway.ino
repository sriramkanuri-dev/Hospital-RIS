// Version 3 ESP32-C3 BLE 5.0 Gateway — Arduino-ESP32 4.0.0 (<BLE.h>) build port
// Preserves original hardware/version3/esp32c3_ble_gateway.ino untouched.
// STATUS: NOT VERIFIED — no physical ESP32-C3 hardware attached.
#include <Arduino.h>
#include <BLE.h>

static const BLEUUID SERVICE_UUID("4fafc201-1fb5-459e-8fcc-c5c9c331914b");
static const BLEUUID CHAR_UUID("beb5483e-36e1-4688-b7f5-ea07361b26a8");

static uint32_t last_seq = 0;
static bool have_seq = false;
static uint32_t rx_count = 0;
static uint32_t gap_count = 0;
static uint64_t last_rx_us = 0;
static volatile bool doConnect = false;
static BTAddress targetAddr;
static BLEClient client;

static void onNotify(BLERemoteCharacteristic /*chr*/, const uint8_t *pData, size_t len, BLESubscription /*kind*/) {
  if (len < 12) return;
  uint32_t seq = 0;
  uint64_t tx_ts_us = 0;
  memcpy(&seq, pData, 4);
  memcpy(&tx_ts_us, pData + 4, 8);
  uint64_t now_us = (uint64_t)esp_timer_get_time();
  uint64_t gap_us = (last_rx_us > 0) ? (now_us - last_rx_us) : 0;
  last_rx_us = now_us;
  if (have_seq && seq != last_seq + 1) {
    gap_count += (seq > last_seq + 1) ? (seq - last_seq - 1) : 0;
  }
  last_seq = seq;
  have_seq = true;
  rx_count++;
  Serial.printf("%u,%u,%llu,%llu,%llu,%u\n", rx_count, seq, tx_ts_us, now_us, gap_us, gap_count);
}

static void onDeviceFound(BLEAdvertisedDevice dev) {
  if (dev.isAdvertisingService(SERVICE_UUID)) {
    targetAddr = dev.getAddress();
    doConnect = true;
    BLE.getScan().stop();
  }
}

void setup() {
  Serial.begin(115200);
  BLE.begin("MAHDRL-V3-ICU-GW");
  BLE.setPower(0);  // 0 dBm (strictly <= 17 dBm cap)
  Serial.println("rx_count,seq,tx_ts_us,rx_ts_us,inter_arrival_us,gaps");
  BLEScan scan = BLE.getScan();
  scan.setActiveScan(true);
  scan.onResult(onDeviceFound);
  scan.start(5);
}

void loop() {
  if (doConnect) {
    doConnect = false;
    client = BLE.createClient();
    if (client && client.connect(targetAddr) && client.discoverServices()) {
      BLERemoteService svc = client.getService(SERVICE_UUID);
      if (svc) {
        BLERemoteCharacteristic chr = svc.getCharacteristic(CHAR_UUID);
        if (chr && chr.canNotify()) {
          chr.subscribe(BLESubscription::Notify, onNotify);
        }
      }
    }
  }
  delay(50);
}
