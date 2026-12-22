"""Individual-stream AoI (tail) study and energy/sampling Pareto.

The closed-loop sampling workload reaches 0.390 s weighted AoI on held-out
seeds, but the cohort average hides a tail: a few beds stay above 500 ms because
they are attached to a weak access point. This module measures the mechanisms
that can move that tail, and the price of each:

1. ``policy_tail`` - schedulers under one fixed deployment workload.
2. ``association`` - AP association rule and inter-ward reuse factor.
3. ``energy`` - sampling rate versus battery lifetime.
4. ``modes`` - static (fixed association plan) versus dynamic (per-interval
   reassociation) hospitals, on independent seeds.

Every number is produced by the shared simulator and written to
``outputs/final-research/tail/``; nothing is asserted from the report text.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path

import numpy as np

from .benchmark import run
from .presets import ADAPTIVE_CLOSED_LOOP

BASE = {"reuse_channels": 4, "min_patient_rate_bps": 4200.,
        "association_mode": "sinr", "patient_aoi_target_s": .45,
        **ADAPTIVE_CLOSED_LOOP}

SCENARIO = "C"
STEPS = 200
SELECT_SEEDS = (701, 702, 703)
HELDOUT_SEEDS = (1001, 1002, 1003)
POLICIES = ("aoi", "fair", "predictive", "aoi_reliability", "equal")


def summary(records):
    def mean(key):
        values = [record[key] for record in records if record.get(key) is not None]
        return float(np.mean(values)) if values else None

    aoi = mean("weighted_time_average_aoi_s")
    net = mean("mean_net_battery_j")
    return {
        "runs": len(records),
        "aoi_s": aoi,
        "aoi_sd": float(np.std([r["weighted_time_average_aoi_s"] for r in records])),
        "pdr": mean("final_cohort_pdr"),
        "violation_fraction": mean("deadline_violation_fraction"),
        "worst_patient_mean_aoi_s": mean("worst_patient_mean_aoi_s"),
        "p95_patient_mean_aoi_s": mean("p95_patient_mean_aoi_s"),
        "mean_patient_mean_aoi_s": float(np.mean([np.mean(r["patient_mean_aoi_s"])
                                                  for r in records])),
        "fraction_patients_lt_500ms": mean("fraction_patients_mean_aoi_lt_500ms"),
        "worst_patient_peak_aoi_s": mean("worst_patient_peak_aoi_s"),
        "samples_per_patient_interval": mean("samples_per_patient_interval"),
        "attempts_per_delivery": mean("attempts_per_delivery"),
        "handovers": mean("handovers_final_cohort"),
        "mean_net_battery_j": net,
        "battery_lifetime_h": (None if net is None or net >= 0
                               else 5.0 / (-net / 0.25) / 3600.),
    }


def _execute(records, tag, network, policy, seed, mode):
    path = records["root"] / "runs" / f"{SCENARIO}-{tag}-{policy}-{seed}-{mode}.json"
    if path.is_file():
        record = json.loads(path.read_text())
    else:
        record = run(SCENARIO, policy, seed, STEPS, network=network, mode=mode)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record, indent=1) + "\n")
    record["tag"] = tag
    return record


def section(records, tag, cases, policies, seeds, mode=None):
    rows = []
    for case, overrides in cases.items():
        network = replace_network(BASE, overrides)
        for policy in policies:
            gathered = [_execute(records, f"{tag}-{case}", network, policy, seed, mode)
                        for seed in seeds]
            row = {"case": case, "policy": policy, "mode": mode or "dynamic",
                   **summary(gathered)}
            rows.append(row)
            print(f"{tag:10s} {case:16s} {policy:16s} "
                  f"AoI {row['aoi_s']:.4f} PDR {100 * row['pdr']:.2f}% "
                  f"tail {row['worst_patient_mean_aoi_s']:.3f} "
                  f"<500ms {100 * (row['fraction_patients_lt_500ms'] or 0):.0f}%",
                  flush=True)
    return rows


def replace_network(base, overrides):
    network = dict(base)
    network.update(overrides)
    return network


def write_csv(path, rows):
    if not rows:
        path.write_text("")
        return
    columns = list(rows[0])
    lines = [",".join(columns)]
    for row in rows:
        values = []
        for column in columns:
            value = row.get(column)
            if value is None:
                values.append("")
            elif isinstance(value, float):
                values.append(f"{value:.6g}")
            else:
                values.append(str(value))
        lines.append(",".join(values))
    path.write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("outputs/final-research/tail"))
    parser.add_argument("--select-seeds", type=int, nargs="+", default=list(SELECT_SEEDS))
    parser.add_argument("--heldout-seeds", type=int, nargs="+", default=list(HELDOUT_SEEDS))
    args = parser.parse_args()
    root = args.output
    (root / "runs").mkdir(parents=True, exist_ok=True)
    records = {"root": root}

    policy_rows = section(records, "policy", {"deployment": {}}, POLICIES,
                          args.heldout_seeds)
    association_rows = section(records, "assoc", {
        "reuse3-balanced": {"reuse_channels": 3, "association_mode": "balanced"},
        "reuse3-sinr": {"reuse_channels": 3, "association_mode": "sinr"},
        "reuse3-sticky": {"reuse_channels": 3, "association_mode": "sticky"},
        "reuse4-balanced": {"reuse_channels": 4, "association_mode": "balanced"},
        "reuse4-sinr": {"reuse_channels": 4, "association_mode": "sinr"},
        "reuse4-sticky": {"reuse_channels": 4, "association_mode": "sticky"},
        "reuse5-sinr": {"reuse_channels": 5, "association_mode": "sinr"},
        "reuse6-sinr": {"reuse_channels": 6, "association_mode": "sinr"},
    }, ("fair",), args.heldout_seeds)
    energy_rows = section(records, "energy", {
        "scale-1.00": {"sampling_scale": 1.0},
        "scale-1.25": {"sampling_scale": 1.25},
        "scale-1.50": {"sampling_scale": 1.5},
        "scale-2.00": {"sampling_scale": 2.0},
        "scale-2.50": {"sampling_scale": 2.5},
    }, ("fair",), args.heldout_seeds)
    mode_rows = []
    for mode in ("dynamic", "static"):
        mode_rows.extend(section(records, f"mode-{mode}", {"deployment": {}}, ("fair",),
                                 args.heldout_seeds, mode=mode))

    payload = {
        "protocol": {
            "scenario": SCENARIO, "steps": STEPS,
            "select_seeds": args.select_seeds, "heldout_seeds": args.heldout_seeds,
            "base_network": BASE, "policies": list(POLICIES),
            "evidence": {"propagation": "model", "rectenna": "ngspice lookup table",
                         "hardware_measurement": "none"},
            "note": ("Seeds 701-703 selected the mechanism; seeds 1001-1003 are "
                     "independent and were not used for any selection. Static mode "
                     "keeps the AP association fixed; dynamic mode may reassociate "
                     "every interval."),
        },
        "policy": {"rows": policy_rows},
        "association": {"rows": association_rows},
        "energy": {"rows": energy_rows},
        "modes": {"rows": mode_rows},
    }
    (root / "tail-study.json").write_text(json.dumps(payload, indent=1) + "\n")
    for name, rows in (("policy", policy_rows), ("association", association_rows),
                       ("energy", energy_rows), ("modes", mode_rows)):
        write_csv(root / f"{name}.csv", rows)
    print(f"wrote {root / 'tail-study.json'}", flush=True)


if __name__ == "__main__":
    main()
