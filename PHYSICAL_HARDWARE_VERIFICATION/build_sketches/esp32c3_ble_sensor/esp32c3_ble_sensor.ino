// Version 3 ESP32-C3 BLE 5.0 Sensor Node — Arduino-ESP32 4.0.0 (<BLE.h>) build port
// Preserves original hardware/version3/esp32c3_ble_sensor.ino untouched.
// STATUS: NOT VERIFIED — no physical ESP32-C3 hardware attached.
#include <Arduino.h>
#include <BLE.h>
#include "esp_sleep.h"

static const BLEUUID SERVICE_UUID("4fafc201-1fb5-459e-8fcc-c5c9c331914b");
static const BLEUUID CHARACTERISTIC_UUID("beb5483e-36e1-4688-b7f5-ea07361b26a8");

BLECharacteristic notifyChar;
uint32_t seq = 0;

void setup() {
  Serial.begin(115200);
  BLE.begin("MAHDRL-V3-ICU-NODE");
  BLE.setPower(0);  // 0 dBm TX (strictly <= 17 dBm cap)
  BLEServer server = BLE.createServer();
  BLEService service = server.createService(SERVICE_UUID);
  notifyChar = service.createCharacteristic(
      CHARACTERISTIC_UUID,
      BLEProperty::Read | BLEProperty::Notify,
      BLEPermission::ReadOpen);
  server.start();
  BLEAdvertising adv = BLE.getAdvertising();
  adv.addServiceUUID(SERVICE_UUID);
  adv.start();
  Serial.println("READY: V3 BLE sensor node (0 dBm, 5 Hz ICU cadence, NOT VERIFIED)");
}

void loop() {
  uint8_t payload[12];
  uint64_t ts_us = (uint64_t)esp_timer_get_time();
  memcpy(payload, &seq, 4);
  memcpy(payload + 4, &ts_us, 8);
  notifyChar.setValue(payload, sizeof(payload));
  notifyChar.notify();
  seq++;
  esp_sleep_enable_timer_wakeup(200000ULL);
  esp_light_sleep_start();
}
