"""MAHDRL Physical Bench Detection, Flashing Helper & PPK2 Calibration Verifier.

Strictly zero-fabrication: detects real USB/serial hardware, checks PPK2
calibration tolerances on real CSV exports, and compares measured power
against Version 3 model targets (230.81 uW ICU / 137.8 uW normal @ 3.0 V).
If no hardware is attached, reports ``NOT VERIFIED`` honestly.
"""
from __future__ import annotations

import argparse
import csv
import glob
import json
import math
from pathlib import Path
from typing import Any


V3_TARGETS = {
    "nrf52840_icu_uw": 230.81,
    "nrf52840_normal_uw": 137.80,
    "vdd_nrf52840_v": 3.00,
    "vdd_esp32c3_v": 3.30,
    "tx_0dbm_ma": 4.8,
    "rx_1m_ma": 4.6,
    "sleep_system_on_ua": 1.5,
    "max_wake_latency_p99_ms": 50.0,
    "max_icu_aoi_ms": 500.0,
    "max_tx_power_dbm": 17.0,
    "datasheet_tolerance_pct": 15.0,
}


def detect_hardware() -> dict[str, Any]:
    tty_usb = sorted(glob.glob("/dev/ttyUSB*"))
    tty_acm = sorted(glob.glob("/dev/ttyACM*"))
    by_id = sorted(glob.glob("/dev/serial/by-id/*"))
    matched_devices: list[str] = []
    for path in by_id:
        low = path.lower()
        if any(k in low for k in ("nordic", "segger", "j-link", "ppk", "espressif", "esp32", "cp210", "ch340", "ftdi")):
            matched_devices.append(path)
    attached = bool(tty_usb or tty_acm or matched_devices)
    return {
        "hardware_detected": attached,
        "status": "READY_FOR_BENCH" if attached else "NOT VERIFIED",
        "reason": None if attached else "NO_USB_SERIAL",
        "tty_usb": tty_usb,
        "tty_acm": tty_acm,
        "serial_by_id": by_id,
        "matched_radio_or_profiler": matched_devices,
    }


def verify_ppk2_calibration(
    open_csv: Path | None = None,
    ref_csv: Path | None = None,
    ref_resistor_ohm: float = 1000.0,
    vdd_v: float = 3.0,
) -> dict[str, Any]:
    """Validate PPK2 zero-current offset and known-resistor gain accuracy."""
    result: dict[str, Any] = {
        "vdd_v": vdd_v,
        "ref_resistor_ohm": ref_resistor_ohm,
        "open_circuit_check": None,
        "reference_load_check": None,
        "calibrated": False,
    }
    if open_csv and open_csv.exists():
        vals = _read_current_ua(open_csv)
        mean_ua = sum(vals) / len(vals)
        max_abs_ua = max(abs(x) for x in vals)
        ok = abs(mean_ua) <= 0.5 and max_abs_ua <= 5.0
        result["open_circuit_check"] = {
            "csv": str(open_csv),
            "samples": len(vals),
            "mean_offset_ua": round(mean_ua, 4),
            "max_abs_ua": round(max_abs_ua, 4),
            "gate": "|mean| <= 0.5 uA and max <= 5.0 uA",
            "pass": ok,
        }
    if ref_csv and ref_csv.exists():
        vals = _read_current_ua(ref_csv)
        mean_ua = sum(vals) / len(vals)
        expected_ua = (vdd_v / ref_resistor_ohm) * 1e6
        err_pct = abs(mean_ua - expected_ua) / expected_ua * 100.0
        ok = err_pct <= 2.0
        result["reference_load_check"] = {
            "csv": str(ref_csv),
            "samples": len(vals),
            "measured_mean_ua": round(mean_ua, 2),
            "expected_ua": round(expected_ua, 2),
            "error_pct": round(err_pct, 3),
            "gate": "error <= 2.0%",
            "pass": ok,
        }
    checks = [c for c in (result["open_circuit_check"], result["reference_load_check"]) if c is not None]
    result["calibrated"] = len(checks) == 2 and all(c["pass"] for c in checks)
    return result


def compare_against_v3(
    mean_power_uw: float,
    tx_ma: float | None = None,
    rx_ma: float | None = None,
    sleep_ua: float | None = None,
    wake_p99_ms: float | None = None,
    max_aoi_ms: float | None = None,
    rectenna_dc_uw: float | None = None,
    rf_incident_uw: float | None = None,
) -> dict[str, Any]:
    tol = V3_TARGETS["datasheet_tolerance_pct"] / 100.0
    icu_target = V3_TARGETS["nrf52840_icu_uw"]
    gates: dict[str, Any] = {
        "icu_power_within_15pct": abs(mean_power_uw - icu_target) <= tol * icu_target,
    }
    if tx_ma is not None:
        gates["tx_current_within_15pct"] = abs(tx_ma - V3_TARGETS["tx_0dbm_ma"]) <= tol * V3_TARGETS["tx_0dbm_ma"]
    if rx_ma is not None:
        gates["rx_current_within_15pct"] = abs(rx_ma - V3_TARGETS["rx_1m_ma"]) <= tol * V3_TARGETS["rx_1m_ma"]
    if sleep_ua is not None:
        gates["sleep_current_within_15pct"] = abs(sleep_ua - V3_TARGETS["sleep_system_on_ua"]) <= tol * V3_TARGETS["sleep_system_on_ua"]
    if wake_p99_ms is not None:
        gates["wake_p99_le_50ms"] = wake_p99_ms <= V3_TARGETS["max_wake_latency_p99_ms"]
    if max_aoi_ms is not None:
        gates["max_aoi_le_500ms"] = max_aoi_ms <= V3_TARGETS["max_icu_aoi_ms"]
    efficiency = None
    net_uw = None
    if rectenna_dc_uw is not None:
        net_uw = round(rectenna_dc_uw - mean_power_uw, 2)
        gates["energy_neutral"] = net_uw >= 0.0
        if rf_incident_uw and rf_incident_uw > 0:
            efficiency = round((rectenna_dc_uw / rf_incident_uw) * 100.0, 2)
    return {
        "measured_mean_power_uw": mean_power_uw,
        "v3_icu_target_uw": icu_target,
        "rectenna_dc_uw": rectenna_dc_uw,
        "rectenna_conversion_efficiency_pct": efficiency,
        "net_power_uw": net_uw,
        "gates": gates,
        "all_evaluated_gates_passed": all(gates.values()),
    }


def _read_current_ua(csv_path: Path) -> list[float]:
    out: list[float] = []
    with csv_path.open() as f:
        for row in csv.DictReader(f):
            val = float(row["Current(uA)"])
            if math.isfinite(val):
                out.append(val)
    if not out:
        raise ValueError(f"Empty or invalid PPK2 CSV: {csv_path}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="MAHDRL physical bench detector & PPK2 calibration verifier")
    ap.add_argument("--detect", action="store_true", help="Detect attached radio boards and PPK2")
    ap.add_argument("--open-csv", type=Path, help="PPK2 open-circuit zero-offset capture CSV")
    ap.add_argument("--ref-csv", type=Path, help="PPK2 known-resistor calibration capture CSV")
    ap.add_argument("--ref-ohm", type=float, default=1000.0)
    ap.add_argument("--vdd", type=float, default=3.0)
    args = ap.parse_args()

    payload: dict[str, Any] = {
        "evidence_class": "PHYSICAL_BENCH_READINESS",
        "detection": detect_hardware(),
        "v3_targets": V3_TARGETS,
    }
    if args.open_csv or args.ref_csv:
        payload["calibration"] = verify_ppk2_calibration(args.open_csv, args.ref_csv, args.ref_ohm, args.vdd)
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
