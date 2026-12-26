"""Unit tests for physical bench detection & PPK2 calibration verifier.

All CSV fixtures are synthetic software unit tests — NOT physical measurements.
"""
from __future__ import annotations

import csv
from pathlib import Path

from PHYSICAL_HARDWARE_VERIFICATION.bench.bench_validate import (
    compare_against_v3,
    verify_ppk2_calibration,
)


def _write_csv(path: Path, values: list[float]) -> Path:
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Timestamp(ms)", "Current(uA)"])
        for i, v in enumerate(values):
            w.writerow([i, v])
    return path


def test_ppk2_calibration_passes_within_tolerance(tmp_path: Path):
    open_csv = _write_csv(tmp_path / "open.csv", [0.1, -0.1, 0.2, 0.0, -0.2])
    ref_csv = _write_csv(tmp_path / "ref.csv", [3005.0, 2998.0, 3002.0, 2999.0])
    res = verify_ppk2_calibration(open_csv, ref_csv, ref_resistor_ohm=1000.0, vdd_v=3.0)
    assert res["calibrated"] is True
    assert res["open_circuit_check"]["pass"] is True
    assert res["reference_load_check"]["pass"] is True


def test_ppk2_calibration_rejects_excessive_drift(tmp_path: Path):
    open_csv = _write_csv(tmp_path / "open_bad.csv", [3.0, 2.8, 3.2])
    ref_csv = _write_csv(tmp_path / "ref_bad.csv", [3300.0, 3310.0])
    res = verify_ppk2_calibration(open_csv, ref_csv, ref_resistor_ohm=1000.0, vdd_v=3.0)
    assert res["calibrated"] is False
    assert res["open_circuit_check"]["pass"] is False
    assert res["reference_load_check"]["pass"] is False


def test_compare_against_v3_gates():
    res = compare_against_v3(
        mean_power_uw=230.0,
        tx_ma=4.8,
        rx_ma=4.6,
        sleep_ua=1.5,
        wake_p99_ms=22.0,
        max_aoi_ms=250.0,
        rectenna_dc_uw=260.0,
        rf_incident_uw=1000.0,
    )
    assert res["all_evaluated_gates_passed"] is True
    assert res["rectenna_conversion_efficiency_pct"] == 26.0
    assert res["net_power_uw"] == 30.0
