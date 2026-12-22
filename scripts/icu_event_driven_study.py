#!/usr/bin/env python3
"""Matched slot-end versus within-slot packet timing on the 110-bed topology."""
from __future__ import annotations

import argparse
import csv
import json
from dataclasses import replace
from pathlib import Path
import statistics

from wardrl.hospital.presets import ADAPTIVE_CLOSED_LOOP, DEPLOYMENT
from wardrl.hospital.settings import HospitalSettings


POLICIES = ("fair", "edf", "aoi_reliability")
TIMING_MODES = ("slot-end", "event-driven")


def evaluate(settings, policy, event_mode, seed, steps, model=None):
    import torch
    from wardrl.hospital.learning import observe

    simulation = settings.simulation(seed=seed)
    weighted_interval_aoi = []
    interval_violations = []
    snapshot = simulation.snapshot()
    for _ in range(steps):
        actions = {}
        if model is not None:
            with torch.no_grad():
                actions = model.decision(observe(
                    simulation, snapshot,
                    getattr(model, "geometry_prior_enabled", False)), greedy=True)[0]
        snapshot = simulation.step(policy="fair" if model is not None else policy,
                                   actions=actions)
        weighted_interval_aoi.append(snapshot["metrics"]["weighted_interval_mean_aoi_s"])
        interval_violations.append(float(sum(
            p["aoi_s"] > p["deadline_s"] for p in snapshot["patients"]
        )) / max(1, len(snapshot["patients"])))

    patients = snapshot["patients"]

    def cohort(select):
        rows = [p for p in patients if select(p)]
        offered = sum(p["offered"] for p in rows)
        delivered = sum(p["received"] for p in rows)
        return {
            "patients": len(rows),
            "mean_time_average_aoi_s": statistics.mean(p["mean_aoi_s"] for p in rows),
            "worst_patient_mean_aoi_s": max(p["mean_aoi_s"] for p in rows),
            "max_instantaneous_peak_aoi_s": max(p["peak_aoi_s"] for p in rows),
            "p95_patient_peak_aoi_s": sorted(p["peak_aoi_s"] for p in rows)[
                max(0, int(.95 * (len(rows) - 1)))],
            "pdr": delivered / max(1, offered),
            "deadline_violation_fraction": sum(p["violations"] for p in rows) /
                max(1, steps * len(rows)),
            "handovers": sum(p["handovers"] for p in rows),
            "offered": offered,
            "delivered": delivered,
            "attempted": sum(p["attempted"] for p in rows),
            "mean_samples_per_patient_interval": offered / max(1, steps * len(rows)),
        }

    return {
        "policy": policy,
        "timing_mode": event_mode,
        "seed": seed,
        "steps": steps,
        "simulated_duration_s": snapshot["time_s"],
        "hospital_weighted_time_average_aoi_s": statistics.mean(weighted_interval_aoi),
        "hospital": cohort(lambda p: True),
        "icu": cohort(lambda p: p["ward"] == 11),
        "general": cohort(lambda p: p["ward"] != 11),
        "attempt_success_ratio": sum(p["received"] for p in patients) /
            max(1, sum(p["attempted"] for p in patients)),
        "mean_interval_deadline_violation_fraction": statistics.mean(interval_violations),
        "event_driven_packets": simulation.config.event_driven_packets,
        "network": {
            "interval_s": simulation.config.interval_s,
            "sampling_intervals_s": simulation.config.sampling_intervals_s,
            "adaptive_sampling_min_s": simulation.config.adaptive_sampling_min_s,
            "reuse_channels": simulation.config.reuse_channels,
            "ward_rate_bps": simulation.config.ward_rate_bps,
            "ap_rate_bps": simulation.config.ap_rate_bps,
            "min_patient_rate_bps": simulation.config.min_patient_rate_bps,
            "packet_bits": simulation.config.packet_bits,
        },
    }


def summarize(rows):
    result = {}
    for mode in TIMING_MODES:
        for policy in sorted({r["policy"] for r in rows}):
            sample = [r for r in rows if r["timing_mode"] == mode and r["policy"] == policy]
            if not sample:
                continue
            result[f"{mode}/{policy}"] = {
                "n": len(sample),
                "seeds": [r["seed"] for r in sample],
                "hospital_weighted_aoi_mean_s": statistics.mean(
                    r["hospital_weighted_time_average_aoi_s"] for r in sample),
                "hospital_weighted_aoi_sample_sd_s": statistics.stdev(
                    r["hospital_weighted_time_average_aoi_s"] for r in sample) if len(sample) > 1 else 0.,
                "hospital_pdr_mean": statistics.mean(r["hospital"]["pdr"] for r in sample),
                "hospital_worst_patient_mean_aoi_mean_s": statistics.mean(
                    r["hospital"]["worst_patient_mean_aoi_s"] for r in sample),
                "icu_mean_aoi_mean_s": statistics.mean(r["icu"]["mean_time_average_aoi_s"] for r in sample),
                "icu_pdr_mean": statistics.mean(r["icu"]["pdr"] for r in sample),
                "icu_max_peak_mean_s": statistics.mean(r["icu"]["max_instantaneous_peak_aoi_s"] for r in sample),
                "deadline_violation_mean": statistics.mean(
                    r["hospital"]["deadline_violation_fraction"] for r in sample),
                "handovers_mean": statistics.mean(r["hospital"]["handovers"] for r in sample),
                "attempt_success_ratio_mean": statistics.mean(r["attempt_success_ratio"] for r in sample),
            }
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("configs/hospital_v2.json"))
    parser.add_argument("--output", type=Path,
                        default=Path("outputs/final-research/icu-research/event-driven-dev"))
    parser.add_argument("--seeds", type=int, nargs="+", default=(701, 702, 703))
    parser.add_argument("--steps", type=int, default=200)
    parser.add_argument("--policies", nargs="+", choices=POLICIES, default=POLICIES)
    parser.add_argument("--timing-modes", nargs="+", choices=TIMING_MODES, default=TIMING_MODES)
    parser.add_argument("--checkpoint", type=Path, action="append", default=[])
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    base = HospitalSettings.load(args.config)
    network = replace(
        base.network, **{**DEPLOYMENT, **ADAPTIVE_CLOSED_LOOP,
                         "association_mode": "sinr", "patient_aoi_target_s": .45,
                         "initial_battery_j": base.network.battery_capacity_j})
    all_rows = []
    learned = []
    if args.checkpoint:
        import torch
        from wardrl.hospital.learning import HierarchicalPolicy
        for path in args.checkpoint:
            state = torch.load(path, map_location="cpu", weights_only=True)
            model = HierarchicalPolicy(state["config"].get("packet_options", 0),
                                       state["config"].get("joint_control", False))
            model.load_state_dict(state["model"])
            model.geometry_prior_enabled = state["config"].get("experiment") in {
                "guided", "freshness", "curriculum"}
            learned.append((f"{path.parent.name}-{path.stem}", path, model.eval()))
    for timing in args.timing_modes:
        settings = HospitalSettings(
            base.topology,
            replace(network, event_driven_packets=(timing == "event-driven")),
            base.radio,
            base.infrastructure_power,
        )
        for policy in args.policies:
            for seed in args.seeds:
                tag = f"{timing}-{policy}-seed{seed}"
                path = args.output / f"{tag}.json"
                if path.exists():
                    row = json.loads(path.read_text())
                else:
                    row = evaluate(settings, policy, timing, seed, args.steps)
                    path.write_text(json.dumps(row, indent=2) + "\n")
                all_rows.append(row)
                print(f"{tag:42s} weighted={row['hospital_weighted_time_average_aoi_s']:.3f}s "
                      f"ICU={row['icu']['mean_time_average_aoi_s']:.3f}s "
                      f"ICU-PDR={row['icu']['pdr']*100:.4f}% "
                      f"tail={row['hospital']['worst_patient_mean_aoi_s']:.3f}s "
                      f"deadline={row['hospital']['deadline_violation_fraction']*100:.3f}%",
                      flush=True)
        for label, checkpoint, model in learned:
            for seed in args.seeds:
                tag = f"{timing}-{label}-seed{seed}"
                path = args.output / f"{tag}.json"
                if path.exists():
                    row = json.loads(path.read_text())
                else:
                    row = evaluate(settings, label, timing, seed, args.steps, model=model)
                    row["checkpoint"] = str(checkpoint)
                    path.write_text(json.dumps(row, indent=2) + "\n")
                all_rows.append(row)
                print(f"{tag:42s} weighted={row['hospital_weighted_time_average_aoi_s']:.3f}s "
                      f"ICU={row['icu']['mean_time_average_aoi_s']:.3f}s "
                      f"ICU-PDR={row['icu']['pdr']*100:.4f}% "
                      f"tail={row['hospital']['worst_patient_mean_aoi_s']:.3f}s "
                      f"deadline={row['hospital']['deadline_violation_fraction']*100:.3f}%",
                      flush=True)
    payload = {
        "protocol": {
            "topology": "110-bed hospital with immutable Critical ICU patients",
            "workload": ADAPTIVE_CLOSED_LOOP,
            "deployment_overrides": DEPLOYMENT,
            "seeds": list(args.seeds),
            "steps": args.steps,
            "duration_s": args.steps * network.interval_s,
            "policies": list(args.policies),
            "timing_modes": list(args.timing_modes),
            "event_timing_model": "single shared ward service cursor; frame duration is payload bits divided by modeled effective link goodput; no Wi-Fi MAC claim",
            "historical_mode_preserved": "event_driven_packets=False",
            "evidence_class": "Python model; not packet-level or hardware measurement",
        },
        "summary": summarize(all_rows),
        "runs": all_rows,
    }
    (args.output / "summary.json").write_text(json.dumps(payload, indent=2) + "\n")
    if all_rows:
        fields = ["timing_mode", "policy", "seed", "hospital_weighted_time_average_aoi_s",
                  "hospital_pdr", "hospital_worst_patient_mean_aoi_s", "icu_mean_aoi_s",
                  "icu_pdr", "icu_max_peak_aoi_s", "deadline_violation_fraction",
                  "hospital_handovers", "attempt_success_ratio"]
        with (args.output / "summary.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for row in all_rows:
                writer.writerow({
                    "timing_mode": row["timing_mode"], "policy": row["policy"], "seed": row["seed"],
                    "hospital_weighted_time_average_aoi_s": row["hospital_weighted_time_average_aoi_s"],
                    "hospital_pdr": row["hospital"]["pdr"],
                    "hospital_worst_patient_mean_aoi_s": row["hospital"]["worst_patient_mean_aoi_s"],
                    "icu_mean_aoi_s": row["icu"]["mean_time_average_aoi_s"],
                    "icu_pdr": row["icu"]["pdr"],
                    "icu_max_peak_aoi_s": row["icu"]["max_instantaneous_peak_aoi_s"],
                    "deadline_violation_fraction": row["hospital"]["deadline_violation_fraction"],
                    "hospital_handovers": row["hospital"]["handovers"],
                    "attempt_success_ratio": row["attempt_success_ratio"],
                })
    print(f"wrote {args.output / 'summary.json'}", flush=True)


if __name__ == "__main__":
    main()
