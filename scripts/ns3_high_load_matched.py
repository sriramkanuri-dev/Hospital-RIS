#!/usr/bin/env python3
"""Matched 20 Hz ns-3 PDR audit separating propagation and channel reuse."""
import csv
import json
from pathlib import Path

from wardrl.hospital.ns3_validate import run_channel_plan
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import SimulationConfig
from wardrl.hospital.radio import RadioConfig
from wardrl.hospital.topology import HospitalConfig, WardConfig


def main():
    out = Path("outputs/final-research/icu-research/ns3-high-load-matched")
    out.mkdir(parents=True, exist_ok=True)
    historical = HospitalSettings(topology=HospitalConfig(
        wards=(WardConfig(10, manual_aps=2),) * 10), network=SimulationConfig(),
        radio=RadioConfig())
    current = HospitalSettings.load("configs/hospital_v2.json")
    rows = []
    for label, original in (("historical-100-bed", historical), ("icu-110-bed", current)):
        setup = HospitalSettings(original.topology, SimulationConfig(
            interval_s=.05, packet_bits=1024, sampling_intervals_s=(.05,)*3,
            adaptive_sampling=False), original.radio, original.infrastructure_power)
        plans = (("combined", 1), ("combined", 3), ("combined", 4), ("reflected", 1))
        for mode, channels in plans:
            for seed in (1201, 1202, 1203):
                row = run_channel_plan(label, channels, mode, 1, "pi4", seed,
                                       8., .05, False, Path("runs/ns3/hospital-ns3"), setup)
                row.update(topology=label, mode=mode, channels=channels)
                path = out / f"{label}-{mode}-reuse{channels}-seed{seed}.json"
                path.write_text(json.dumps(row, indent=2) + "\n")
                rows.append(row)
                print(f"{label:18s} mode={mode:8s} reuse={channels} seed={seed} "
                      f"PDR={100*row['pdr']:.3f}% AoI={row['mean_aoi_s']:.3f}s", flush=True)
    fields = ("topology", "mode", "channels", "seed", "stations", "aps", "generated",
              "received", "pdr", "goodput_bps", "mean_aoi_s", "mean_delay_s",
              "mac_failed_data_attempts", "mac_final_data_failures")
    with (out / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader(); writer.writerows({k:r.get(k) for k in fields} for r in rows)
    (out / "summary.json").write_text(json.dumps({"protocol": {
        "duration_s": 8., "interval_s": .05, "packet_bits": 1024,
        "socket_payload_bytes": 140, "channel_groups_are_isolated": True,
        "seeds": [1201, 1202, 1203],
        "purpose": "Matched packet-rate test separates direct+RIS vs RIS-only and reuse1/3/4."},
        "runs": rows}, indent=2) + "\n")


if __name__ == "__main__":
    main()
