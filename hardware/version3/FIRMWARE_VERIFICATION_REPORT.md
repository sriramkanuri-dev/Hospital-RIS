# MAHDRL Firmware Verification & Hardware Readiness Report

**Date:** 25 December 2026  
**Firmware Software Verification:** **`PASS` (static audit, UUID pairing, TX cap, codec, PPK2 parser)**  
**Toolchain Compilation Verification:** **`BLOCKED` (offline sandbox; `NO_EMBEDDED_TOOLCHAINS_ON_HOST`)**  
**Physical Bench Hardware Validation:** **`NOT VERIFIED` (`NO_USB_SERIAL_ATTACHED`)**

## 1. Separate Status Matrix
| Check | Status | Evidence |
|---|---|---|
| Firmware TX-power caps (`≤ 17.0 dBm`) | **PASS** | `verify_firmware.py` (`esp_wifi_set_max_tx_power(68)`, `ESP_PWR_LVL_N0`, `V3_TX_POWER_DBM 0`) |
| BLE sensor ↔ gateway UUID pairing | **PASS** | Both match `4fafc201-...` & `beb5483e-...` |
| 12-byte BLE payload codec (`<IQ`) | **PASS** | `tests/test_firmware_preparation.py` |
| Offline PPK2 CSV power/neutrality script | **PASS** | `tests/test_ppk2_analyzer.py` (synthetic fixture only) |
| Embedded toolchain compile (`arduino-cli` / `idf.py` / `nrfjprog`) | **BLOCKED** | Not installed; no network access in standard sandbox |
| Physical bench measurements (`ESP32-C3` / `nRF52840-DK` / `PPK2`) | **NOT VERIFIED** | Zero USB-serial boards or power profilers attached |

## 2. Firmware Inventory & Exact SHA-256 Hashes
Recorded in [firmware_audit.json](file:///home/sriramkanuri/Documents/omarchy/CNNP/PROJECT/outputs/version3-20261225/firmware_audit.json):
- `hardware/esp32c3_backup_radio/esp32c3_backup_radio.ino` (`17.0 dBm` cap, `GPIO4` wake, DTIM light sleep)
- `hardware/version3/esp32c3_ble_sensor.ino` (`0 dBm`, `5 Hz` ICU notify, light sleep)
- `hardware/version3/esp32c3_ble_gateway.ino` (`0 dBm`, active scan, matching UUIDs, CSV UART logger)
- `hardware/version3/esp32c6_ieee802154_sensor.ino` (`0 dBm`, ch `15`, `5 Hz` ICU, light sleep)

## 3. Exact Bench Completion Commands (Once Hardware Is Connected)
```bash
# 1. Install toolchains outside offline sandbox (e.g., arduino-cli + esp32 core / nRF Connect SDK)
# 2. Flash sensor + gateway and capture 60 s PPK2 CSV at 3.00 V (nRF52840) or 3.30 V (ESP32-C3)
# 3. Validate measured power against V3 model:
.venv/bin/python hardware/version3/measure_ppk2_ble.py --csv bench_capture_60s.csv --vdd 3.0 --target-uw 230.81
```
*(No measurements are fabricated; `nRF52840-DK` is required to validate the `230.8–232.1 µW` V3 model.)*
