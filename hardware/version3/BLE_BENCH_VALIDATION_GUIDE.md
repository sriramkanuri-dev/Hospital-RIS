# Version 3 BLE Hardware Bench Validation Guide

**Status: `NOT VERIFIED` (no physical ESP32-C3, nRF52840, PPK2, or embedded toolchain attached).**

## Critical Chipset Distinction
- **ESP32-C3 (`esp32c3_ble_sensor.ino`):** optional **BLE functional & latency test** platform only. **Do NOT assume ESP32-C3 power consumption equals `nRF52840`.**
- **Nordic nRF52840-DK:** required to physically validate the **`230.8 µW` ICU / `137.8 µW` normal** Version 3 energy model (`3.0 V` DC-DC, `0 dBm` TX `4.8 mA`, RX `4.6 mA`, sleep `1.5 µA`).

## Minimum Bench Equipment
1. 2× **nRF52840-DK** (primary energy validation) or 2× **ESP32-C3-DevKitM-1** (functional BLE test).
2. **Nordic Power Profiler Kit II (PPK2)** (`≥ 100 kS/s`, `1 µA–1 A`) in source-meter mode (`3.00 V` for nRF52840, `3.30 V` for ESP32-C3).
3. **2.4 GHz RF power source** (`≤ 4 W` EIRP, WPC India G.S.R. 45(E) compliant) in controlled lab setup.
4. **Matched Schottky rectenna + BQ25570-class PMU + rechargeable buffer cell.**
5. Logic analyzer / oscilloscope for GPIO wake-to-BLE-notification timing.

## Wiring (Source-Meter Mode)
- `PPK2 VOUT` (`3.00 V` nRF52840 / `3.30 V` ESP32-C3) → sensor `VDD` (remove USB-to-VDD jumper!).
- `PPK2 GND` → sensor `GND`.
- `Logic Analyzer CH0` → `GPIO4` (wake trigger); `CH1` → gateway RX-LED / packet timestamp pin.

## Calibration & Measurement Script
Run automated CSV check after capturing a 60 s PPK2 export:
```bash
.venv/bin/python hardware/version3/measure_ppk2_ble.py --csv bench_capture_60s.csv --vdd 3.0 --target-uw 230.8
```

## Acceptance Gates
- Steady-state TX, RX, sleep currents within `±15%` of manufacturer datasheet.
- Wake-to-first-BLE-notification **`≤ 50 ms` (99th percentile)** over 100 trials.
- Zero ICU arrivals **`> 500 ms` AoI** under injected gateway disconnect.
- Measured net battery energy `≥ 0 J` over 60 s under compliant `2.4 GHz` RF WPT.
