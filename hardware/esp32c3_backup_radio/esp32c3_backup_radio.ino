// ESP32-C3 Secondary-Radio Bench Validation Firmware (Skeleton)
// STATUS: NOT VERIFIED — no physical ESP32-C3 hardware attached in this session.
// See docs/ESP32_C3_HARDWARE_VALIDATION_PROTOCOL.md for wiring, PPK2 setup, and acceptance gates.
#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include "esp_sleep.h"
#include "esp_wifi.h"

static const char* BACKUP_SSID = "HOSPITAL_ICU_AP2";
static const char* BACKUP_PASS = "BENCH_TEST_ONLY";
static const char* SERVER_IP   = "192.168.4.1";
static const uint16_t SERVER_PORT = 5005;
static const int WAKE_PIN = 4;  // GPIO4 driven high by primary STA on failover trigger

WiFiUDP udp;
uint32_t seq = 0;

void send_probe_packet(uint64_t t_wake_us) {
  uint8_t buf[16];
  uint32_t s = seq++;
  uint64_t t_tx = esp_timer_get_time();
  memcpy(buf, &s, 4);
  memcpy(buf + 4, &t_wake_us, 8);
  uint32_t dt = (uint32_t)(t_tx - t_wake_us);
  memcpy(buf + 12, &dt, 4);
  udp.beginPacket(SERVER_IP, SERVER_PORT);
  udp.write(buf, sizeof(buf));
  udp.endPacket();
}

void setup() {
  Serial.begin(115200);
  pinMode(WAKE_PIN, INPUT_PULLDOWN);
  WiFi.mode(WIFI_STA);
  esp_wifi_set_max_tx_power(68);  // 68 * 0.25 dBm = 17.0 dBm cap
  WiFi.begin(BACKUP_SSID, BACKUP_PASS);
  while (WiFi.status() != WL_CONNECTED) delay(5);
  udp.begin(SERVER_PORT);
  // Enter light sleep with DTIM association retention (datasheet nominal: 130 uA @ 3.3 V)
  esp_sleep_enable_gpio_wakeup();
  gpio_wakeup_enable((gpio_num_t)WAKE_PIN, GPIO_INTR_HIGH_LEVEL);
  Serial.println("READY: light-sleep backup armed (17 dBm cap)");
}

void loop() {
  if (digitalRead(WAKE_PIN) == LOW) {
    esp_light_sleep_start();
    return;
  }
  uint64_t t_wake = esp_timer_get_time();
  send_probe_packet(t_wake);
  delay(200);  // 5 Hz ICU critical packet cadence
}
