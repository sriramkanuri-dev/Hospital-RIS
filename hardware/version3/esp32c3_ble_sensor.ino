// Version 3 Optional Bench Firmware — ESP32-C3 BLE 5.0 Sensor Node (Skeleton)
// STATUS: NOT VERIFIED — no physical ESP32-C3 hardware or toolchain attached.
// Uses BLE advertising / notification cadence matching 5 Hz ICU monitoring (200 ms).
#include <Arduino.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>
#include "esp_sleep.h"

#define SERVICE_UUID        "4fafc201-1fb5-459e-8fcc-c5c9c331914b"
#define CHARACTERISTIC_UUID "beb5483e-36e1-4688-b7f5-ea07361b26a8"

BLECharacteristic* pChar = nullptr;
uint32_t seq = 0;

void setup() {
  Serial.begin(115200);
  BLEDevice::init("MAHDRL-V3-ICU-NODE");
  BLEDevice::setPower(ESP_PWR_LVL_N0);  // 0 dBm TX (<= 17 dBm cap)
  BLEServer* pServer = BLEDevice::createServer();
  BLEService* pService = pServer->createService(SERVICE_UUID);
  pChar = pService->createCharacteristic(
      CHARACTERISTIC_UUID,
      BLECharacteristic::PROPERTY_NOTIFY | BLECharacteristic::PROPERTY_READ);
  pChar->addDescriptor(new BLE2902());
  pService->start();
  BLEAdvertising* pAdv = BLEDevice::getAdvertising();
  pAdv->addServiceUUID(SERVICE_UUID);
  pAdv->start();
  Serial.println("READY: V3 BLE sensor node (0 dBm, 5 Hz ICU cadence, NOT VERIFIED)");
}

void loop() {
  uint8_t payload[12];
  uint64_t ts_us = esp_timer_get_time();
  memcpy(payload, &seq, 4);
  memcpy(payload + 4, &ts_us, 8);
  pChar->setValue(payload, sizeof(payload));
  pChar->notify();
  seq++;
  // Sleep between 5 Hz ICU samples (light-sleep with BLE retention in bench test)
  esp_sleep_enable_timer_wakeup(200000ULL);
  esp_light_sleep_start();
}
