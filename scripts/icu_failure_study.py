#!/usr/bin/env python3
"""Controlled ICU AP, server, charger, RIS and mains fault simulations."""
import argparse
import csv
import json
from dataclasses import replace
from pathlib import Path

import numpy as np

from wardrl.hospital.presets import ADAPTIVE_CLOSED_LOOP
from wardrl.hospital.settings import HospitalSettings


SCENARIOS = {
    "single-active-ap": [(20, "ap", 1, True), (80, "ap", 1, False)],
    "both-active-aps": [(20, "ap", 1, True), (40, "ap", 2, True),
                        (80, "ap", 1, False), (80, "ap", 2, False)],
    "charger-failure": [(20, "rf_charger", None, True), (80, "rf_charger", None, False)],
    "ris-panel-failure": [(20, "ris", None, True), (80, "ris", None, False)],
    "server-failure": [(20, "server", None, True), (80, "server", None, False)],
    "mains-outage-generator": [(20, "mains", None, False), (80, "mains", None, True)],
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("configs/hospital_v2.json"))
    parser.add_argument("--output", type=Path,
                        default=Path("outputs/final-research/icu-research/failure-study"))
    parser.add_argument("--seed", type=int, default=1201)
    parser.add_argument("--steps", type=int, default=200)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    setup = HospitalSettings.load(args.config)
    network = replace(setup.network, **ADAPTIVE_CLOSED_LOOP, reuse_channels=4,
                      min_patient_rate_bps=4200., association_mode="sinr",
                      patient_aoi_target_s=.45, priority_change_probability=0.)
    settings = HospitalSettings(setup.topology, network, setup.radio,
                                setup.infrastructure_power)
    rows, traces = [], {}
    for scenario, faults in SCENARIOS.items():
        simulation = settings.simulation(args.seed)
        trace = []
        fault_index = 0
        for step in range(args.steps):
            while fault_index < len(faults) and step == faults[fault_index][0]:
                _, component, ap_id, failed = faults[fault_index]
                if component == "mains":
                    simulation.set_mains_power(failed)
                else:
                    simulation.set_component_failure(component, failed, ward_id=11,
                                                     ap_id=ap_id)
                fault_index += 1
            snapshot = simulation.step(policy="fair")
            icu = [p for p in snapshot["patients"] if p["ward"] == 11]
            offered, delivered = sum(p["offered"] for p in icu), sum(p["received"] for p in icu)
            power = snapshot["infrastructure_power"]
            trace.append({"time_s": snapshot["time_s"],
                          "icu_mean_aoi_s": float(np.mean([p["aoi_s"] for p in icu])),
                          "icu_weighted_aoi_s": float(np.average([p["aoi_s"] for p in icu],
                              weights=[p["priority_weight"] for p in icu])),
                          "icu_live_pdr": delivered / max(1, offered),
                          "active_aps": list(snapshot["active_aps"].get(11, ())),
                          "mean_icu_sinr": float(np.mean([p["sinr"] for p in icu])),
                          "mean_icu_rf_w": float(np.mean([p["rf_w"] for p in icu])),
                          "mean_icu_dc_w": float(np.mean([p["dc_w"] for p in icu])),
                          "mean_icu_battery_j": float(np.mean([p["battery_j"] for p in icu])),
                          "buffered_delivered_separately": sum(p["buffered_delivered"] for p in icu),
                          "buffered_count": sum(p["buffered_count"] for p in icu),
                          "buffer_overflows": sum(p["buffer_overflows"] for p in icu),
                          "server_powered": power["server_powered"] if power else True,
                          "power_source": power["source"] if power else "mains"})
        ap3_start = next((r["time_s"] for r in trace if 3 in r["active_aps"]), None)
        row = {"scenario": scenario, "seed": args.seed, "steps": args.steps,
               "icu_patients": len(icu), "icu_mean_aoi_s": float(np.mean([r["icu_mean_aoi_s"] for r in trace])),
               "icu_peak_aoi_s": float(max(r["icu_mean_aoi_s"] for r in trace)),
               "icu_pdr": trace[-1]["icu_live_pdr"],
               "ap3_activated_at_s": ap3_start,
               "handover_count": sum(p["handovers"] for p in snapshot["patients"] if p["ward"] == 11),
               "final_active_aps": trace[-1]["active_aps"],
               "final_power_source": trace[-1]["power_source"],
               "buffered_records_uploaded_separately": sum(
                   p["buffered_delivered"] for p in snapshot["patients"] if p["ward"] == 11),
               "buffer_overflows": sum(
                   p["buffer_overflows"] for p in snapshot["patients"] if p["ward"] == 11),
               "ap3_configured_application_budget_bps": network.ap_rate_bps,
               "expected_icu_offered_application_bps": (len(icu) * network.packet_bits /
                                                         network.sampling_intervals_s[2])}
        rows.append(row)
        traces[scenario] = trace
        (args.output / f"{scenario}.json").write_text(json.dumps({"summary": row, "trace": trace}, indent=2) + "\n")
        print(f"{scenario:24s} ICU AoI={row['icu_mean_aoi_s']:.3f}s PDR={100*row['icu_pdr']:.3f}% "
              f"AP3-at={row['ap3_activated_at_s']} finalAPs={row['final_active_aps']} "
              f"power={row['final_power_source']}", flush=True)
    with (args.output / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (args.output / "summary.json").write_text(json.dumps({
        "protocol": {"config": str(args.config), "seed": args.seed, "steps": args.steps,
                     "interval_s": network.interval_s, "workload": ADAPTIVE_CLOSED_LOOP,
                     "note": "Faults are simulated; no clinical hardware test. AP3 budget is an application cap."},
        "scenarios": rows}, indent=2) + "\n")


if __name__ == "__main__":
    main()
