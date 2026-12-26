// Version 3 Optional Bench Firmware — ESP32-C3 BLE 5.0 Gateway (Skeleton)
// STATUS: NOT VERIFIED — no physical ESP32-C3 hardware or toolchain attached.
// Pairs with hardware/version3/esp32c3_ble_sensor.ino using matching UUIDs.
#include <Arduino.h>
#include <BLEDevice.h>
#include <BLEUtils.h>
#include <BLEScan.h>
#include <BLEClient.h>

static BLEUUID SERVICE_UUID("4fafc201-1fb5-459e-8fcc-c5c9c331914b");
static BLEUUID CHAR_UUID("beb5483e-36e1-4688-b7f5-ea07361b26a8");

static uint32_t last_seq = 0;
static bool have_seq = false;
static uint32_t rx_count = 0;
static uint32_t gap_count = 0;
static uint64_t last_rx_us = 0;

static void onNotify(BLERemoteCharacteristic* /*pChar*/, uint8_t* pData, size_t len, bool /*isNotify*/) {
  if (len < 12) return;
  uint32_t seq = 0;
  uint64_t tx_ts_us = 0;
  memcpy(&seq, pData, 4);
  memcpy(&tx_ts_us, pData + 4, 8);
  uint64_t now_us = esp_timer_get_time();
  uint64_t gap_us = (last_rx_us > 0) ? (now_us - last_rx_us) : 0;
  last_rx_us = now_us;
  if (have_seq && seq != last_seq + 1) {
    gap_count += (seq > last_seq + 1) ? (seq - last_seq - 1) : 0;
  }
  last_seq = seq;
  have_seq = true;
  rx_count++;
  // CSV telemetry: rx_count,seq,tx_ts_us,rx_ts_us,inter_arrival_us,gaps
  Serial.printf("%u,%u,%llu,%llu,%llu,%u\n", rx_count, seq, tx_ts_us, now_us, gap_us, gap_count);
}

static BLEAdvertisedDevice* targetDev = nullptr;

class ScanCallbacks : public BLEAdvertisedDeviceCallbacks {
  void onResult(BLEAdvertisedDevice dev) override {
    if (dev.haveServiceUUID() && dev.isAdvertisingService(SERVICE_UUID)) {
      BLEDevice::getScan()->stop();
      targetDev = new BLEAdvertisedDevice(dev);
    }
  }
};

void setup() {
  Serial.begin(115200);
  BLEDevice::init("MAHDRL-V3-ICU-GW");
  BLEDevice::setPower(ESP_PWR_LVL_N0);  // 0 dBm (<= 17 dBm cap)
  Serial.println("rx_count,seq,tx_ts_us,rx_ts_us,inter_arrival_us,gaps");
  BLEScan* scan = BLEDevice::getScan();
  scan->setAdvertisedDeviceCallbacks(new ScanCallbacks());
  scan->setActiveScan(true);
  scan->start(5, false);
}

void loop() {
  if (targetDev != nullptr) {
    BLEClient* client = BLEDevice::createClient();
    if (client->connect(targetDev)) {
      BLERemoteService* svc = client->getService(SERVICE_UUID);
      if (svc != nullptr) {
        BLERemoteCharacteristic* chr = svc->getCharacteristic(CHAR_UUID);
        if (chr != nullptr && chr->canNotify()) {
          chr->registerForNotify(onNotify);
        }
      }
    }
    targetDev = nullptr;
  }
  delay(50);
}
