"""Handover reduction with hysteresis, residence time and switching cost.

Best-instantaneous-SINR association moves patients between access points every
interval. That is what brings the worst-patient time-average down, but it also
causes about a thousand handovers in a 200-interval run. This study asks how
much of that signalling can be removed without losing the freshness gain.

The tail-optimised workload removes backpressure so a sample can be generated
before the previous one is delivered. That lowers the tail from 0.463 s to
0.425 s at a PDR cost of about 0.7 percentage points, still above 99 %. On top
of that workload three knobs are swept:

* ``handover_hysteresis_db``: a new AP must beat the current one by this margin,
* ``min_residence_s``: no handover within this time of the previous one,
* ``handover_penalty``: additive cost applied to a non-current AP.

Selection uses development seeds 701-702. The selected configuration and the
baseline are then evaluated on independent seeds 1001-1003, which were never
used for selection. A configuration is only recommended if it cuts handovers by
at least 50 % *and* keeps the worst-patient time-average at or below 0.450 s
and PDR at or above 99 %.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from .benchmark import run
from .presets import ADAPTIVE_CLOSED_LOOP

SCENARIO = "C"
DEV_SEEDS = (701, 702)
DEV_STEPS = 100
HELDOUT_SEEDS = (1001, 1002, 1003)
HELDOUT_STEPS = 200
TAIL_WORKLOAD = {**ADAPTIVE_CLOSED_LOOP, "adaptive_backpressure": False,
                 # India permits 2.4 GHz operation across channels 1–13. The
                 # four 20 MHz channel plan is still a nominal non-overlap
                 # assumption and is validated separately in spectrum_study.
                 "reuse_channels": 4, "min_patient_rate_bps": 4200.,
                 "association_mode": "sinr", "patient_aoi_target_s": .45}
PRESERVED_WORKLOAD = {**ADAPTIVE_CLOSED_LOOP, "reuse_channels": 4,
                      "min_patient_rate_bps": 4200., "association_mode": "sinr",
                      "patient_aoi_target_s": .45}
TARGET_HANDOVER_REDUCTION = .5
TARGET_TAIL_S = .450
TARGET_PDR = .99

# ``policy`` and ``workload`` are part of the case so one table can contain the
# preserved closed-loop point and the tail-optimised variants.
CASES = {
    "preserved-closed-loop": {"policy": "fair", "workload": PRESERVED_WORKLOAD},
    "tail-optimised-baseline": {"policy": "fair", "workload": TAIL_WORKLOAD},
    "hysteresis-1db": {"policy": "fair", "workload": TAIL_WORKLOAD,
                       "overrides": {"handover_hysteresis_db": 1.}},
    "hysteresis-1.5db": {"policy": "fair", "workload": TAIL_WORKLOAD,
                         "overrides": {"handover_hysteresis_db": 1.5}},
    "hysteresis-2db": {"policy": "fair", "workload": TAIL_WORKLOAD,
                       "overrides": {"handover_hysteresis_db": 2.}},
    "hysteresis-1.5db-res-1s": {"policy": "fair", "workload": TAIL_WORKLOAD,
                                "overrides": {"handover_hysteresis_db": 1.5,
                                              "min_residence_s": 1.}},
    "hysteresis-1.5db-pen-0.2": {"policy": "fair", "workload": TAIL_WORKLOAD,
                                 "overrides": {"handover_hysteresis_db": 1.5,
                                               "handover_penalty": .2}},
    "reuse3-hysteresis-1.5db": {"policy": "fair",
                                "workload": {**TAIL_WORKLOAD, "reuse_channels": 3},
                                "overrides": {"handover_hysteresis_db": 1.5}},
    "hysteresis-0.8db-pen-0.16": {"policy": "fair", "workload": TAIL_WORKLOAD,
                                  "overrides": {"handover_hysteresis_db": .8,
                                                "handover_penalty": .16}},
    "hysteresis-0.8db-res-0.5s": {"policy": "fair", "workload": TAIL_WORKLOAD,
                                  "overrides": {"handover_hysteresis_db": .8,
                                                "min_residence_s": .5}},
    "hysteresis-1db-res-0.5s": {"policy": "fair", "workload": TAIL_WORKLOAD,
                                "overrides": {"handover_hysteresis_db": 1.,
                                              "min_residence_s": .5}},
    "hysteresis-1.1db-pen-0.1": {"policy": "fair", "workload": TAIL_WORKLOAD,
                                 "overrides": {"handover_hysteresis_db": 1.1,
                                               "handover_penalty": .1}},
    "balanced-hysteresis-1db": {"policy": "fair",
                                "workload": {**TAIL_WORKLOAD, "association_mode": "balanced"},
                                "overrides": {"handover_hysteresis_db": 1.}},
}


def evaluate(case, seeds, steps, root):
    spec = CASES[case]
    network = {**spec["workload"], **spec.get("overrides", {})}
    records = []
    for seed in seeds:
        path = root / "runs" / f"{case}-{seed}-{steps}.json"
        if path.is_file():
            record = json.loads(path.read_text())
        else:
            record = run(SCENARIO, spec["policy"], seed, steps, network=network)
            path.write_text(json.dumps(record, indent=1) + "\n")
        records.append(record)
    return {
        "case": case,
        "policy": spec["policy"],
        "reuse_channels": network["reuse_channels"],
        "overrides": spec.get("overrides", {}),
        "seeds": list(seeds),
        "steps": steps,
        "aoi_s": float(np.mean([r["weighted_time_average_aoi_s"] for r in records])),
        "pdr": float(np.mean([r["final_cohort_pdr"] for r in records])),
        "worst_patient_mean_aoi_s": float(np.mean(
            [r["worst_patient_mean_aoi_s"] for r in records])),
        "p95_patient_mean_aoi_s": float(np.mean(
            [r["p95_patient_mean_aoi_s"] for r in records])),
        "peak_aoi_s": float(np.mean([r["worst_patient_peak_aoi_s"] for r in records])),
        "fraction_patients_lt_500ms": float(np.mean(
            [r["fraction_patients_mean_aoi_lt_500ms"] for r in records])),
        "handovers": float(np.mean([r["handovers_final_cohort"] for r in records])),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("outputs/final-research/handover"))
    args = parser.parse_args()
    root = args.output
    (root / "runs").mkdir(parents=True, exist_ok=True)

    dev = [evaluate(case, DEV_SEEDS, DEV_STEPS, root) for case in CASES]
    baseline = next(row for row in dev if row["case"] == "tail-optimised-baseline")
    for row in dev:
        row["handover_reduction"] = 1. - row["handovers"] / max(baseline["handovers"], 1.)
        print(f"dev {row['case']:26s} AoI {row['aoi_s']:.4f} tail "
              f"{row['worst_patient_mean_aoi_s']:.3f} PDR {100 * row['pdr']:.2f} "
              f"handovers {row['handovers']:.0f} (-{100 * row['handover_reduction']:.0f} %)",
              flush=True)

    candidates = [row for row in dev
                  if row["case"] not in {"preserved-closed-loop", "tail-optimised-baseline"}]
    qualified = [row for row in candidates
                 if row["handover_reduction"] >= TARGET_HANDOVER_REDUCTION
                 and row["worst_patient_mean_aoi_s"] <= TARGET_TAIL_S
                 and row["pdr"] >= TARGET_PDR]
    if qualified:
        selected = min(qualified, key=lambda row: (row["worst_patient_mean_aoi_s"],
                                                   row["handovers"]))
        selection_reason = ("Met the 50 % handover, 0.450 s tail and 99 % PDR targets on "
                            "development seeds; selected the lowest tail among them.")
    else:
        selected = min(candidates, key=lambda row: (
            max(0., row["worst_patient_mean_aoi_s"] - TARGET_TAIL_S) * 100
            + max(0., TARGET_HANDOVER_REDUCTION - row["handover_reduction"]) * 10
            + max(0., TARGET_PDR - row["pdr"]) * 10))
        selection_reason = ("No development configuration met all three targets; selected "
                            "the closest trade-off.")

    heldout_cases = ["preserved-closed-loop", "tail-optimised-baseline", selected["case"]]
    heldout = [evaluate(case, HELDOUT_SEEDS, HELDOUT_STEPS, root) for case in heldout_cases]
    heldout_baseline = next(row for row in heldout
                            if row["case"] == "tail-optimised-baseline")
    preserved = next(row for row in heldout if row["case"] == "preserved-closed-loop")
    for row in heldout:
        row["handover_reduction"] = 1. - row["handovers"] / max(
            heldout_baseline["handovers"], 1.)
        row["meets_handover_target"] = bool(
            row["handover_reduction"] >= TARGET_HANDOVER_REDUCTION)
        row["meets_tail_target"] = bool(
            row["worst_patient_mean_aoi_s"] <= TARGET_TAIL_S)
        row["meets_pdr_target"] = bool(row["pdr"] >= TARGET_PDR)
        print(f"heldout {row['case']:26s} AoI {row['aoi_s']:.4f} tail "
              f"{row['worst_patient_mean_aoi_s']:.3f} PDR {100 * row['pdr']:.2f} "
              f"handovers {row['handovers']:.0f} (-{100 * row['handover_reduction']:.0f} %) "
              f"{row['meets_handover_target']}/{row['meets_tail_target']}/"
              f"{row['meets_pdr_target']}", flush=True)

    recommended = next(row for row in heldout if row["case"] == selected["case"])
    if all((recommended["meets_handover_target"], recommended["meets_tail_target"],
            recommended["meets_pdr_target"])):
        conclusion = (f"`{selected['case']}` meets all three targets on independent seeds: "
                      f"{100 * recommended['handover_reduction']:.0f} % fewer handovers, "
                      f"{recommended['worst_patient_mean_aoi_s']:.3f} s worst-patient "
                      f"time-average, {100 * recommended['pdr']:.2f} % PDR. The preserved "
                      f"closed-loop point remains at "
                      f"{preserved['worst_patient_mean_aoi_s']:.3f} s and "
                      f"{100 * preserved['pdr']:.2f} % PDR with "
                      f"{preserved['handovers']:.0f} handovers.")
    else:
        conclusion = (f"`{selected['case']}` reaches "
                      f"{100 * recommended['handover_reduction']:.0f} % fewer handovers, "
                      f"{recommended['worst_patient_mean_aoi_s']:.3f} s tail and "
                      f"{100 * recommended['pdr']:.2f} % PDR. Targets met: handover "
                      f"{recommended['meets_handover_target']}, tail "
                      f"{recommended['meets_tail_target']}, PDR "
                      f"{recommended['meets_pdr_target']}.")

    payload = {
        "protocol": {"scenario": SCENARIO, "dev_seeds": list(DEV_SEEDS),
                     "dev_steps": DEV_STEPS, "heldout_seeds": list(HELDOUT_SEEDS),
                     "heldout_steps": HELDOUT_STEPS,
                     "tail_workload": TAIL_WORKLOAD,
                     "preserved_workload": PRESERVED_WORKLOAD,
                     "targets": {"handover_reduction": TARGET_HANDOVER_REDUCTION,
                                 "worst_patient_mean_aoi_s": TARGET_TAIL_S,
                                 "pdr": TARGET_PDR},
                     "note": ("Development seeds choose the configuration; held-out seeds "
                              "evaluate it. Handover reduction is measured against the "
                              "tail-optimised baseline without hysteresis.")},
        "dev": dev,
        "heldout": heldout,
        "selected": selected["case"],
        "selection_reason": selection_reason,
        "conclusion": conclusion,
    }
    (root / "handover-study.json").write_text(json.dumps(payload, indent=1) + "\n")
    keys = ["case", "policy", "reuse_channels", "aoi_s", "pdr",
            "worst_patient_mean_aoi_s", "p95_patient_mean_aoi_s", "peak_aoi_s",
            "fraction_patients_lt_500ms", "handovers", "handover_reduction"]
    lines = [",".join(keys)]
    for row in heldout:
        lines.append(",".join(str(row[key]) for key in keys))
    (root / "handover-study.csv").write_text("\n".join(lines) + "\n")
    print(conclusion, flush=True)
    print(f"wrote {root / 'handover-study.json'}", flush=True)


if __name__ == "__main__":
    main()
