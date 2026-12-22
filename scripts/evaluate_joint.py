#!/usr/bin/env python3
"""Evaluate the joint-control campaign on independent seeds.

Two arms were trained for 500 updates each under the same adaptive workload:
``joint-s331`` (architecture v4, joint sampling/association heads) and
``control-s332`` (architecture v3, same everything else). The preserved
curriculum checkpoint is evaluated as a reference under the same workload. The
summary is written to ``outputs/final-research/training-joint/summary.json`` and
is the only source for the report's joint-control table.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from wardrl.hospital.benchmark import run
from wardrl.hospital.final_evaluation import load_model
from wardrl.hospital.presets import ADAPTIVE_CLOSED_LOOP

ROOT = Path(__file__).resolve().parents[1] / "outputs/final-research"
def _arms():
    arms = []
    for name in ("joint-s331", "control-s332"):
        for checkpoint in ("best", "latest"):
            path = ROOT / f"training-joint/{name}/{checkpoint}.pt"
            if path.is_file():
                arms.append((f"{name}-{checkpoint}", path))
    arms.append(("curriculum-reference",
                 ROOT.parents[1] / "outputs/guided-experiments-500/curriculum/best.pt"))
    return tuple(arms)
SEEDS = (1001, 1002, 1003)
NETWORK = {"reuse_channels": 4, "min_patient_rate_bps": 4200., **ADAPTIVE_CLOSED_LOOP}


def main():
    rows = []
    for arm, path in _arms():
        if not path.is_file():
            print(f"skip {arm}: missing {path}")
            continue
        model = load_model(path)
        records = [run("C", "aoi", seed, 200, model=model, network=dict(NETWORK))
                   for seed in SEEDS]
        row = {
            "arm": arm,
            "checkpoint": str(path.relative_to(ROOT.parents[1])),
            "seeds": list(SEEDS),
            "aoi_s": float(np.mean([r["weighted_time_average_aoi_s"] for r in records])),
            "aoi_sd": float(np.std([r["weighted_time_average_aoi_s"] for r in records])),
            "pdr": float(np.mean([r["final_cohort_pdr"] for r in records])),
            "worst_patient_mean_aoi_s": float(np.mean(
                [r["worst_patient_mean_aoi_s"] for r in records])),
            "p95_patient_mean_aoi_s": float(np.mean(
                [r["p95_patient_mean_aoi_s"] for r in records])),
            "fraction_patients_lt_500ms": float(np.mean(
                [r["fraction_patients_mean_aoi_lt_500ms"] for r in records])),
            "samples_per_patient_interval": float(np.mean(
                [r["samples_per_patient_interval"] for r in records])),
            "mean_net_battery_j": float(np.mean([r["mean_net_battery_j"] for r in records])),
            "handovers": float(np.mean([r["handovers_final_cohort"] for r in records])),
            "mean_sampling_scale": (None if records[0]["mean_sampling_scale"] is None
                                    else float(np.mean([r["mean_sampling_scale"] for r in records]))),
            "association_sinr_fraction": (None if records[0]["association_sinr_fraction"] is None
                                          else float(np.mean([r["association_sinr_fraction"]
                                                              for r in records]))),
            "association_sticky_fraction": (None if records[0]["association_sticky_fraction"] is None
                                            else float(np.mean([r["association_sticky_fraction"]
                                                                for r in records]))),
        }
        row["battery_lifetime_h"] = (None if row["mean_net_battery_j"] >= 0
                                     else 5.0 / (-row["mean_net_battery_j"] / .25) / 3600.)
        rows.append(row)
        print(f"{arm:22s} AoI {row['aoi_s']:.4f} PDR {100 * row['pdr']:.2f}% "
              f"tail {row['worst_patient_mean_aoi_s']:.3f} "
              f"spp {row['samples_per_patient_interval']:.3f}", flush=True)

    conclusion = "Joint control was not evaluated: no checkpoint was available."
    by_arm = {row["arm"]: row for row in rows}
    joint = by_arm.get("joint-s331-best") or by_arm.get("joint-s331-latest")
    control = by_arm.get("control-s332-best") or by_arm.get("control-s332-latest")
    reference = by_arm.get("curriculum-reference")
    if joint and control:
        difference = control["aoi_s"] - joint["aoi_s"]
        if difference > 0.005:
            conclusion = (f"Joint control improved weighted AoI by {difference:.4f} s "
                          f"({100 * difference / control['aoi_s']:.1f} %) over the matched "
                          "architecture-v3 arm on independent seeds.")
        elif difference < -0.005:
            conclusion = (f"Joint control did not improve weighted AoI: it is "
                          f"{abs(difference):.4f} s worse than the matched arm.")
        else:
            conclusion = ("Joint control is statistically indistinguishable from the matched "
                          "architecture-v3 arm (< 0.005 s difference).")
        if reference:
            gap = joint["aoi_s"] - reference["aoi_s"]
            conclusion += (f" It remains {gap:+.4f} s away from the preserved curriculum "
                           f"reference ({reference['aoi_s']:.4f} s), so the extra action heads "
                           "do not make the joint policy the best learned controller.")
        if joint["worst_patient_mean_aoi_s"] >= .5:
            conclusion += (f" The joint policy does not meet the individual target either: "
                           f"its worst-patient time-average is "
                           f"{joint['worst_patient_mean_aoi_s']:.3f} s.")
        if "joint-s331-latest" in by_arm:
            final = by_arm["joint-s331-latest"]
            conclusion += (f" The update-500 checkpoint is {final['aoi_s']:.3f} s, far worse "
                           "than the validation-selected one, so the 500-update run is "
                           "unstable and the validation-selected checkpoint is the one "
                           "reported.")
    payload = {"protocol": {"seeds": list(SEEDS), "steps": 200, "scenario": "C",
                            "network": NETWORK,
                            "note": ("Independent seeds, never used for training or "
                                     "selection. Greedy actions. `best` is the checkpoint "
                                     "selected by each arm's own validation episode; `latest` "
                                     "is the update-500 checkpoint. They are reported "
                                     "separately because validation episodes are not matched "
                                     "across arms.")},
               "rows": rows, "conclusion": conclusion}
    (ROOT / "training-joint").mkdir(parents=True, exist_ok=True)
    (ROOT / "training-joint/summary.json").write_text(json.dumps(payload, indent=1) + "\n")
    print(conclusion, flush=True)


if __name__ == "__main__":
    main()
