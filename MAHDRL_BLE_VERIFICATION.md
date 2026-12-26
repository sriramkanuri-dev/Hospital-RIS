# MAHDRL — BLE 5.3 Communication & Hardware Model Verification Report

**Sources:** `wardrl/version4/ble_link_v4.py`, `wardrl/version4/env_v4.py`, `PHYSICAL_HARDWARE_VERIFICATION/`

| Parameter | Canonical Value | Evidence |
|---|---|---|
| Radio class | nRF52840-class BLE 5.3 (`1 Mbps`, `3.0 V` DC-DC) | `nrf52840_tx_current_ma()` piecewise fit |
| TX power range | `[-8, +4] dBm` (`max_tx_dbm = 4.0 dBm` verified) | Hard clamped in `env_v4.py` |
| RX sensitivity / NF | `-95 dBm` / `6.0 dB` | `configs/version4/hospital_v4_5charger.json` |
| Packet size | `64 B` | `ble_per_from_sinr_db()` |
| Connection interval | `50 ms` | `BLELinkLayerV4` |
| Supervision timeout | `500 ms` | Triggers failover counter |
| AFH channels | `37` data channels | Interference mask updated every step |
| Max retries | `3` (clean-channel hop diversity) | Deadline-aware queue cap `≤ 3` |
| Duplicate suppression | Sequence-number check | `self.duplicates` tracked |
| Effective sampling | Normal: **`1.0 Hz`** (`30` pkts/`30 s`); ICU: **`4.0 Hz` effective** (`int(round(5.0 * 0.25)) = 1`) | Audit catch disclosed in `MAHDRL_COMPLETE_SYSTEM_VERIFICATION.md` |

## Evidence Distinction
1. **Python protocol simulation:** `wardrl/version4/ble_link_v4.py` (custom datasheet-based model).
2. **Firmware compilation:** Zephyr `v4.5.1` BLE 5.4 (`mahdrl_ble_sensor`: `144,612 B` FLASH, `mahdrl_ble_gateway`: `151,992 B` FLASH) + ESP32-C3/C6 (`BUILD_SHA256SUMS` `10/10 OK`).
3. **Renode `v1.17.1` emulation:** Boot & UART checks verified.
4. **Physical bench measurements:** **`NOT VERIFIED` (`NO_USB_SERIAL`)**.
5. **Bluetooth SIG qualification:** **`NOT VERIFIED`**.
