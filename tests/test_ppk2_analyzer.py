"""Unit test for offline PPK2 CSV analyzer (uses synthetic fixture, NOT hardware data)."""
from __future__ import annotations

from pathlib import Path

from hardware.version3.measure_ppk2_ble import analyze_ppk2_csv


def test_ppk2_analyzer_parses_csv_and_checks_budget(tmp_path: Path):
    p = tmp_path / "synthetic_ppk2.csv"
    p.write_text("Timestamp(ms),Current(uA)\n0,76.0\n1000,77.0\n2000,78.0\n")
    res = analyze_ppk2_csv(p, vdd_v=3.0, target_uw=230.81, harvested_uw=479.74)
    assert res["within_15pct_of_target"] is True
    assert res["energy_neutral"] is True
    assert abs(res["mean_power_uw"] - 231.0) < 0.1
