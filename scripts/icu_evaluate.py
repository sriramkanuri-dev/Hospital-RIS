#!/usr/bin/env python3
"""Matched 110-bed ICU-aware heuristic/checkpoint evaluation on held-out seeds."""
import argparse
import csv
from dataclasses import replace
import json
from pathlib import Path

import numpy as np

from wardrl.hospital.learning import HierarchicalPolicy, observe
from wardrl.hospital.presets import ADAPTIVE_CLOSED_LOOP
from wardrl.hospital.settings import HospitalSettings


def load_policy(path):
    import torch
    state = torch.load(path, map_location="cpu", weights_only=True)
    model = HierarchicalPolicy(state["config"].get("packet_options", 0),
                               state["config"].get("joint_control", False))
    model.load_state_dict(state["model"])
    model.geometry_prior_enabled = state["config"].get("experiment") in {
        "guided", "freshness", "curriculum"}
    return model.eval(), state["config"]


def evaluate(settings, controller, seed, steps, model=None):
    import torch
    simulation = settings.simulation(seed=seed)
    snapshot = simulation.snapshot()
    weighted, all_patient_ages, intervals = [], [], []
    for _ in range(steps):
        actions = {}
        if model is not None:
            with torch.no_grad():
                actions = model.decision(observe(simulation, snapshot,
                    getattr(model, "geometry_prior_enabled", False)), greedy=True)[0]
        elif controller == "geometry-fair":
            from dataclasses import replace as dc_replace
            from wardrl.hospital.sim import WardAction
            actions = {ward.id: dc_replace(WardAction(), code=simulation.radios[ward.id].coverage_code())
                       for ward in simulation.topology.wards}
        snapshot = simulation.step(policy="fair" if controller in {"fair", "geometry-fair", "learned"}
                                   else controller, actions=actions)
        weighted.append(snapshot["metrics"]["weighted_interval_mean_aoi_s"])
        intervals.append(snapshot)
    patients = snapshot["patients"]
    def by_ward(select):
        rows = [row for row in patients if select(row)]
        offered, delivered = sum(r["offered"] for r in rows), sum(r["received"] for r in rows)
        return {"patients": len(rows),
                "mean_aoi_s": float(np.mean([r["mean_aoi_s"] for r in rows])) if rows else None,
                "worst_patient_mean_aoi_s": float(max((r["mean_aoi_s"] for r in rows), default=0.)),
                "max_peak_aoi_s": float(max((r["peak_aoi_s"] for r in rows), default=0.)),
                "pdr": delivered / max(1, offered),
                "deadline_violation_fraction": sum(r["violations"] for r in rows) /
                    max(1, steps * len(rows)),
                "handovers": sum(r["handovers"] for r in rows),
                "mean_net_battery_j_per_interval": float(np.mean(
                    [r["battery_net_j"] for r in rows])) if rows else None}
    return {"controller": controller, "seed": seed, "steps": steps,
            "weighted_time_average_aoi_s": float(np.mean(weighted)),
            "hospital": by_ward(lambda r: True), "icu": by_ward(lambda r: r["ward"] == 11),
            "general": by_ward(lambda r: r["ward"] != 11),
            "initial_counts": intervals[0]["installed_ap_count"] if intervals else None}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("configs/hospital_v2.json"))
    parser.add_argument("--output", type=Path,
                        default=Path("outputs/final-research/icu-research/evaluation"))
    parser.add_argument("--seeds", type=int, nargs="+", default=(1001, 1002, 1003))
    parser.add_argument("--steps", type=int, default=200)
    parser.add_argument("--checkpoint", type=Path, action="append", default=[])
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    setup = HospitalSettings.load(args.config)
    network = replace(setup.network, **ADAPTIVE_CLOSED_LOOP, reuse_channels=4,
                      min_patient_rate_bps=4200., association_mode="sinr",
                      patient_aoi_target_s=.45, priority_change_probability=0.,
                      initial_battery_j=setup.network.battery_capacity_j)
    settings = HospitalSettings(setup.topology, network, setup.radio, setup.infrastructure_power)
    controllers = [(name, None) for name in ("fair", "edf", "aoi", "geometry-fair")]
    controllers.extend((f"{path.parent.name}-{path.stem}", load_policy(path))
                       for path in args.checkpoint)
    rows = []
    for name, bundle in controllers:
        model = bundle[0] if bundle else None
        label = "learned" if bundle else name
        for seed in args.seeds:
            result = evaluate(settings, label, seed, args.steps, model)
            # Keep each checkpoint's immutable identifier in every row; using
            # the generic inference label here made earlier checkpoint rows
            # indistinguishable in exported summaries.
            result["controller"] = name
            result["checkpoint"] = (str(next(path for path in args.checkpoint
                                              if f"{path.parent.name}-{path.stem}" == name))
                                     if bundle else None)
            rows.append(result)
            target = args.output / "runs" / f"{name}-seed{seed}.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(result, indent=2) + "\n")
            print(f"{name:24s} seed={seed} hospitalAoI={result['weighted_time_average_aoi_s']:.3f}s "
                  f"ICU AoI={result['icu']['mean_aoi_s']:.3f}s ICU PDR={100*result['icu']['pdr']:.3f}% "
                  f"hospital PDR={100*result['hospital']['pdr']:.3f}%", flush=True)
    keys = ("controller", "seed", "weighted_time_average_aoi_s", "hospital_pdr", "icu_aoi_s",
            "icu_pdr", "general_aoi_s", "general_pdr", "hospital_handover_count")
    with (args.output / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows({"controller": row["controller"], "seed": row["seed"],
                          "weighted_time_average_aoi_s": row["weighted_time_average_aoi_s"],
                          "hospital_pdr": row["hospital"]["pdr"],
                          "icu_aoi_s": row["icu"]["mean_aoi_s"], "icu_pdr": row["icu"]["pdr"],
                          "general_aoi_s": row["general"]["mean_aoi_s"],
                          "general_pdr": row["general"]["pdr"],
                          "hospital_handover_count": row["hospital"]["handovers"]} for row in rows)
    (args.output / "summary.json").write_text(json.dumps({"protocol": {
        "config": str(args.config), "seeds": list(args.seeds), "steps": args.steps,
        "adaptive_workload": ADAPTIVE_CLOSED_LOOP, "reuses": 4,
        "battery_capacity_j": network.battery_capacity_j,
        "note": "Same topology, network and seeds for heuristics and learned checkpoint; no hardware evidence."},
        "runs": rows}, indent=2) + "\n")


if __name__ == "__main__":
    main()
