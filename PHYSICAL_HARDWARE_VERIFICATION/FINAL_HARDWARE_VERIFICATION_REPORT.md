# MAHDRL — Final Hardware Verification Report (`PHYSICAL_HARDWARE_VERIFICATION/`)

**Date:** 25 December 2026  
**Physical Hardware Attached:** `NO_USB_SERIAL` (zero `/dev/ttyUSB*`, `/dev/ttyACM*`, `/dev/serial/by-id/*`, radio boards, or PPK2 detected)

## Separate Acceptance Verdicts (Strict Zero-Fabrication Policy)
| Verification Layer | Status | Exact Evidence |
|---|---|---|
| **Firmware Compilation** (`ESP32-C3`, `ESP32-C6`, **full Zephyr RTOS `v4.5.1` BLE `nRF52840`**) | **`PASS`** | Real ELF/BIN/HEX builds for all 6 firmware targets under `builds/` (see `BUILD_SHA256SUMS`); **replaces API-shim check** with full Zephyr RTOS + Bluetooth 5.4 controller builds (`mahdrl_ble_sensor` & `mahdrl_ble_gateway`). |
| **Full-MCU Emulation** (`Renode v1.17.1`, `nRF52840` Cortex-M4) | **`PASS`** | Bare-metal `nrf52840_emu_fw.elf` (`9/9` checks PASS), `timer0_diag.elf` (`irq8_hits=2` at `200 ms`), and **both full Zephyr `v4.5.1` BLE apps booted** (`zephyr_sensor_uart.txt`, `zephyr_gateway_uart.txt`) — labeled **`RENODE_MCU_EMULATION`**, NOT silicon/RF/power measurement. |
| **Host C++17 Firmware Logic Emulation** | **`PASS`** | `host_emu/trace.json` (`300` trials / `60.0 s`, `rx_ok=299`, `gaps_detected=1`, `failovers=1`) — labeled **`HOST_LOGIC_EMULATION`**. |
| **Static Audit, Bench Calibration Utilities & PPK2 Parser** | **`PASS`** | `tests/test_firmware_preparation.py` + `tests/test_ppk2_analyzer.py` + `tests/test_bench_validate.py` (`6/6` passed). |
| **Simulated Energy Modeling** (V2 Wi-Fi / V3 ULP BLE 5.3) | **`MODEL_ONLY`** | V2 RF neutrality `FAIL` (`45.2×` deficit at `4 W` EIRP); V3 BLE `230.81 µW` ICU / `137.80 µW` normal modeled from datasheet (requires physical bench validation). |
| **Physical Bench Measurements** (`nRF52840-DK`, `ESP32-C3`, `PPK2`, RF WPT rectenna) | **`NOT VERIFIED`** | `NO_USB_SERIAL` — zero equipment attached; emulation is NEVER substituted for physical measurements. |

## Firmware Build Summary (`BUILD_SHA256SUMS`, `10/10 OK`)
| Target | Toolchain / Stack | Flash / Size | RAM / Sections | Status |
|---|---|---|---|---|
| **nRF52840 Zephyr BLE Sensor** (`zephyr_apps/mahdrl_ble_sensor/`) | Zephyr `v4.5.1` + BLE 5.4 Controller + `arm-zephyr-eabi-gcc 14.3.0` | `144,612 B` (`13.79%`) | `25,688 B` (`9.80%`) | **`PASS`** |
| **nRF52840 Zephyr BLE Gateway** (`zephyr_apps/mahdrl_ble_gateway/`) | Zephyr `v4.5.1` + BLE 5.4 Controller + `arm-zephyr-eabi-gcc 14.3.0` | `151,992 B` (`14.50%`) | `25,432 B` (`9.70%`) | **`PASS`** |
| **ESP32-C3 Wi-Fi Backup Radio** (`hardware/esp32c3_backup_radio/`) | `arduino-cli 1.6.1` + `esp32:esp32 4.0.0` (`riscv32-esp-elf-gcc 15.2.0`) | `1,019,165 B` (`77%`) | `39,572 B` (`12%`) | **`PASS`** |
| **ESP32-C3 BLE 5.0 Sensor** (`build_sketches/esp32c3_ble_sensor/`) | `arduino-cli 1.6.1` + `esp32:esp32 4.0.0` (`<BLE.h>`) | `660,691 B` (`50%`) | `18,812 B` (`5%`) | **`PASS`** |
| **ESP32-C3 BLE 5.0 Gateway** (`build_sketches/esp32c3_ble_gateway/`) | `arduino-cli 1.6.1` + `esp32:esp32 4.0.0` (`<BLE.h>`) | `648,579 B` (`49%`) | `18,312 B` (`5%`) | **`PASS`** |
| **ESP32-C6 IEEE 802.15.4 Sensor** (`build_sketches/esp32c6_ieee802154_sensor/`) | `arduino-cli 1.6.1` + `esp32:esp32 4.0.0` (`setup()`/`loop()`) | `311,035 B` (`23%`) | `22,144 B` (`6%`) | **`PASS`** |
| **nRF52840 Bare-Metal MCU ELF** (`emulation/nrf52840/nrf52840_emu_fw.c`) | `arm-zephyr-eabi-gcc 14.3.0` | `text=1,500 B` | `data=64 B, bss=128 B` | **`PASS`** |
| **nRF52840 TIMER0 Diagnostic ELF** (`emulation/nrf52840/timer0_diag.c`) | `arm-zephyr-eabi-gcc 14.3.0` | `808 B` code | `132 B` data | **`PASS`** |

*Pinned Zephyr modules (`toolchains/zephyr-ws/`):* `zephyr v4.5.1`, `cmsis 512cc7e8...`, `CMSIS_6 1c1840af...`, `hal_nordic c708b9fe...`; `CONFIG_BT_CTLR_TX_PWR_0=y` (`0 dBm`, strictly `<= 17 dBm` cap); matching UUIDs (`4fafc201-1fb5-459e-8fcc-c5c9c331914b` / `beb5483e-36e1-4688-b7f5-ea07361b26a8`); `12`-byte packed `<IQ` payload.

## Warning Investigations (Root Causes — Zero Blind Suppression)
1. **Renode `TIMER0` `BitMode` warning (`0x508`):**
   - Verified directly with `emulation/nrf52840/timer0_diag.elf` + real `TIMER0_IRQHandler` on NVIC IRQ 8.
   - Output: `bitmode_readback=0 cc0_readback=200000 prescaler_readback=4 irq8_hits=2` in `0.5 s` virtual time.
   - **Root cause:** Renode `v1.17.1`'s `NRF52840_Timer` runs internally at 32-bit width / `1 MHz` and fires IRQ 8 at exact `200 ms` (`5 Hz`) intervals, but does not implement `0x508` (`BITMODE`) register storage. **Firmware retains `TIMER0_BITMODE = 3u`** because real nRF52840 silicon resets to `0` (`16-bit`, max `65,535 µs`).
2. **Additional unsupported Renode peripheral registers observed during Zephyr BLE Controller boot:**
   - `timer0` / `timer1`: `0x508` (`BitMode`), `0x10` (`Shutdown`)
   - `radio`: `0x650` (`RU`), `0x554` (`DataWhiteningInitialValue`), `0x518` (`WHITEEN`), `0x114` (`DeviceMatch`), `0x640` (`DeviceAddressMatchConfiguration`)
   - `FICR`: `0x10000130` (read from non-existing peripheral)
   - Local platform `nrf52840_local.repl` omits remote `ApplySVD @https://dl.antmicro.com/...`.
   - NOT emulated: BLE 5.3/5.4 air-interface RF physics, DC-DC converter efficiency, physical sleep/active current draw.
3. **14 Python regression warnings:**
   - All 14 originate inside third-party **`matplotlib 3.9.2`** calling deprecated **`pyparsing 3.3.3`** APIs (`oneOf`, `parseString`, `resetCache`, `enablePackrat`). Zero warnings originate from `wardrl/` or `tests/`. Kept visible (not suppressed).

## Physical Bench Readiness & Commands (`bench/bench_validate.py`)
```bash
# Detect attached boards & PPK2
.venv/bin/python PHYSICAL_HARDWARE_VERIFICATION/bench/bench_validate.py --detect

# Verify PPK2 open-circuit zero offset & 1 kΩ reference resistor calibration
.venv/bin/python PHYSICAL_HARDWARE_VERIFICATION/bench/bench_validate.py --open-csv open.csv --ref-csv ref_1k.csv --ref-ohm 1000 --vdd 3.0

# Flash ESP32-C3 / ESP32-C6 (replace port)
./PHYSICAL_HARDWARE_VERIFICATION/toolchains/bin/arduino-cli --config-file PHYSICAL_HARDWARE_VERIFICATION/toolchains/arduino/arduino-cli.yaml upload -p /dev/ttyACM0 --fqbn esp32:esp32:esp32c3 --input-dir PHYSICAL_HARDWARE_VERIFICATION/builds/esp32c3_ble_sensor
./PHYSICAL_HARDWARE_VERIFICATION/toolchains/bin/arduino-cli --config-file PHYSICAL_HARDWARE_VERIFICATION/toolchains/arduino/arduino-cli.yaml upload -p /dev/ttyACM1 --fqbn esp32:esp32:esp32c3 --input-dir PHYSICAL_HARDWARE_VERIFICATION/builds/esp32c3_ble_gateway

# Analyze 60 s PPK2 capture against Version 3 nRF52840 ICU target (230.81 µW @ 3.00 V)
.venv/bin/python hardware/version3/measure_ppk2_ble.py --csv bench_capture_60s.csv --vdd 3.0 --target-uw 230.81
```
*(RF WPT charging tests must only be performed in a controlled lab with verified WPC India G.S.R. 45(E) / regulatory compliance. All V1, V2, and V3 configs, checkpoints, and historical results are preserved unchanged.)*
