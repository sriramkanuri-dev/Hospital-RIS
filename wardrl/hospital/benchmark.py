"""Repeatable held-out comparisons using the same hospital simulator as PPO."""
import argparse
from dataclasses import replace
import json
from pathlib import Path

import numpy as np

from .radio import RadioConfig
from .sim import HospitalSimulation, POLICIES, SimulationConfig, WardAction
from .topology import HospitalConfig, HospitalTopology, Obstacle, WardConfig


def scenario(name):
    config = SimulationConfig()
    radio = RadioConfig()
    obstacle = Obstacle((4., 2., 0.), (9., 3., 2.), 25.)
    cases = {
        "A": (3,), "B": (10,), "C": (10,) * 10,
        "D": (4, 6, 8, 10, 12, 14, 16, 18, 20, 22),
        "E": (30,), "F": (40,), "G": (10, 3), "H": (10, 12),
        "I": (10,), "J": (12,), "light": (10,), "moderate": (10,),
        "heavy": (12,), "blockage": (10,), "same_band": (10,), "time_switching": (10,), "coverage_recovery": (3,),
    }
    if name not in cases:
        raise KeyError(f"Unknown scenario {name}")
    if name in {"H", "J", "heavy"}:
        config = replace(config, ward_rate_bps=26_000., ap_rate_bps=22_000.,
                         sampling_intervals_s=(.75, .5, .25), priority_change_probability=.01)
    if name == "moderate":
        config = replace(config, ward_rate_bps=42_000.)
    if name == "heavy":
        config = replace(config, ward_rate_bps=12_000., ap_rate_bps=10_000., packet_bits=1536)
    if name == "I":
        config = replace(config, initial_battery_j=.011, idle_w=.00065)
    if name in {"same_band", "time_switching"}:
        radio = replace(radio, charging_hz=radio.communication_hz,
                        coexistence="continuous" if name == "same_band" else "time_switching")
    barriers = ((obstacle,) if name in {"H", "blockage"} else
                (Obstacle((6., 0., 0.), (6.25, 12., 2.55), 60.),) if name == "coverage_recovery" else ())
    wards = tuple(WardConfig(beds, obstacles=barriers) for beds in cases[name])
    return HospitalConfig(wards=wards), config, radio


def run(name, policy, seed, steps, model=None, network=None, objective="meanlog",
        radio_overrides=None, mode=None):
    topology, config, radio = scenario(name)
    if network:
        config = replace(config, **network)
    if mode:
        topology = replace(topology, mode=mode)
    if radio_overrides:
        radio = replace(radio, **radio_overrides)
    simulation = HospitalSimulation(HospitalTopology(topology), config, radio, seed)
    initial = simulation.topology.export()["counts"]
    snapshot = simulation.snapshot()
    ages, weighted, interval_weights, deadlines, energies, outage, goodput = [], [], [], [], [], [], []
    decode_outages, recoverable = [], []
    rf_power, dc_power, delays, queues = [], [], [], []
    patient_mean, patient_peak = [], []
    consumption = []
    sampling_scales, sinr_actions, sticky_actions, action_count = [], 0, 0, 0
    cached_codes = {}
    battery_net = []
    for step in range(steps):
        actions = {}
        if name == "G" and step == steps // 3:
            simulation.change_topology("add_ward", config=WardConfig(5))
            simulation.change_topology("add_bed", ward_id=1)
        if name == "G" and step == 2 * steps // 3:
            simulation.change_topology("remove_bed", ward_id=1, bed_id=2)
            simulation.change_topology("remove_ward", ward_id=2)
        if name == "H" and step == steps // 3:
            simulation.failed_aps.add((1, 1))
        if name in {"J", "heavy"} and step == steps // 3:
            for key in sorted(simulation.patients)[:max(1, len(simulation.patients) // 3)]:
                simulation.set_priority(key, "critical", "synthetic_alert_burst")
        if model is not None:
            import torch
            from .learning import observe
            with torch.no_grad():
                actions = model.decision(observe(simulation, simulation.snapshot(), getattr(model, "geometry_prior_enabled", False)), greedy=True)[0]
        if policy in {"geometry", "mahdrl_geometry"}:
            for ward_id, channel in simulation.radios.items():
                if ward_id not in cached_codes or cached_codes[ward_id][0] is not channel:
                    cached_codes[ward_id] = (channel, channel.coverage_code(objective=objective))
                actions[ward_id] = replace(actions.get(ward_id, WardAction()), code=cached_codes[ward_id][1])
        if name == "I":
            actions[1] = WardAction(charging_fraction=(.1, .5, 1.)[min(2, 3 * step // steps)])
        if actions:
            for ward_action in actions.values():
                sampling_scales.append(float(getattr(ward_action, "sampling_scale", 1.)))
                mode = getattr(ward_action, "association_mode", None)
                sinr_actions += int(mode == "sinr")
                sticky_actions += int(mode == "sticky")
                action_count += 1
        else:
            wards = len(simulation.topology.wards)
            sampling_scales.extend([config.sampling_scale] * wards)
            sinr_actions += wards * int(config.association_mode == "sinr")
            sticky_actions += wards * int(config.association_mode == "sticky")
            action_count += wards
        snapshot = simulation.step(policy=policy if policy in POLICIES else "aoi", actions=actions)
        weighted.append(snapshot["metrics"]["weighted_aoi_s"])
        interval_weights.append(snapshot["metrics"]["weighted_interval_mean_aoi_s"])
        for row in snapshot["patients"]:
            ages.append(row["aoi_s"])
            deadlines.append(row["aoi_s"] > row["deadline_s"])
            energies.append(row["stored_j"])
            battery_net.append(row["battery_net_j"])
            outage.append(row["outage"])
            decode_outages.append(row["decode_outage_proxy"])
            recoverable.append(row["code_recovery_proxy"])
            goodput.append(row["goodput_bps"])
            rf_power.append(row.get("rf_w", 0.))
            dc_power.append(row.get("dc_w", 0.))
            queues.append(row.get("queue", 0))
            consumption.append(row.get("consumed_j", 0.))
            if row.get("delay_s") is not None:
                delays.append(row["delay_s"])
    patients = snapshot["patients"]
    patient_mean = [float(row.get("mean_aoi_s", row["aoi_s"])) for row in patients]
    patient_peak = [float(row.get("peak_aoi_s", row["aoi_s"])) for row in patients]
    patient_steady_peak = [float(row.get("steady_peak_aoi_s", row["peak_aoi_s"]))
                           for row in patients]
    offered = sum(row["offered"] for row in patients)
    delivered = sum(row["received"] for row in patients)
    priority = snapshot.get("priority_metrics", {})
    return {"scenario": name, "policy": policy, "seed": seed, "steps": steps,
            "mode": topology.mode,
            "initial_counts": initial, "final_counts": simulation.topology.export()["counts"],
            "reuse_channels": config.reuse_channels,
            "min_patient_rate_bps": config.min_patient_rate_bps,
            "weighted_time_average_aoi_s": float(np.mean(interval_weights)),
            "weighted_sampled_aoi_s": float(np.mean(weighted)), "sampled_mean_aoi_s": float(np.mean(ages)),
            "aoi_p95_s": float(np.percentile(ages, 95)), "aoi_p99_s": float(np.percentile(ages, 99)),
            "aoi_max_s": float(np.max(ages)),
            "deadline_violation_fraction": float(np.mean(deadlines)),
            "outage_fraction": float(np.mean(outage)), "mean_net_battery_j": float(np.mean(battery_net)),
            "decode_outage_proxy_fraction": float(np.mean(decode_outages)),
            "code_recovery_proxy_fraction": float(np.mean(recoverable)), "mean_stored_j": float(np.mean(energies)),
            "mean_per_patient_goodput_bps": float(np.mean(goodput)), "final_cohort_pdr": delivered / max(offered, 1),
            "delivered_final_cohort": delivered, "handovers_final_cohort": sum(row["handovers"] for row in patients),
            "critical_aoi_s": priority.get("critical", {}).get("mean_aoi_s"),
            "moderate_aoi_s": priority.get("moderate", {}).get("mean_aoi_s"),
            "normal_aoi_s": priority.get("normal", {}).get("mean_aoi_s"),
            # Per-patient records let the evaluation compute fairness and detect
            # starvation instead of relying on cohort averages, which can look
            # healthy while a subset of patients never delivers a packet.
            "patient_goodput_bps": [float(row["goodput_bps"]) for row in patients],
            "patient_aoi_s": [float(row["aoi_s"]) for row in patients],
            "patient_received": [int(row["received"]) for row in patients],
            "patient_offered": [int(row["offered"]) for row in patients],
            "starved_fraction": float(np.mean([row["received"] == 0 for row in patients])),
            "worst_patient_aoi_s": float(np.max([row["aoi_s"] for row in patients])) if patients else None,
            # Individual-stream statistics: the cohort average can look healthy
            # while a subset of streams stays old. ``patient_mean_aoi_s`` is the
            # per-patient time average, ``patient_peak_aoi_s`` its worst instant.
            "patient_mean_aoi_s": patient_mean,
            "patient_peak_aoi_s": patient_peak,
            "worst_patient_mean_aoi_s": float(np.max(patient_mean)) if patient_mean else None,
            "p95_patient_mean_aoi_s": float(np.percentile(patient_mean, 95)) if patient_mean else None,
            "worst_patient_peak_aoi_s": float(np.max(patient_peak)) if patient_peak else None,
            # Peak after a 2 s cold-start exclusion; the operational tail.
            "worst_patient_steady_peak_aoi_s": (float(np.max(patient_steady_peak))
                                                if patient_steady_peak else None),
            "fraction_patients_mean_aoi_lt_500ms": (float(np.mean([value < .5 for value in patient_mean]))
                                                    if patient_mean else None),
            # Action telemetry: what a learned or configured policy actually
            # chose, so a joint-control comparison can show it.
            "mean_sampling_scale": float(np.mean(sampling_scales)) if sampling_scales else None,
            "association_sinr_fraction": sinr_actions / action_count if action_count else None,
            "association_sticky_fraction": sticky_actions / action_count if action_count else None,
            # Physical and queueing instrumentation: harvested RF/DC power, the
            # generation-to-delivery delay and queue occupancy separate the
            # sampling floor from the transport delay when diagnosing AoI.
            "mean_rf_w": float(np.mean(rf_power)) if rf_power else 0.,
            "mean_dc_w": float(np.mean(dc_power)) if dc_power else 0.,
            "mean_delivery_delay_s": float(np.mean(delays)) if delays else None,
            "p95_delivery_delay_s": float(np.percentile(delays, 95)) if delays else None,
            "max_delivery_delay_s": float(np.max(delays)) if delays else None,
            "mean_queue_length": float(np.mean(queues)) if queues else 0.,
            "mean_consumed_j": float(np.mean(consumption)) if consumption else 0.,
            "samples_per_patient_interval": offered / max(1, steps * len(patients)),
            "attempts_per_delivery": (sum(row.get("attempted", 0) for row in patients)
                                      / max(1, delivered)),
            "discard_fraction": (sum(row.get("discarded", 0) for row in patients)
                                 / max(1, offered))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios", nargs="+", default=list("ABCDEFGHIJ"))
    parser.add_argument("--policies", nargs="+", choices=(*POLICIES, "geometry", "mahdrl", "mahdrl_geometry"), default=["aoi"])
    parser.add_argument("--seed", type=int, nargs="+", default=[801])
    parser.add_argument("--steps", type=int, default=60)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--reuse-channels", type=int, default=None)
    parser.add_argument("--min-patient-rate", type=float, default=None)
    parser.add_argument("--adaptive-sampling", action="store_true",
                         help="Run a separate deadline-adaptive sampling workload")
    parser.add_argument("--adaptive-trigger", type=float, default=None,
                         help="Age threshold as a fraction of the class deadline")
    parser.add_argument("--adaptive-min", type=float, nargs=3, default=None,
                         help="Minimum seconds between adaptive samples for normal/moderate/critical")
    parser.add_argument("--adaptive-age-target", type=float, nargs=3, default=None,
                         help="Trigger when server AoI exceeds these ages (normal/moderate/critical)")
    parser.add_argument("--stale-replacement", action="store_true",
                         help="Replace queued samples with the newest generation")
    parser.add_argument("--sampling-intervals", type=float, nargs=3, default=None,
                         help="Periodic sampling intervals for normal/moderate/critical")
    parser.add_argument("--code-objective", default="meanlog")
    args = parser.parse_args()
    network = {}
    if args.reuse_channels is not None:
        network["reuse_channels"] = args.reuse_channels
    if args.min_patient_rate is not None:
        network["min_patient_rate_bps"] = args.min_patient_rate
    if args.adaptive_sampling:
        network["adaptive_sampling"] = True
    if args.adaptive_trigger is not None:
        network["adaptive_trigger_fraction"] = args.adaptive_trigger
    if args.adaptive_min is not None:
        network["adaptive_sampling_min_s"] = tuple(args.adaptive_min)
    if args.adaptive_age_target is not None:
        network["adaptive_age_target_s"] = tuple(args.adaptive_age_target)
    if args.stale_replacement:
        network["adaptive_stale_replacement"] = True
    if args.sampling_intervals is not None:
        network["sampling_intervals_s"] = tuple(args.sampling_intervals)
    model = None
    if args.steps < 1:
        parser.error("--steps must be positive")
    if any(policy.startswith("mahdrl") for policy in args.policies):
        if args.checkpoint is None:
            parser.error("--checkpoint required for MAHDRL")
        import torch
        from .learning import HierarchicalPolicy
        torch.set_num_threads(4)
        state = torch.load(args.checkpoint, map_location="cpu", weights_only=True)
        model = HierarchicalPolicy(state["config"].get("packet_options", 0),
                                   state["config"].get("joint_control", False))
        model.load_state_dict(state["model"])
        model.geometry_prior_enabled = state["config"].get("experiment") in {"guided", "freshness", "curriculum"}
        model.compatible_actions = bool(state["config"].get("ns3_compatible_actions", False))
        model.eval()
    results = [run(name, policy, seed, args.steps, model if policy.startswith("mahdrl") else None, network,
                   args.code_objective)
               for seed in args.seed for name in args.scenarios for policy in args.policies]
    report = json.dumps(results, indent=2)
    if args.output:
        args.output.write_text(report + "\n")
    else:
        print(report)


if __name__ == "__main__":
    main()
