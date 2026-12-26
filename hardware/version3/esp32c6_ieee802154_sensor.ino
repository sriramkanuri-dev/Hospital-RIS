// Version 3 Optional Bench Firmware — ESP32-C6 IEEE 802.15.4 Sensor Node (Skeleton)
// STATUS: NOT VERIFIED — no physical ESP32-C6 hardware or ESP-IDF toolchain attached.
// Requires ESP-IDF >= v5.1 with CONFIG_IEEE802154_ENABLED=y.
#include <stdint.h>
#include <string.h>
#include "esp_ieee802154.h"
#include "esp_timer.h"
#include "esp_sleep.h"

#define V3_CHANNEL_15_4  15    // 2425 MHz (non-overlapping with 2.4 GHz WPT tone)
#define V3_TX_POWER_DBM  0     // 0 dBm (strictly <= 17 dBm cap)
#define ICU_PERIOD_US    200000ULL

void app_main(void) {
  esp_ieee802154_enable();
  esp_ieee802154_set_channel(V3_CHANNEL_15_4);
  esp_ieee802154_set_txpower(V3_TX_POWER_DBM);
  esp_ieee802154_set_panid(0x3025);

  uint32_t seq = 0;
  uint8_t frame[20];
  while (1) {
    uint64_t ts = (uint64_t)esp_timer_get_time();
    frame[0] = 19;  // PSDU length byte (1 + 19)
    frame[1] = 0x41; frame[2] = 0x88;  // Data frame, short addr
    frame[3] = (uint8_t)(seq & 0xFF);
    memcpy(frame + 4, &seq, 4);
    memcpy(frame + 8, &ts, 8);
    esp_ieee802154_transmit(frame, false);
    seq++;
    esp_sleep_enable_timer_wakeup(ICU_PERIOD_US);
    esp_light_sleep_start();
  }
}
