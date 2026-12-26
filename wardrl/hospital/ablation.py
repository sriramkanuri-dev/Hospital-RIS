"""Factor ablations for the deployment decisions reported in the final study.

Every row is a real simulation run of the shared environment. The ablation is
seeded, bounded and resumable: results are appended to a JSON file and reused
when the same configuration is requested again.

Factors
  reuse        inter-ward co-channel reuse factor (1 = historical deployment)
  objective    passive-RIS codebook selection objective
  codebook     targeted phase-alignment codebook vs greedy submodular design
  attempts     hard cap on intra-interval packet attempts per patient
  minrate      per-patient minimum allocated rate
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import itertools
import json
import math
from pathlib import Path

import numpy as np

from .benchmark import scenario
from .sim import HospitalSimulation, WardAction
from .topology import HospitalTopology


def evaluate(config_overrides=None, radio_overrides=None, policy="aoi", seed=911, steps=200,
             scenario_name="C"):
    """One deterministic episode, returning the reported metrics."""
    topology, config, radio = scenario(scenario_name)
    if config_overrides:
        config = replace(config, **config_overrides)
    if radio_overrides:
        radio = replace(radio, **radio_overrides)
    simulation = HospitalSimulation(HospitalTopology(topology), config, radio, seed)
    codes = {}
    snapshot = simulation.snapshot()
    values, ages, deadlines = [], [], []
    for _ in range(steps):
        actions = {}
        for ward_id, channel in simulation.radios.items():
            if ward_id not in codes or codes[ward_id][0] is not channel:
                codes[ward_id] = (channel, channel.coverage_code())
            actions[ward_id] = WardAction(code=int(codes[ward_id][1]))
        snapshot = simulation.step(policy=policy, actions=actions)
        values.append(snapshot["metrics"]["weighted_interval_mean_aoi_s"])
        for row in snapshot["patients"]:
            ages.append(row["aoi_s"])
            deadlines.append(row["aoi_s"] > row["deadline_s"])
    patients = snapshot["patients"]
    priority = snapshot["priority_metrics"]
    goodput = [row["goodput_bps"] for row in patients]
    delivery = [row["received"] / max(1, row["offered"]) for row in patients]
    return {
        "scenario": scenario_name, "policy": policy, "seed": seed, "steps": steps,
        "reuse_channels": config.reuse_channels,
        "min_patient_rate_bps": config.min_patient_rate_bps,
        "max_attempts_per_interval": config.max_attempts_per_interval,
        "codebook_mode": radio.codebook_mode,
        "code_objective": radio.code_objective,
        "weighted_time_average_aoi_s": float(np.mean(values)),
        "final_cohort_pdr": (sum(row["received"] for row in patients)
                             / max(1, sum(row["offered"] for row in patients))),
        "deadline_violation_fraction": float(np.mean(deadlines)),
        "critical_aoi_s": priority["critical"]["mean_aoi_s"],
        "moderate_aoi_s": priority["moderate"]["mean_aoi_s"],
        "normal_aoi_s": priority["normal"]["mean_aoi_s"],
        "aoi_p95_s": float(np.percentile(ages, 95)),
        "aoi_max_s": float(np.max(ages)),
        "mean_per_patient_goodput_bps": float(np.mean(goodput)),
        "jain_delivery": float(np.sum(delivery) ** 2
                               / (len(delivery) * np.sum(np.square(delivery))))
        if np.sum(delivery) > 0 else 0.,
        "starved_fraction": float(np.mean([row["received"] == 0 for row in patients])),
        "mean_net_battery_j": float(np.mean([row["battery_net_j"] for row in patients])),
        "mean_stored_j": float(np.mean([row["stored_j"] for row in patients])),
        "mean_rf_w": float(np.mean([row["rf_w"] for row in patients])),
        "mean_dc_w": float(np.mean([row["dc_w"] for row in patients])),
        "energy_outage_fraction": float(np.mean([row["outage"] for row in patients])),
        "codebook_size": len(simulation.radios[1].codebook),
    }


def plan(seed, steps):
    """The full factor matrix, as (label, config overrides, radio overrides, policy)."""
    rows = []
    for reuse in (1, 2, 3):
        for policy in ("aoi", "aoi_sparse", "edf", "random", "static_priority"):
            rows.append((f"reuse{reuse}-{policy}", {"reuse_channels": reuse}, {}, policy))
    for objective in ("meanlog", "minimax", "sum", "success"):
        rows.append((f"objective-{objective}", {"reuse_channels": 3},
                     {"code_objective": objective}, "aoi"))
    for mode in ("targeted", "greedy"):
        rows.append((f"codebook-{mode}", {"reuse_channels": 3},
                     {"codebook_mode": mode}, "aoi"))
    for attempts in (1, 2, 4, 8, 16):
        rows.append((f"attempts-{attempts}", {"reuse_channels": 1,
                                              "max_attempts_per_interval": attempts}, {},
                     "aoi_sparse"))
    for rate in (250., 1000., 4200., 6000.):
        rows.append((f"minrate-{rate:g}", {"reuse_channels": 3,
                                           "min_patient_rate_bps": rate}, {}, "aoi"))
    # Air-interface capacity check: four times the historical ward budget on the
    # historical single channel. More airtime raises interference and therefore
    # retransmissions, so this is a congestion-collapse test, not a speed-up.
    rows.append(("rate-4x", {"reuse_channels": 1, "ward_rate_bps": 384000.}, {}, "aoi"))
    for policy in ("aoi_reliability",):
        rows.append((f"reuse3-{policy}", {"reuse_channels": 3}, {}, policy))
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("outputs/final-research/ablation"))
    parser.add_argument("--seeds", type=int, nargs="+", default=[911, 912, 913])
    parser.add_argument("--steps", type=int, default=200)
    parser.add_argument("--scenario", default="C")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    path = args.output / f"ablation-{args.scenario}.json"
    records = [] if args.force or not path.is_file() else json.loads(path.read_text())
    seen = {(row["label"], row["seed"]) for row in records}
    for label, configuration, radio_configuration, policy in plan(args.seeds[0], args.steps):
        for seed in args.seeds:
            key = (label, seed)
            if key in seen:
                continue
            row = evaluate(configuration, radio_configuration, policy, seed, args.steps,
                           args.scenario)
            row["label"] = label
            records.append(row)
            seen.add(key)
            path.write_text(json.dumps(records, indent=1) + "\n")
            print(f"{label:28s} seed {seed} AoI {row['weighted_time_average_aoi_s']:.4f} "
                  f"PDR {row['final_cohort_pdr']:.4f} "
                  f"viol {row['deadline_violation_fraction']:.4f}", flush=True)
    labels = sorted({row["label"] for row in records})
    summary = []
    for label in labels:
        subset = [row for row in records if row["label"] == label]
        summary.append({
            "label": label, "runs": len(subset),
            "aoi_mean": float(np.mean([row["weighted_time_average_aoi_s"] for row in subset])),
            "aoi_sd": float(np.std([row["weighted_time_average_aoi_s"] for row in subset],
                                   ddof=1)) if len(subset) > 1 else 0.,
            "pdr_mean": float(np.mean([row["final_cohort_pdr"] for row in subset])),
            "viol_mean": float(np.mean([row["deadline_violation_fraction"] for row in subset])),
            "p95_mean": float(np.mean([row["aoi_p95_s"] for row in subset])),
            "critical_mean": float(np.nanmean([row["critical_aoi_s"] for row in subset])),
            "net_j_mean": float(np.mean([row["mean_net_battery_j"] for row in subset])),
            "starved_mean": float(np.mean([row["starved_fraction"] for row in subset])),
            "jain_mean": float(np.mean([row["jain_delivery"] for row in subset])),
        })
    (args.output / f"ablation-summary-{args.scenario}.json").write_text(
        json.dumps(summary, indent=1) + "\n")
    for row in sorted(summary, key=lambda item: item["aoi_mean"]):
        print(f"{row['label']:28s} AoI {row['aoi_mean']:.4f} ±{row['aoi_sd']:.4f} "
              f"PDR {row['pdr_mean']:.4f} viol {row['viol_mean']:.4f} "
              f"p95 {row['p95_mean']:.3f} starved {row['starved_mean']:.3f}")


if __name__ == "__main__":
    main()
