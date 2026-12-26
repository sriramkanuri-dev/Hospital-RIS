# MAHDRL — Complete System Engineering Verification Report

**Date:** 25 December 2026  
**Canonical Implementation:** `wardrl/version4/` (`configs/version4/hospital_v4_5charger.json`, CLI `scripts/mahdrl`)  
**Scope:** Runtime-verified engineering audit separate from the 18-row acceptance scorecard (`MAHDRL_FINAL_ACCEPTANCE_AUDIT.md`).

## 1. Topology & Unit Audit Summary
| Check | Expected | Runtime Verified | Status |
|---|---|---|---|
| Wards | `11` (`W01–W11`, `12 × 6 × 3 m` each) | `11` | **`PASS`** |
| Total patients | `110` (`P001–P110`) | `110` (`10/ward`, no missing/duplicate) | **`PASS`** |
| ICU vs normal split | `10` ICU (`W11`) + `100` normal (`W01–W10`) | `10` ICU + `100` normal | **`PASS`** |
| Active BLE gateways | `2/ward` (`GW_PRI`, `GW_BAK`) | `2/ward` (`[1,3,2.8]`, `[11,3,2.8] m`) | **`PASS`** |
| Passive RIS panels | `2 × 512 = 1,024` elem (`W11`) | `2 × 512 = 1,024` (`unit_modulus_err = 0.0`) | **`PASS`** |
| RF chargers | `5/ward` (`≤ 4.0 W` EIRP each) | `5/ward` (`x=[1.8..10.2], y=3.0, z=1.9 m`) | **`PASS`** |
| Normal sampling rate | `1.0 Hz` (`30` pkts / `30 s`) | `30` pkts / `30 s` (`1.0 Hz`) | **`PASS`** |
| **ICU sampling rate (AUDIT CATCH)** | `5.0 Hz` configured | `int(round(5.0 * 0.25)) = 1` pkt/`0.25 s` → **`4.0 Hz` effective (`120` pkts/`30 s`)** | **`PARTIAL` (disclosed)** |
| Energy conservation | `≤ 1e-9 J` | `max_residual_j = 2.13e-13 J` (`harvest: 4.86e-17 J`, `demand: 7.81e-18 J`) | **`PASS`** |
| Aggregate RF exposure | `≤ 10.0 W/m²` | `0.1904 W/m²` (`52.53×` margin) | **`PASS`** |
| Units audit (`Hz, s, W, J, dB, dBm, m`) | Consistent | Verified across `channel_v4`, `energy_ledger_v4`, `ble_link_v4`, `env_v4` | **`PASS`** |

## 2. Genuine Audit Discovery — ICU Step Discretization
In `wardrl/version4/env_v4.py`, `n_pkts = int(round(5.0 * 0.25))` evaluates to `1` packet per `0.25 s` step (`120` packets over `30 s`, i.e., **4.0 Hz effective** instead of `5.0 Hz`). All 9 controllers share the exact same packet generation loop, so relative comparisons remain 100% fair. Changing `dt_s` to `0.20 s` (so `5.0 * 0.20 = 1`) is logged as a clean future engineering fix; it was **not** altered mid-audit to avoid invalidating historical comparisons.

## 3. Evidence Separation
- **Python simulation:** `wardrl/version4/` (canonical, `315+` tests).
- **Historical native ns-3.44 / C++17:** `NS-3 Simulation/` (preserved read-only, separate Wi-Fi/BLE history).
- **Firmware & Renode emulation:** `PHYSICAL_HARDWARE_VERIFICATION/` (Zephyr `v4.5.1` sensor `144,612 B`, GW `151,992 B`, Renode `v1.17.1` PASS).
- **Physical bench hardware:** **`NOT VERIFIED` (`NO_USB_SERIAL`)**.
- **Bluetooth SIG qualification:** **`NOT VERIFIED`**.

See `MAHDRL_COMPONENT_INVENTORY.csv`, `MAHDRL_WARD_VERIFICATION.csv`, `MAHDRL_PATIENT_VERIFICATION.csv`, `MAHDRL_RIS_VERIFICATION.md`, `MAHDRL_GATEWAY_VERIFICATION.md`, `MAHDRL_RF_CHARGER_VERIFICATION.md`, `MAHDRL_BLE_VERIFICATION.md`, and `MAHDRL_WEBSITE_VERIFICATION.md`.
