"""Matched, held-out evaluation of every controller, with traces and statistics.

Design rules
  * one simulation shared with training, evaluation and the web services
  * identical traffic, energy model, geometry and seeds for every controller
  * held-out evaluation seeds, never used for hyper-parameter selection
  * raw per-run JSON is preserved; statistics are recomputed from it
  * a controller that needs the passive RIS code gets the same geometry rule
    as the other controllers, so only the learned decision differs

Two channel regimes are reported because they answer different questions:
  * ``reuse-1`` reproduces the historical single co-channel deployment, which
    is directly comparable with the preserved 500-update checkpoints;
  * ``reuse-3`` is the proposed per-ward channel reuse deployment.
Neither is used to tune a controller; both use the same held-out seeds.
"""
from __future__ import annotations

import argparse
from dataclasses import replace as dataclass_replace
import json
import math
from pathlib import Path

import numpy as np

from .benchmark import run, scenario
from .notify import enqueue, flush
from .sim import POLICIES
from .topology import HospitalTopology


LEGACY = {
    "previous_curriculum": "outputs/guided-experiments-500/curriculum/best.pt",
    "previous_guided": "outputs/guided-experiments-500/guided/best.pt",
    "previous_control": "outputs/guided-experiments-500/control/best.pt",
    "previous_balanced_hybrid": "outputs/final-research/historical/hospital-balanced-100/best.pt",
}
BASELINES = ["random", "round_robin", "equal", "static_priority", "edf", "aoi", "aoi_sparse",
             "geometry"]
TRAINED = ["control-s323", "guided-s321", "guided-s322"]
METRICS = ("weighted_time_average_aoi_s", "final_cohort_pdr", "deadline_violation_fraction",
           "critical_aoi_s", "moderate_aoi_s", "normal_aoi_s", "aoi_p95_s", "aoi_p99_s",
           "mean_per_patient_goodput_bps", "outage_fraction", "starved_fraction",
           "worst_patient_aoi_s", "mean_net_battery_j", "mean_stored_j",
           "handovers_final_cohort")


def load_model(path):
    from .learning import HierarchicalPolicy
    from .train import load_local_checkpoint

    # PyTorch >= 2.6 defaults to weights_only=True, which rejects the NumPy scalar
    # metadata stored by train.py. Keep the restricted loader and allow only those
    # NumPy types (same allowlist as train/api); the file is never rewritten.
    state = load_local_checkpoint(path)
    model = HierarchicalPolicy(state["config"].get("packet_options", 0),
                               state["config"].get("joint_control", False))
    model.load_state_dict(state["model"])
    model.eval()
    model.geometry_prior_enabled = state["config"].get("experiment") in {"guided", "freshness",
                                                                        "curriculum"}
    model.compatible_actions = bool(state["config"].get("ns3_compatible_actions", False))
    return model


def bootstrap_ci(values, resamples=10000, confidence=.95, seed=12345):
    values = np.asarray([value for value in values
                         if value is not None and math.isfinite(value)], dtype=float)
    if not len(values):
        return None
    if len(values) == 1:
        return {"mean": float(values[0]), "ci_low": float(values[0]), "ci_high": float(values[0]),
                "sd": 0.0, "n": 1}
    rng = np.random.default_rng(seed)
    draws = rng.choice(values, size=(resamples, len(values)), replace=True).mean(axis=1)
    alpha = (1 - confidence) / 2
    return {"mean": float(values.mean()), "ci_low": float(np.quantile(draws, alpha)),
            "ci_high": float(np.quantile(draws, 1 - alpha)), "sd": float(values.std(ddof=1)),
            "n": int(len(values))}


def paired_difference(baseline, candidate, resamples=10000, seed=7):
    """Paired bootstrap over matched seeds: candidate minus baseline."""
    pairs = [(a, b) for a, b in zip(baseline, candidate)
             if a is not None and b is not None and math.isfinite(a) and math.isfinite(b)]
    if len(pairs) < 2:
        return None
    differences = np.asarray([b - a for a, b in pairs], dtype=float)
    rng = np.random.default_rng(seed)
    draws = rng.choice(differences, size=(resamples, len(differences)), replace=True).mean(axis=1)
    return {"mean_difference": float(differences.mean()),
            "ci_low": float(np.quantile(draws, .025)), "ci_high": float(np.quantile(draws, .975)),
            "paired_seeds": len(differences),
            "candidate_better": bool(np.quantile(draws, .975) < 0)}


def jain_index(values):
    values = np.asarray([v for v in values if v is not None], dtype=float)
    if not len(values) or values.sum() <= 0:
        return 0.
    return float(values.sum() ** 2 / (len(values) * (values ** 2).sum()))


def targets_reached(rows):
    """Count runs that meet each research target, from the raw rows."""
    aoi = [row["weighted_time_average_aoi_s"] for row in rows]
    pdr = [row["final_cohort_pdr"] for row in rows]
    violations = [row["deadline_violation_fraction"] for row in rows]
    return {
        "pdr_gt_95": float(np.mean([value > .95 for value in pdr])),
        "pdr_gt_99": float(np.mean([value > .99 for value in pdr])),
        "aoi_lt_500ms": float(np.mean([value < .5 for value in aoi])),
        "aoi_lt_400ms": float(np.mean([value < .4 for value in aoi])),
        "violations_lt_1pct": float(np.mean([value < .01 for value in violations])),
        "all_three": float(np.mean([(a > .95) and (v < .5) and (d < .01)
                                    for a, v, d in zip(pdr, aoi, violations)])),
    }


def summarize(records):
    controllers = sorted({record["controller"] for record in records})
    rows = []
    for name in controllers:
        subset = [record for record in records if record["controller"] == name]
        row = {"controller": name, "family": subset[0]["family"], "runs": len(subset)}
        for metric in METRICS:
            row[metric] = bootstrap_ci([record.get(metric) for record in subset])
        per_seed_jain = []
        for record in subset:
            goodput = record.get("patient_goodput_bps")
            if goodput:
                per_seed_jain.append(jain_index(goodput))
        row["jain_goodput"] = bootstrap_ci(per_seed_jain)
        pooled = [value for record in subset for value in record.get("patient_goodput_bps", [])]
        row["jain_goodput_pooled"] = jain_index(pooled)
        per_seed_delivery = []
        for record in subset:
            received = record.get("patient_received")
            offered = record.get("patient_offered")
            if received and offered:
                per_seed_delivery.append(jain_index(
                    [r / max(1, o) for r, o in zip(received, offered)]))
        row["jain_delivery"] = bootstrap_ci(per_seed_delivery)
        row["targets"] = targets_reached(subset)
        rows.append(row)
    reference = next((row for row in rows if row["controller"] == "geometry"), None)
    if reference is not None:
        base = [record["weighted_time_average_aoi_s"] for record in records
                if record["controller"] == "geometry"]
        for row in rows:
            candidate = [record["weighted_time_average_aoi_s"] for record in records
                         if record["controller"] == row["controller"]]
            row["paired_vs_geometry"] = paired_difference(base, candidate)
    return rows


def evaluate(controllers, scenario_name, seeds, steps, network, root, prefix=""):
    records = []
    for name, (policy, model) in controllers.items():
        for seed in seeds:
            path = root / "runs" / f"{prefix}{scenario_name}-{name}-{seed}.json"
            if path.is_file():
                record = json.loads(path.read_text())
                if record.get("reuse_channels") == network.get("reuse_channels"):
                    records.append(record)
                    continue
            result = run(scenario_name, policy, seed, steps,
                         model if policy.startswith("mahdrl") else None, network)
            result["controller"] = name
            result["family"] = "learned" if policy.startswith("mahdrl") else "heuristic"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(result, indent=1) + "\n")
            records.append(result)
            print(f"{prefix}{scenario_name} {name} seed {seed}: "
                  f"AoI {result['weighted_time_average_aoi_s']:.4f} "
                  f"PDR {result['final_cohort_pdr']:.4f} "
                  f"viol {result['deadline_violation_fraction']:.4f}", flush=True)
    return records


def trace_run(name, policy, seed, steps, network, model, trace_path, stride=2, label=None):
    """Run one episode and record per-interval telemetry for the figures."""
    import torch

    from .learning import observe
    from .sim import HospitalSimulation, WardAction

    topology, config, radio = scenario(name)
    if network:
        config = dataclass_replace(config, **network)
    simulation = HospitalSimulation(HospitalTopology(topology), config, radio, seed)
    snapshot = simulation.snapshot()
    codes = {}
    frames = []
    for step in range(steps):
        actions = {}
        if model is not None:
            with torch.no_grad():
                actions = model.decision(observe(simulation, snapshot,
                                                 getattr(model, "geometry_prior_enabled", False)),
                                         greedy=True)[0]
        if policy in {"geometry", "mahdrl_geometry"}:
            for ward_id, channel in simulation.radios.items():
                if ward_id not in codes or codes[ward_id][0] is not channel:
                    codes[ward_id] = (channel, channel.coverage_code())
                actions[ward_id] = dataclass_replace(actions.get(ward_id, WardAction()),
                                                    code=int(codes[ward_id][1]))
        snapshot = simulation.step(policy=policy if policy in POLICIES else "aoi", actions=actions)
        if step % stride == 0:
            frames.append({
                "time_s": snapshot["time_s"],
                "weighted_aoi_s": snapshot["metrics"]["weighted_interval_mean_aoi_s"],
                "pdr": (sum(row["received"] for row in snapshot["patients"])
                        / max(1, sum(row["offered"] for row in snapshot["patients"]))),
                "deadline_violations": float(np.mean([row["aoi_s"] > row["deadline_s"]
                                                      for row in snapshot["patients"]])),
                "priorities": {key: value.get("mean_aoi_s")
                               for key, value in snapshot["priority_metrics"].items()},
                "patients": [{"id": row["id"], "priority": row["priority"],
                              "aoi_s": round(row["aoi_s"], 4),
                              "allocated_bps": round(row.get("allocated_bps", 0.), 1),
                              "goodput_bps": round(row.get("goodput_bps", 0.), 1),
                              "battery_fraction": round(row["battery_fraction"], 5),
                              "sinr_db": round(10 * math.log10(max(row.get("sinr", 1e-12), 1e-12)), 2),
                              "rf_w": row.get("rf_w", 0.), "dc_w": row.get("dc_w", 0.),
                              "stored_j": row.get("stored_j", 0.),
                              "consumed_j": row.get("consumed_j", 0.),
                              "received": row["received"], "offered": row["offered"],
                              "handovers": row["handovers"]}
                             for row in snapshot["patients"]]})
    trace_path.parent.mkdir(parents=True, exist_ok=True)
    trace_path.write_text(json.dumps({"scenario": name, "policy": policy, "controller": label,
                                      "seed": seed, "network": network, "frames": frames}) + "\n")
    return frames


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("outputs/final-research/evaluation"))
    parser.add_argument("--training", type=Path, default=Path("outputs/final-research/training"))
    parser.add_argument("--seeds", type=int, nargs="+", default=[801, 802, 803])
    parser.add_argument("--steps", type=int, default=400)
    parser.add_argument("--scenario-seeds", type=int, nargs="+", default=[801, 802, 803])
    parser.add_argument("--scenario-steps", type=int, default=200)
    parser.add_argument("--min-rate", type=float, default=4200.)
    parser.add_argument("--reuse", type=int, nargs="+", default=[1, 3],
                        help="Reuse factors to evaluate; the first is the primary report")
    parser.add_argument("--trace-steps", type=int, default=300)
    parser.add_argument("--controllers", nargs="+", default=None,
                        help="Restrict to these controller names (staged, resumable runs)")
    parser.add_argument("--skip-scenarios", action="store_true")
    parser.add_argument("--scenarios-only", action="store_true")
    args = parser.parse_args()
    root = args.output
    (root / "runs").mkdir(parents=True, exist_ok=True)

    controllers = {policy: (policy, None) for policy in BASELINES}
    for name in list(LEGACY) + TRAINED:
        path = Path(LEGACY[name]) if name in LEGACY else args.training / name / "best.pt"
        if not path.is_file():
            print(f"skip {name}: no checkpoint at {path}")
            continue
        model = load_model(path)
        controllers[name] = ("mahdrl", model)
        controllers[name + "_geometry"] = ("mahdrl_geometry", model)
    if args.controllers:
        wanted = set(args.controllers)
        controllers = {key: value for key, value in controllers.items()
                       if key in wanted or key.removesuffix("_geometry") in wanted}
    if not controllers:
        raise SystemExit("no controller matched --controllers")
    enqueue("final-eval:start", f"Final evaluation started over {len(controllers)} controllers.")
    flush()

    summaries = {}
    staged = bool(args.controllers)
    for factor in ([] if args.scenarios_only else args.reuse):
        network = {"reuse_channels": factor, "min_patient_rate_bps": args.min_rate}
        tag = f"reuse{factor}"
        records = evaluate(controllers, "C", args.seeds, args.steps, network, root,
                           prefix=f"{tag}-")
        rows = summarize(records)
        archive = root / f"primary-C-{tag}{'-partial' if staged else ''}.json"
        archive.write_text(json.dumps(records, indent=1) + "\n")
        summaries[tag] = {"protocol": {"seeds": args.seeds, "steps": args.steps, "scenario": "C",
                                       "network": network, "controllers": list(controllers),
                                       "primary_metric": "weighted_time_average_aoi_s"},
                          "rows": rows}
        name = f"summary-{tag}{'-partial' if staged else ''}.json"
        (root / name).write_text(json.dumps(summaries[tag], indent=1) + "\n")
        print(f"[{tag}] summarised {len(rows)} controllers -> {name}", flush=True) 

    if args.skip_scenarios:
        print("scenario suite skipped")
        return

    # Scenario suite under the proposed deployment reuse, all policies that can
    # run there; dynamic-topology, blockage, burst-priority and scaled hospitals.
    network = {"reuse_channels": args.reuse[-1], "min_patient_rate_bps": args.min_rate}
    scenario_controllers = {key: value for key, value in controllers.items()
                            if key in {"geometry", "aoi_sparse", "previous_curriculum",
                                       "previous_curriculum_geometry",
                                       "guided-s321", "guided-s321_geometry",
                                       "control-s323", "control-s323_geometry"}}
    scenarios = {}
    for name, steps in (("D", args.scenario_steps), ("E", args.scenario_steps),
                        ("F", args.scenario_steps), ("H", args.scenario_steps),
                        ("J", args.scenario_steps), ("heavy", args.scenario_steps),
                        ("G", args.scenario_steps)):
        scenarios[name] = evaluate(scenario_controllers, name, args.scenario_seeds, steps,
                                   network, root)
        print(f"scenario {name}: {len(scenarios[name])} runs", flush=True)
    (root / "scenarios.json").write_text(json.dumps(scenarios, indent=1) + "\n")
    scenario_summary = {}
    for name, records in scenarios.items():
        scenario_summary[name] = summarize(records)
    (root / "scenario-summary.json").write_text(json.dumps(scenario_summary, indent=1) + "\n")

    # Traces for the figures: the reference heuristic, the strongest previously
    # trained controller, and each new controller.
    trace_dir = root / "traces"
    wanted = ["geometry", "aoi_sparse", "previous_curriculum"]
    wanted += [name for name in TRAINED if name in controllers]
    trace_network = {"reuse_channels": args.reuse[0], "min_patient_rate_bps": args.min_rate}
    for name in wanted:
        if name not in controllers:
            continue
        policy, model = controllers[name]
        path = trace_dir / f"C-{name}-reuse{args.reuse[0]}-801.json"
        if path.is_file():
            continue
        trace_run("C", policy, 801, args.trace_steps, trace_network, model, path, label=name)
        print(f"trace {name} written", flush=True)

    enqueue("final-eval:done", f"Final evaluation finished: {len(controllers)} controllers, "
                               f"reuse {args.reuse}.")
    flush()
    print(json.dumps({"primary": str(root / 'summary-reuse1.json'),
                      "controllers": len(controllers)}, indent=1))


if __name__ == "__main__":
    main()
