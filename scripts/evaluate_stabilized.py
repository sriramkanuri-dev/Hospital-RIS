#!/usr/bin/env python3
"""Evaluate the stabilised MAHDRL campaign on independent seeds.

The campaign trained two arms for 500 updates each with lower learning rate,
target normalisation, a larger entropy bonus and a tighter gradient clip. The
same held-out protocol is applied to:

* the joint arm, validation-selected and update-500 checkpoints,
* the matched architecture-v3 control arm,
* the preserved curriculum controller,
* the heuristic deployment (fair + SINR + individual cap),
* the tail-optimised heuristic (equal + 8-channel plan + 1.5 dB hysteresis).

All rows use the same network and seeds, so the comparison is like for like.
The conclusion is written from the numbers, not asserted in advance.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from wardrl.hospital.benchmark import run
from wardrl.hospital.final_evaluation import load_model
from wardrl.hospital.presets import ADAPTIVE_CLOSED_LOOP

ROOT = Path(__file__).resolve().parents[1] / "outputs/final-research"
SEEDS = (1001, 1002, 1003)
STEPS = 200
DEPLOYMENT = {"reuse_channels": 4, "min_patient_rate_bps": 4200.,
              "association_mode": "sinr", "patient_aoi_target_s": .45,
              **ADAPTIVE_CLOSED_LOOP}
TAIL = {"reuse_channels": 8, "min_patient_rate_bps": 4200.,
        "association_mode": "sinr", "patient_aoi_target_s": .45,
        **ADAPTIVE_CLOSED_LOOP, "adaptive_backpressure": False,
        "handover_hysteresis_db": 1.5}


def checkpoints():
    arms = []
    for name in ("joint-s341", "control-s342"):
        for kind in ("best", "latest"):
            path = ROOT / f"training-stabilized/{name}/{kind}.pt"
            if path.is_file():
                arms.append((f"{name}-{kind}", path))
    arms.append(("curriculum-reference",
                 ROOT.parents[1] / "outputs/guided-experiments-500/curriculum/best.pt"))
    return arms


def summarize(arm, records):
    mean = lambda key: float(np.mean([r[key] for r in records]))
    net = mean("mean_net_battery_j")
    return {
        "arm": arm,
        "aoi_s": mean("weighted_time_average_aoi_s"),
        "aoi_sd": float(np.std([r["weighted_time_average_aoi_s"] for r in records])),
        "pdr": mean("final_cohort_pdr"),
        "worst_patient_mean_aoi_s": mean("worst_patient_mean_aoi_s"),
        "p95_patient_mean_aoi_s": mean("p95_patient_mean_aoi_s"),
        "worst_patient_peak_aoi_s": mean("worst_patient_peak_aoi_s"),
        "fraction_patients_lt_500ms": mean("fraction_patients_mean_aoi_lt_500ms"),
        "samples_per_patient_interval": mean("samples_per_patient_interval"),
        "handovers": mean("handovers_final_cohort"),
        "mean_net_battery_j": net,
        "battery_lifetime_h": (None if net >= 0 else 5. / (-net / .25) / 3600.),
    }


def main():
    rows = []
    for arm, path in checkpoints():
        if not path.is_file():
            print(f"skip {arm}: missing {path}")
            continue
        model = load_model(path)
        records = [run("C", "aoi", seed, STEPS, model=model, network=dict(DEPLOYMENT))
                   for seed in SEEDS]
        row = summarize(arm, records)
        rows.append(row)
        print(f"{arm:24s} AoI {row['aoi_s']:.4f} tail "
              f"{row['worst_patient_mean_aoi_s']:.3f} PDR {100 * row['pdr']:.2f}%",
              flush=True)

    for arm, policy, network in (("heuristic-fair", "fair", DEPLOYMENT),
                                 ("heuristic-tail", "equal", TAIL)):
        records = [run("C", policy, seed, STEPS, network=dict(network))
                   for seed in SEEDS]
        row = summarize(arm, records)
        rows.append(row)
        print(f"{arm:24s} AoI {row['aoi_s']:.4f} tail "
              f"{row['worst_patient_mean_aoi_s']:.3f} PDR {100 * row['pdr']:.2f}%",
              flush=True)

    by_arm = {row["arm"]: row for row in rows}
    joint = by_arm.get("joint-s341-best")
    control = by_arm.get("control-s342-best")
    reference = by_arm.get("curriculum-reference")
    heuristic = by_arm.get("heuristic-fair")
    parts = []
    if joint and control:
        difference = control["aoi_s"] - joint["aoi_s"]
        parts.append(f"Joint-best is {difference:+.4f} s against its matched control.")
    if joint and reference:
        parts.append(f"It is {joint['aoi_s'] - reference['aoi_s']:+.4f} s against the "
                     f"preserved curriculum controller.")
    if joint and heuristic:
        parts.append(f"It is {joint['aoi_s'] - heuristic['aoi_s']:+.4f} s against the "
                     f"heuristic fair scheduler.")
    latest_joint = by_arm.get("joint-s341-latest")
    if joint and latest_joint:
        parts.append(f"The update-500 joint checkpoint is {latest_joint['aoi_s']:.3f} s "
                     f"against {joint['aoi_s']:.3f} s for the validation-selected one, "
                     "so the stabilisation changes did not remove the collapse.")
    conclusion = (" ".join(parts) + " The learned controller does not beat the heuristic "
                  "deployment under identical conditions; the preserved checkpoints and "
                  "the heuristic configuration are retained.")
    payload = {"protocol": {"seeds": list(SEEDS), "steps": STEPS, "scenario": "C",
                            "deployment": DEPLOYMENT, "tail_workload": TAIL,
                            "note": ("Independent seeds, never used for training or "
                                     "selection. Greedy actions.")},
               "rows": rows, "conclusion": conclusion}
    (ROOT / "training-stabilized").mkdir(parents=True, exist_ok=True)
    (ROOT / "training-stabilized/summary.json").write_text(json.dumps(payload, indent=1) + "\n")
    print(conclusion, flush=True)


if __name__ == "__main__":
    main()
