#!/usr/bin/env python3
"""Matched unrestricted-SINR handover reference for ICU development sweeps."""
import argparse, json
from dataclasses import replace
from pathlib import Path

from wardrl.hospital.presets import ADAPTIVE_CLOSED_LOOP, DEPLOYMENT
from wardrl.hospital.settings import HospitalSettings
from icu_event_driven_study import evaluate


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--config", type=Path, default=Path("configs/hospital_v2_selected.json"))
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--seeds", type=int, nargs="+", default=(2311, 2312))
    p.add_argument("--duration-s", type=float, default=120.)
    a = p.parse_args()
    base = HospitalSettings.load(a.config)
    net = replace(base.network, **({**DEPLOYMENT, **ADAPTIVE_CLOSED_LOOP,
        "interval_s": .05, "event_driven_packets": True,
        "association_mode": "sinr", "handover_hysteresis_db": 0.,
        "min_residence_s": 0., "handover_penalty": 0.,
        "icu_handover_hysteresis_db": None, "icu_min_residence_s": None,
        "icu_handover_penalty": None,
        "initial_battery_j": base.network.battery_capacity_j}))
    settings = HospitalSettings(base.topology, net, base.radio, base.infrastructure_power)
    a.output.mkdir(parents=True, exist_ok=True)
    rows = []
    for seed in a.seeds:
        row = evaluate(settings, "fair", "event-driven", seed, round(a.duration_s/.05))
        row.update(arm="sinr-unrestricted", seed=seed, duration_s=a.duration_s)
        path = a.output / f"sinr-unrestricted-seed{seed}.json"
        path.write_text(json.dumps(row, indent=2) + "\n")
        rows.append(row)
        print(f"seed={seed} total handovers={row['hospital']['handovers']} "
              f"ICU={row['icu']['handovers']} max ICU AoI={row['icu']['max_instantaneous_peak_aoi_s']:.3f}s "
              f"ICU PDR={row['icu']['pdr']:.6%}", flush=True)
    (a.output / "summary.json").write_text(json.dumps({"protocol": {
        "heldout": False, "configuration": "same selected topology/workload; SINR association with zero hysteresis/residence/penalty",
        "seeds": list(a.seeds), "duration_s": a.duration_s}, "runs": rows}, indent=2) + "\n")


if __name__ == "__main__": main()
