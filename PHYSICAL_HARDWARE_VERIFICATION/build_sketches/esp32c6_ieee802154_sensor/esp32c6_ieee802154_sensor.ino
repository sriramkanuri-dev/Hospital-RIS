// Version 3 ESP32-C6 IEEE 802.15.4 Sensor Node — Arduino-ESP32 4.0.0 build port
// Preserves original hardware/version3/esp32c6_ieee802154_sensor.ino untouched.
// STATUS: NOT VERIFIED — no physical ESP32-C6 hardware attached.
#include <Arduino.h>
#include <stdint.h>
#include <string.h>
#include "esp_ieee802154.h"
#include "esp_timer.h"
#include "esp_sleep.h"

#define V3_CHANNEL_15_4  15    // 2425 MHz (non-overlapping with 2.4 GHz WPT tone)
#define V3_TX_POWER_DBM  0     // 0 dBm (strictly <= 17 dBm cap)
#define ICU_PERIOD_US    200000ULL

static uint32_t g_seq = 0;

void setup() {
  esp_ieee802154_enable();
  esp_ieee802154_set_channel(V3_CHANNEL_15_4);
  esp_ieee802154_set_txpower(V3_TX_POWER_DBM);
  esp_ieee802154_set_panid(0x3025);
}

void loop() {
  uint8_t frame[20];
  uint64_t ts = (uint64_t)esp_timer_get_time();
  frame[0] = 19;  // PSDU length byte (1 + 19)
  frame[1] = 0x41; frame[2] = 0x88;  // Data frame, short addr
  frame[3] = (uint8_t)(g_seq & 0xFF);
  memcpy(frame + 4, &g_seq, 4);
  memcpy(frame + 8, &ts, 8);
  esp_ieee802154_transmit(frame, false);
  g_seq++;
  esp_sleep_enable_timer_wakeup(ICU_PERIOD_US);
  esp_light_sleep_start();
}
