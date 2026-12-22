#!/usr/bin/env python3
"""Six-hour mains/UPS/generator power-flow study for the 110-bed topology."""
import argparse
import csv
import json
from dataclasses import replace
from pathlib import Path

from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import (InfrastructurePowerConfig,
                                  create_infrastructure_power_state)


CASES = {
    "normal-mains": {"mains": True, "config": {}},
    "ups-and-generator": {"mains": False, "config": {}},
    "ups-only": {"mains": False, "config": {"generator_available": False}},
    "no-emergency-supply": {"mains": False, "config": {"ups_capacity_wh": 0.,
                                                            "ups_initial_wh": 0.,
                                                            "generator_available": False}},
    "generator-only": {"mains": False, "config": {"ups_capacity_wh": 0.,
                                                     "ups_initial_wh": 0.}},
    "generator-fuel-depletion": {"mains": False, "config": {"generator_fuel_hours": .1}},
    "limited-500w-ups": {"mains": False, "config": {"ups_max_output_w": 500.,
                                                      "generator_available": False}},
    "mains-restoration": {"mains": False, "config": {"generator_available": False}},
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("configs/hospital_v2.json"))
    parser.add_argument("--output", type=Path,
                        default=Path("outputs/final-research/icu-research/infrastructure-power"))
    parser.add_argument("--hours", type=float, default=6.)
    parser.add_argument("--step-s", type=float, default=1.)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    settings = HospitalSettings.load(args.config)
    if sum(w.beds for w in settings.topology.wards) != 110:
        raise RuntimeError("This protocol expects the 110-bed ICU hospital")
    duration = args.hours * 3600
    steps = int(duration / args.step_s)
    summaries, traces = [], {}
    for name, case in CASES.items():
        params = replace(InfrastructurePowerConfig(), **case["config"])
        from wardrl.hospital.topology import HospitalTopology
        topology = HospitalTopology(settings.topology)
        state = create_infrastructure_power_state(topology, params)
        mains = case["mains"]
        first_server_off = first_all_aps_off = first_generator = None
        first_icu_ap_shed = None
        trace = []
        for index in range(steps):
            time_s = index * args.step_s
            if name == "mains-restoration" and time_s >= 60:
                mains = True
            state.step(args.step_s, mains, topology)
            value = state.telemetry()
            icu_ap_count = sum(powered for (ward_id, _), powered in state.ap_powered.items()
                               if topology.wards[ward_id - 1].config.kind == "icu")
            general_ap_count = value["powered_aps"] - icu_ap_count
            if first_server_off is None and not value["server_powered"]:
                first_server_off = state.time_s
            if first_all_aps_off is None and value["powered_aps"] == 0:
                first_all_aps_off = state.time_s
            if first_generator is None and value["generator_on"]:
                first_generator = state.time_s
            if first_icu_ap_shed is None and icu_ap_count < 3:
                first_icu_ap_shed = state.time_s
            if index % max(1, round(60 / args.step_s)) == 0 or index == steps - 1:
                trace.append({"time_s": state.time_s, **value,
                              "powered_icu_aps": icu_ap_count,
                              "powered_general_aps": general_ap_count})
        summaries.append({"scenario": name, "duration_s": duration,
                          "installed_ap_count": len(state.ap_powered),
                          "modeled_initial_load_w": 23 * params.ap_power_w + 11 * params.poe_switch_power_w
                            + params.server_power_w + 11 * params.ris_controller_power_w
                            + 11 * params.rf_charger_power_w,
                          "ups_capacity_wh": params.ups_capacity_wh,
                          "generator_capacity_w": params.generator_max_output_w,
                          "generator_fuel_hours": params.generator_fuel_hours,
                          "first_generator_on_s": first_generator,
                          "first_server_off_s": first_server_off,
                          "first_all_aps_off_s": first_all_aps_off,
                          "first_icu_ap_shed_s": first_icu_ap_shed,
                          "final_source": state.get_power_source().value,
                          "final_powered_aps": value["powered_aps"],
                          "final_powered_icu_aps": icu_ap_count,
                          "final_server_powered": value["server_powered"],
                          "final_load_w": value["load_w"],
                          "total_infrastructure_energy_wh": value["load_wh_consumed"],
                          "ups_energy_wh_remaining": value["ups_energy_wh"],
                          "generator_fuel_wh_remaining": value["generator_fuel_wh"]})
        traces[name] = trace
        print(f"{name:28s} source={value['source']:9s} server={value['server_powered']} "
              f"APs={value['powered_aps']}/23 ICU_APs={icu_ap_count}/3 "
              f"off_at={first_server_off}", flush=True)
    (args.output / "summary.json").write_text(json.dumps({
        "protocol": {"configuration": str(args.config), "duration_s": duration,
                     "step_s": args.step_s, "model": "infrastructure power-state simulation",
                     "hardware_measurements": False,
                     "note": "Component wattages are stated model assumptions; no facility certification."},
        "cases": summaries, "traces": traces}, indent=2) + "\n")
    with (args.output / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)


if __name__ == "__main__":
    main()
