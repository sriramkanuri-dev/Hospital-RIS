#!/usr/bin/env python3
"""Matched direct-only/reflected-only ns-3 runs for the former 30% case."""
import csv
import json
from pathlib import Path

from wardrl.hospital.ns3_validate import run_channel_plan
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import SimulationConfig
from wardrl.hospital.radio import RadioConfig
from wardrl.hospital.topology import HospitalConfig, WardConfig


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path,
                        default=Path("outputs/final-research/icu-research/ns3-topology-matrix-20hz-propagation"))
    parser.add_argument("--seeds", type=int, nargs="+", default=(1201, 1202, 1203))
    parser.add_argument("--duration", type=float, default=8.)
    parser.add_argument("--interval", type=float, default=.05)
    parser.add_argument("--channels", type=int, nargs="+", default=(1,))
    args = parser.parse_args()
    out = args.output
    out.mkdir(parents=True, exist_ok=True)
    historical = HospitalSettings(topology=HospitalConfig(
        wards=(WardConfig(10, manual_aps=2),) * 10),
        network=SimulationConfig(), radio=RadioConfig())
    current = HospitalSettings.load("configs/hospital_v2.json")
    rows = []
    for label, setup in (("historical-100-bed", historical), ("icu-110-bed", current)):
        setup = HospitalSettings(setup.topology, SimulationConfig(
            interval_s=args.interval, packet_bits=1024, sampling_intervals_s=(args.interval,)*3,
            adaptive_sampling=False), setup.radio, setup.infrastructure_power)
        for mode in ("direct", "reflected"):
            for channel_count in args.channels:
                for seed in args.seeds:
                    result = run_channel_plan(label, channel_count, mode, -1, "pi4", seed,
                        args.duration, args.interval, False, Path("runs/ns3/hospital-ns3"), setup)
                    result.update(topology=label, mode=mode, channels=channel_count)
                    path = out / f"{label}-{mode}-{channel_count}ch-seed{seed}.json"
                    path.write_text(json.dumps(result, indent=2) + "\n")
                    rows.append(result)
                    print(f"{label:18s} mode={mode:8s} seed={seed} PDR={100*result['pdr']:.3f}% "
                          f"AoI={result['mean_aoi_s']:.3f}s", flush=True)
    fields = ("topology", "mode", "channels", "seed", "stations", "aps", "generated",
              "received", "pdr", "goodput_bps", "mean_aoi_s", "mean_delay_s",
              "mac_failed_data_attempts", "mac_final_data_failures")
    with (out / "summary.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: row.get(key) for key in fields} for row in rows)
    (out / "summary.json").write_text(json.dumps({"protocol": {
        "interval_s": args.interval, "duration_s": args.duration, "packet_bits": 1024,
        "payload_bytes": 128, "sequence_timestamp_header_bytes": 12,
        "seeds": args.seeds, "channel_count": args.channels,
        "modes": ["direct", "reflected"],
        "note": "Matched ns-3 3.44 20 Hz offered load; channel/MAC behavior is simulated."},
        "runs": rows}, indent=2) + "\n")


if __name__ == "__main__":
    main()
