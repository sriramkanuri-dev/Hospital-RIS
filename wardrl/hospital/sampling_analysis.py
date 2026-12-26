"""Sampling-policy study: periodic timers versus closed-loop, queue-aware sampling.

The original simulator sampled every patient on a fixed class timer. An earlier
"adaptive" variant shortened that timer as a function of server-side AoI, but it
was inert: because the timer only expires once per interval, shortening the
*next* interval never changed the number of samples actually generated. This
module measures the corrected mechanism and, importantly, its cost.

Three questions are answered with the shared simulator, on development seeds
that are never used for the headline evaluation:

1. Does the age-triggered sample add anything on top of a faster fixed timer?
2. Does queue backpressure (do not generate a sample while one is still
   waiting for transmission) change the AoI/PDR trade-off?
3. What does the extra freshness cost in samples, airtime and harvested energy?

The output is a machine-readable matrix plus a compact CSV, so the report can be
regenerated without re-running the simulator.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
import math
from pathlib import Path

import numpy as np

from .benchmark import run


BASE = {"reuse_channels": 3, "min_patient_rate_bps": 4200.}

# Each case is a workload definition, not a controller. The controller list is
# applied to every case so the interaction between sampling and scheduling is
# visible instead of being averaged away.
CASES = {
    # reference workload used by the historical and final evaluations
    "periodic-baseline": {},
    # faster periodic timers, spacing preserved between classes
    "periodic-2x": {"sampling_intervals_s": (.75, .50, .20)},
    "periodic-4x": {"sampling_intervals_s": (.50, .35, .20)},
    "periodic-max": {"sampling_intervals_s": (.25, .25, .25)},
    # queue-aware sampling without the age trigger: isolates backpressure
    "backpressure-only": {"adaptive_backpressure": True},
    # trigger armed but unreachable, backpressure off: isolates the trigger
    "adaptive-timer-only": {"adaptive_sampling": True,
                            "adaptive_age_target_s": (4., 4., 4.),
                            "sampling_intervals_s": (.50, .35, .20),
                            "adaptive_backpressure": False},
    # trigger active, queue still allowed to accumulate
    "adaptive-open-loop": {"adaptive_sampling": True,
                           "sampling_intervals_s": (.50, .35, .20),
                           "adaptive_age_target_s": (.25, .22, .18),
                           "adaptive_sampling_min_s": (.20, .15, .10),
                           "adaptive_backpressure": False},
    # trigger active, at most one undelivered sample per patient
    "adaptive-closed-loop": {"adaptive_sampling": True,
                             "sampling_intervals_s": (.50, .35, .20),
                             "adaptive_age_target_s": (.25, .22, .18),
                             "adaptive_sampling_min_s": (.20, .15, .10),
                             "adaptive_backpressure": True},
    # closed loop plus replacement of a stale queued sample by the newest one
    "adaptive-stale-replace": {"adaptive_sampling": True,
                               "sampling_intervals_s": (.50, .35, .20),
                               "adaptive_age_target_s": (.25, .22, .18),
                               "adaptive_sampling_min_s": (.20, .15, .10),
                               "adaptive_backpressure": True,
                               "adaptive_stale_replacement": True},
    # looser and tighter age targets
    "adaptive-target-040": {"adaptive_sampling": True,
                            "sampling_intervals_s": (.50, .35, .20),
                            "adaptive_age_target_s": (.40, .35, .30),
                            "adaptive_sampling_min_s": (.30, .20, .15),
                            "adaptive_backpressure": True},
    "adaptive-target-030": {"adaptive_sampling": True,
                            "sampling_intervals_s": (.50, .35, .20),
                            "adaptive_age_target_s": (.30, .25, .20),
                            "adaptive_sampling_min_s": (.20, .15, .10),
                            "adaptive_backpressure": True},
}
POLICIES = ("equal", "aoi", "aoi_sparse")
SCENARIO = "C"
STEPS = 200
DEV_SEEDS = (701, 702, 703, 704, 705, 706)
HELDOUT_SEEDS = (801, 802, 803)


def _summary(records):
    """Aggregate one case/policy over seeds, keeping the spread visible."""
    def column(key):
        values = [record[key] for record in records
                  if record.get(key) is not None and math.isfinite(record[key])]
        return float(np.mean(values)) if values else None

    def spread(key):
        values = [record[key] for record in records
                  if record.get(key) is not None and math.isfinite(record[key])]
        return float(np.std(values, ddof=1)) if len(values) > 1 else 0.

    net = column("mean_net_battery_j")
    interval = 0.25
    consumed_j = column("mean_consumed_j")
    battery = 5.
    lifetime = (battery / (-net / interval) / 3600.) if net is not None and net < 0 else None
    delivered = column("delivered_final_cohort")
    steps = column("steps") or 1.
    # Energy actually spent per delivered packet, per patient and interval basis.
    per_packet = ((consumed_j * 100.) / max(1e-9, delivered / steps)
                  if consumed_j is not None and delivered else None)
    return {
        "runs": len(records),
        "aoi_s": column("weighted_time_average_aoi_s"),
        "aoi_sd": spread("weighted_time_average_aoi_s"),
        "pdr": column("final_cohort_pdr"),
        "pdr_sd": spread("final_cohort_pdr"),
        "violation_fraction": column("deadline_violation_fraction"),
        "critical_aoi_s": column("critical_aoi_s"),
        "moderate_aoi_s": column("moderate_aoi_s"),
        "normal_aoi_s": column("normal_aoi_s"),
        "aoi_p95_s": column("aoi_p95_s"),
        "worst_patient_aoi_s": column("worst_patient_aoi_s"),
        "samples_per_patient_interval": column("samples_per_patient_interval"),
        "mean_delivery_delay_s": column("mean_delivery_delay_s"),
        "mean_queue_length": column("mean_queue_length"),
        "discard_fraction": column("discard_fraction"),
        "attempts_per_delivery": column("attempts_per_delivery"),
        "mean_net_battery_j": net,
        "mean_stored_j": column("mean_stored_j"),
        "mean_rf_w": column("mean_rf_w"),
        "mean_dc_w": column("mean_dc_w"),
        "mean_consumed_j": consumed_j,
        "battery_lifetime_h": lifetime,
        "energy_per_delivered_packet_j": per_packet,
        "delivered_final_cohort": delivered,
        "jain_delivery": _jain(records),
    }


def _jain(records):
    indices = []
    for record in records:
        received = record.get("patient_received") or []
        offered = record.get("patient_offered") or []
        ratios = [r / o for r, o in zip(received, offered) if o]
        if ratios:
            total = sum(ratios)
            indices.append(total ** 2 / (len(ratios) * sum(value ** 2 for value in ratios)))
    return float(np.mean(indices)) if indices else None


def sweep(seeds, steps=STEPS, scenario=SCENARIO, cases=None, policies=POLICIES, root=None):
    """Run every case/policy/seed and return the raw records."""
    cases = cases or CASES
    records = []
    for case, overrides in cases.items():
        network = {**BASE, **overrides}
        for policy in policies:
            for seed in seeds:
                path = (root / "runs" / f"{scenario}-{case}-{policy}-{seed}.json") if root else None
                if path is not None and path.is_file():
                    record = json.loads(path.read_text())
                else:
                    record = run(scenario, policy, seed, steps, network=network)
                    record["case"] = case
                    record["network"] = network
                    if path is not None:
                        path.parent.mkdir(parents=True, exist_ok=True)
                        path.write_text(json.dumps(record, indent=1) + "\n")
                record["case"] = case
                record["network"] = network
                records.append(record)
            subset = [record for record in records
                      if record["case"] == case and record["policy"] == policy]
            print(f"{case:24s} {policy:11s} AoI {np.mean([r['weighted_time_average_aoi_s'] for r in subset]):.4f} "
                  f"PDR {100 * np.mean([r['final_cohort_pdr'] for r in subset]):.2f}% "
                  f"samples {(np.mean([r['samples_per_patient_interval'] for r in subset])):.3f}",
                  flush=True)
    return records


def summarise(records):
    rows = []
    for case in dict.fromkeys(record["case"] for record in records):
        for policy in dict.fromkeys(record["policy"] for record in records
                                    if record["case"] == case):
            subset = [record for record in records
                      if record["case"] == case and record["policy"] == policy]
            rows.append({"case": case, "policy": policy, **_summary(subset)})
    return rows


def csv_rows(rows):
    columns = ["case", "policy", "runs", "aoi_s", "aoi_sd", "pdr", "violation_fraction",
               "critical_aoi_s", "moderate_aoi_s", "normal_aoi_s", "aoi_p95_s",
               "worst_patient_aoi_s", "samples_per_patient_interval", "mean_delivery_delay_s",
               "mean_queue_length", "discard_fraction", "attempts_per_delivery",
               "mean_net_battery_j", "mean_consumed_j", "energy_per_delivered_packet_j",
               "battery_lifetime_h", "jain_delivery"]
    lines = [",".join(columns)]
    for row in rows:
        lines.append(",".join("" if row.get(column) is None else
                              (f"{row[column]:.6g}" if isinstance(row[column], float)
                               else str(row[column])) for column in columns))
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("outputs/final-research/sampling"))
    parser.add_argument("--steps", type=int, default=STEPS)
    parser.add_argument("--dev-seeds", type=int, nargs="+", default=list(DEV_SEEDS))
    parser.add_argument("--heldout-seeds", type=int, nargs="+", default=list(HELDOUT_SEEDS))
    parser.add_argument("--cases", nargs="+", default=None)
    parser.add_argument("--policies", nargs="+", default=list(POLICIES))
    args = parser.parse_args()
    cases = {name: value for name, value in CASES.items()
             if args.cases is None or name in args.cases}
    root = args.output
    (root / "runs").mkdir(parents=True, exist_ok=True)

    dev = sweep(args.dev_seeds, args.steps, cases=cases, policies=args.policies, root=root)
    heldout = sweep(args.heldout_seeds, args.steps, cases=cases, policies=args.policies, root=root)
    payload = {
        "protocol": {
            "scenario": SCENARIO, "steps": args.steps,
            "dev_seeds": args.dev_seeds, "heldout_seeds": args.heldout_seeds,
            "base_network": BASE, "policies": args.policies, "cases": list(cases),
            "evidence": {"propagation": "model", "rectenna": "ngspice lookup table",
                         "hardware_measurement": "none"},
            "note": ("Development seeds select the workload; held-out seeds confirm it. "
                     "No controller was tuned on the held-out seeds."),
        },
        "dev": {"rows": summarise(dev)},
        "heldout": {"rows": summarise(heldout)},
    }
    (root / "sampling-matrix.json").write_text(json.dumps(payload, indent=1) + "\n")
    (root / "sampling-matrix.csv").write_text(csv_rows(payload["dev"]["rows"]))
    (root / "sampling-matrix-heldout.csv").write_text(csv_rows(payload["heldout"]["rows"]))
    print(f"wrote {root / 'sampling-matrix.json'}")


if __name__ == "__main__":
    main()
