"""Offline PPK2 CSV analyzer for Version 3 BLE energy-neutrality bench validation.

Does NOT fabricate measurements; expects a real Nordic PPK2 CSV export
(columns: ``Timestamp(ms)``, ``Current(uA)``).
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np


def analyze_ppk2_csv(csv_path: Path, vdd_v: float, target_uw: float, harvested_uw: float = 0.0) -> dict:
    ts, cur_ua = [], []
    with csv_path.open() as f:
        reader = csv.DictReader(f)
        for row in reader:
            ts.append(float(row["Timestamp(ms)"]))
            cur_ua.append(float(row["Current(uA)"]))
    if not cur_ua:
        raise ValueError(f"empty PPK2 CSV: {csv_path}")
    cur = np.asarray(cur_ua, dtype=float)
    pwr_uw = cur * float(vdd_v)
    mean_uw = float(pwr_uw.mean())
    p99_uw = float(np.percentile(pwr_uw, 99))
    dur_s = (ts[-1] - ts[0]) * 1e-3 if len(ts) > 1 else 0.0
    net_uw = float(harvested_uw) - mean_uw
    return {
        "csv": str(csv_path),
        "duration_s": round(dur_s, 3),
        "vdd_v": vdd_v,
        "mean_current_ua": round(float(cur.mean()), 2),
        "mean_power_uw": round(mean_uw, 2),
        "p99_power_uw": round(p99_uw, 2),
        "datasheet_target_uw": target_uw,
        "within_15pct_of_target": abs(mean_uw - target_uw) <= 0.15 * target_uw,
        "harvested_uw": harvested_uw,
        "net_power_uw": round(net_uw, 2),
        "energy_neutral": net_uw >= 0.0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True, type=Path)
    ap.add_argument("--vdd", type=float, default=3.0)
    ap.add_argument("--target-uw", type=float, default=230.81)
    ap.add_argument("--harvested-uw", type=float, default=0.0)
    args = ap.parse_args()
    print(json.dumps(analyze_ppk2_csv(args.csv, args.vdd, args.target_uw, args.harvested_uw), indent=2))


if __name__ == "__main__":
    main()
