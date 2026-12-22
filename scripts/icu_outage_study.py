#!/usr/bin/env python3
"""Full-duration 110-sensor six-hour outage simulation, with honest energy accounting."""
import argparse
from dataclasses import replace
import json
import math
from pathlib import Path
import time

import numpy as np

from wardrl.hospital.presets import ADAPTIVE_CLOSED_LOOP
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import InfrastructurePowerConfig


def atomic_json(path, value):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("configs/hospital_v2.json"))
    parser.add_argument("--output", type=Path,
                        default=Path("outputs/final-research/icu-research/outage-6h"))
    parser.add_argument("--hours", type=float, default=6.)
    parser.add_argument("--capacity-j", type=float, default=16.67)
    parser.add_argument("--seed", type=int, default=701)
    parser.add_argument("--interval-s", type=float, default=.25)
    args = parser.parse_args()
    if args.hours <= 0 or args.capacity_j <= 0 or args.interval_s <= 0:
        parser.error("hours, capacity and interval must be positive")
    args.output.mkdir(parents=True, exist_ok=True)
    settings = HospitalSettings.load(args.config)
    network = replace(settings.network, **ADAPTIVE_CLOSED_LOOP,
                      interval_s=args.interval_s, reuse_channels=4,
                      min_patient_rate_bps=4200., association_mode="sinr",
                      patient_aoi_target_s=.45, duty_cycling=True,
                      tx_power_control=True, battery_capacity_j=args.capacity_j,
                      initial_battery_j=args.capacity_j, priority_change_probability=0.)
    # 500 Wh UPS plus the specified 5 kW, 24-hour generator. These are explicit
    # model assumptions; the scenario is not a real hospital certification.
    infra = InfrastructurePowerConfig()
    simulation = settings.simulation(seed=args.seed)
    simulation.config = network
    for patient in simulation.patients.values():
        patient.battery_j = args.capacity_j
    simulation.infrastructure_power = __import__(
        "wardrl.hospital.sim", fromlist=["create_infrastructure_power_state"]
    ).create_infrastructure_power_state(simulation.topology, infra)
    simulation.set_mains_power(False)
    patients = simulation.patients
    if len(patients) != 110:
        raise RuntimeError(f"Expected 110 sensors, got {len(patients)}")
    dt = args.interval_s
    steps = math.ceil(args.hours * 3600 / dt)
    interval_log = args.output / "minute_metrics.csv"
    interval_log.write_text("sim_time_s,weighted_aoi_s,icu_aoi_s,general_aoi_s,delivered_offered_ratio,attempt_success_ratio,mean_battery_j,min_battery_j,infrastructure_source,infra_load_w\n")
    first_depletion = {key: None for key in patients}
    first_below_operating = {key: None for key in patients}
    outages = 0
    packet_start = {key: 0 for key in patients}
    started = time.monotonic()
    report = None
    for step in range(steps):
        snap = simulation.step(policy="fair")
        for row in snap["patients"]:
            key = row["id"]
            if first_below_operating[key] is None and row["battery_j"] < network.cold_start_j:
                first_below_operating[key] = snap["time_s"]
            if first_depletion[key] is None and row["battery_j"] <= 1e-12:
                first_depletion[key] = snap["time_s"]
            outages += int(row["outage"])
        if step % max(1, round(60 / dt)) == 0 or step == steps - 1:
            rows = snap["patients"]
            icu = [row for row in rows if row["priority"] == "critical" and row["ward"] == 11]
            general = [row for row in rows if row["ward"] != 11]
            received = sum(row["received"] for row in rows)
            attempted = sum(row["attempted"] for row in rows)
            offered = sum(row["offered"] for row in rows)
            delivery_ratio = received / offered if offered else 0.
            attempt_success_ratio = received / attempted if attempted else 0.
            power = snap["infrastructure_power"]
            with interval_log.open("a") as stream:
                stream.write(f"{snap['time_s']},{snap['metrics']['weighted_interval_mean_aoi_s']},"
                             f"{np.mean([r['aoi_s'] for r in icu])},"
                             f"{np.mean([r['aoi_s'] for r in general])},{delivery_ratio},"
                             f"{attempt_success_ratio},"
                             f"{np.mean([r['battery_j'] for r in rows])},"
                             f"{min(r['battery_j'] for r in rows)},{power['source']},{power['load_w']}\n")
            report = {
                "protocol": {"duration_target_s": args.hours * 3600,
                             "step_s": dt, "steps_target": steps, "seed": args.seed,
                             "hospital_config": str(args.config), "controller": "fair heuristic",
                             "workload": ADAPTIVE_CLOSED_LOOP,
                             "battery_capacity_j": args.capacity_j,
                             "duty_cycling": True, "tx_power_control": True,
                             "mains_cut_at_start": True,
                             "infrastructure_config": {k: v for k, v in vars(infra).items()},
                             "hardware_measurement": False},
                "progress": {"steps_completed": step + 1, "simulated_time_s": snap["time_s"],
                             "elapsed_wall_s": time.monotonic() - started,
                             "metrics": snap["metrics"], "infrastructure": power,
                             "depleted_patients": sum(t is not None for t in first_depletion.values()),
                             "below_operating_threshold_patients": sum(
                                 t is not None for t in first_below_operating.values()),
                             "outage_flags_observed": outages,
                             "cumulative_offered": offered, "cumulative_delivered": received,
                             "cumulative_attempted": attempted},
                "per_patient_first_below_cold_start_s": first_depletion,
                "per_patient_first_below_operating_threshold_s": first_below_operating,
            }
            atomic_json(args.output / "progress.json", report)
            if step % max(1, round(600 / dt)) == 0 or step == steps - 1:
                print(f"progress {snap['time_s']:.0f}/{args.hours*3600:.0f}s "
                      f"depleted={report['progress']['depleted_patients']}/110 "
                      f"AoI={snap['metrics']['weighted_aoi_s']:.3f}s "
                      f"delivery/offered={delivery_ratio:.5f} "
                      f"attempt-success={attempt_success_ratio:.5f} "
                      f"infra={power['source']} load={power['load_w']:.0f}W",
                      flush=True)
    assert report is not None
    final_rows = simulation.snapshot()["patients"]
    final_battery = np.asarray([row["battery_j"] for row in final_rows])
    durations = np.asarray([v if v is not None else args.hours * 3600
                            for v in first_depletion.values()])
    by_class = {}
    for name, select in (("icu", lambda r: r["ward"] == 11),
                         ("general", lambda r: r["ward"] != 11)):
        subset = [row for row in final_rows if select(row)]
        times = np.asarray([first_depletion[row["id"]] or args.hours * 3600 for row in subset])
        operating = np.asarray([first_below_operating[row["id"]] or args.hours * 3600
                                for row in subset])
        by_class[name] = {"patients": len(subset), "mean_final_battery_j": float(np.mean([r["battery_j"] for r in subset])),
                          "minimum_final_battery_j": float(np.min([r["battery_j"] for r in subset])),
                          "mean_backup_s": float(times.mean()), "minimum_backup_s": float(times.min()),
                          "maximum_backup_s": float(times.max()),
                          "mean_below_operating_threshold_s": float(operating.mean()),
                          "minimum_below_operating_threshold_s": float(operating.min()),
                          "survived_full_duration": int(sum(t is None for t in (first_depletion[r["id"]] for r in subset)))}
    total_offered = sum(row["offered"] for row in final_rows)
    total_delivered = sum(row["received"] for row in final_rows)
    total_attempted = sum(row["attempted"] for row in final_rows)
    report["final"] = {"simulated_duration_s": simulation.time_s,
                       "all_110_survived": bool(np.all(final_battery > 0)),
                       "survivors_at_cold_start": int(np.sum(final_battery >= network.cold_start_j)),
                       "battery_capacity_j": args.capacity_j,
                       "battery_remaining_j_mean": float(final_battery.mean()),
                       "battery_remaining_j_min": float(final_battery.min()),
                       "backup_duration_s_min": float(durations.min()),
                       "backup_duration_s_mean": float(durations.mean()),
                       "backup_duration_s_max": float(durations.max()),
                       "classes": by_class,
                       "weighted_aoi_s": report["progress"]["metrics"]["weighted_aoi_s"],
                       "hospital_pdr": total_delivered / max(1, total_offered),
                       "packet_attempt_success_ratio": total_delivered / max(1, total_attempted),
                       "net_battery_j": float(sum(r["battery_j"] - args.capacity_j for r in final_rows)),
                       "net_energy_neutral": bool(sum(r["battery_j"] - args.capacity_j for r in final_rows) >= 0),
                       "outage_flags_observed": outages,
                       "infrastructure": simulation.infrastructure_power.telemetry(),
                       "wall_time_s": time.monotonic() - started}
    atomic_json(args.output / "six-hour-outage.json", report)
    print(json.dumps(report["final"], indent=2), flush=True)


if __name__ == "__main__":
    main()
