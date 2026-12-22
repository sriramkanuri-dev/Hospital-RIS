#!/usr/bin/env python3
"""Matched development-seed handover sweep for the 110-bed event model."""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from dataclasses import replace
from pathlib import Path

from wardrl.hospital.presets import ADAPTIVE_CLOSED_LOOP, DEPLOYMENT
from wardrl.hospital.settings import HospitalSettings
from icu_event_driven_study import evaluate


CASES = {
    "baseline": {},
    "hyst-0.5db": {"handover_hysteresis_db": .5},
    "hyst-1db": {"handover_hysteresis_db": 1.},
    "hyst-1.5db": {"handover_hysteresis_db": 1.5},
    "hyst-0.5db-res-0.5s": {"handover_hysteresis_db": .5, "min_residence_s": .5},
    "hyst-1db-res-0.5s": {"handover_hysteresis_db": 1., "min_residence_s": .5},
    "hyst-0.5db-pen-0.05": {"handover_hysteresis_db": .5, "handover_penalty": .05},
    "sticky-association": {"association_mode": "sticky"},
    "sticky-hyst-0.5db": {"association_mode": "sticky", "handover_hysteresis_db": .5},
    "balanced-association": {"association_mode": "balanced"},
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, default=Path("configs/hospital_v2.json"))
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--seeds", type=int, nargs="+", default=(701, 702, 703))
    ap.add_argument("--steps", type=int, default=200)
    ap.add_argument("--cases", nargs="+", choices=tuple(CASES), default=tuple(CASES))
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    base = HospitalSettings.load(args.config)
    common = {**DEPLOYMENT, **ADAPTIVE_CLOSED_LOOP, "association_mode": "sinr",
              "patient_aoi_target_s": .45, "initial_battery_j": base.network.battery_capacity_j,
              "event_driven_packets": True}
    rows = []
    selected_cases = {name: CASES[name] for name in args.cases}
    if "baseline" not in selected_cases:
        raise SystemExit("--cases must include baseline for matched handover comparison")
    for name, overrides in selected_cases.items():
        settings = HospitalSettings(base.topology, replace(base.network, **{**common, **overrides}),
                                     base.radio, base.infrastructure_power)
        for seed in args.seeds:
            path = args.output / f"{name}-seed{seed}.json"
            if path.is_file():
                row = json.loads(path.read_text())
            else:
                row = evaluate(settings, "fair", "event-driven", seed, args.steps)
                row["case"], row["association_overrides"] = name, overrides
                path.write_text(json.dumps(row, indent=2) + "\n")
            rows.append(row)
            print(f"{name:24s} seed={seed} AoI={row['hospital_weighted_time_average_aoi_s']:.3f}s "
                  f"tail={row['hospital']['worst_patient_mean_aoi_s']:.3f}s "
                  f"PDR={row['hospital']['pdr']*100:.4f}% "
                  f"handover={row['hospital']['handovers']}", flush=True)
    by_case = {}
    for name in selected_cases:
        group = [r for r in rows if r["case"] == name]
        by_case[name] = {
            "n": len(group), "seeds": args.seeds,
            "weighted_aoi_mean_s": statistics.mean(r["hospital_weighted_time_average_aoi_s"] for r in group),
            "icu_aoi_mean_s": statistics.mean(r["icu"]["mean_time_average_aoi_s"] for r in group),
            "worst_patient_mean_aoi_s": statistics.mean(r["hospital"]["worst_patient_mean_aoi_s"] for r in group),
            "pdr_mean": statistics.mean(r["hospital"]["pdr"] for r in group),
            "icu_pdr_mean": statistics.mean(r["icu"]["pdr"] for r in group),
            "deadline_mean": statistics.mean(r["hospital"]["deadline_violation_fraction"] for r in group),
            "handovers_mean": statistics.mean(r["hospital"]["handovers"] for r in group),
            "max_instantaneous_peak_mean_s": statistics.mean(r["hospital"]["max_instantaneous_peak_aoi_s"] for r in group),
        }
    baseline = by_case["baseline"]["handovers_mean"]
    for name, summary in by_case.items():
        summary["handover_reduction"] = 1 - summary["handovers_mean"] / max(1., baseline)
        summary["meets_dev_targets"] = bool(summary["handover_reduction"] >= .5 and
            summary["worst_patient_mean_aoi_s"] < .45 and summary["pdr_mean"] > .99)
    payload = {"protocol": {"topology": "110 beds, including immutable Critical ICU",
        "event timing": "modeled within-slot effective-goodput timing; not Wi-Fi MAC",
        "workload": common, "seeds": args.seeds, "steps": args.steps,
        "selection": "development only; any selected candidate requires separate held-out evaluation"},
        "summary": by_case, "runs": rows}
    (args.output / "summary.json").write_text(json.dumps(payload, indent=2) + "\n")
    with (args.output / "summary.csv").open("w", newline="") as f:
        fields = ["case", "weighted_aoi_mean_s", "icu_aoi_mean_s", "worst_patient_mean_aoi_s",
                  "pdr_mean", "icu_pdr_mean", "deadline_mean", "handovers_mean",
                  "handover_reduction", "max_instantaneous_peak_mean_s", "meets_dev_targets"]
        writer = csv.DictWriter(f, fieldnames=fields); writer.writeheader()
        for name, summary in by_case.items():
            writer.writerow({key: value for key, value in {"case": name, **summary}.items()
                             if key in fields})


if __name__ == "__main__": main()
