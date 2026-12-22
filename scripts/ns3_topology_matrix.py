#!/usr/bin/env python3
"""Matched ns-3 packet validation for preserved 100-bed and ICU 110-bed layouts."""
import argparse
import csv
import json
from pathlib import Path

from wardrl.hospital.ns3_validate import run_channel_plan
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import SimulationConfig
from wardrl.hospital.radio import RadioConfig
from wardrl.hospital.topology import HospitalConfig, WardConfig


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path,
                        default=Path("outputs/final-research/ns3/topology-matrix"))
    parser.add_argument("--binary", type=Path, default=Path("runs/ns3/hospital-ns3"))
    parser.add_argument("--duration", type=float, default=8.)
    parser.add_argument("--interval", type=float, default=.25)
    parser.add_argument("--seeds", type=int, nargs="+", default=(1201, 1202, 1203))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    historic = HospitalSettings(
        topology=HospitalConfig(wards=(WardConfig(10, manual_aps=2),) * 10),
        network=SimulationConfig(), radio=RadioConfig())
    current = HospitalSettings.load("configs/hospital_v2.json")
    all_rows = []
    for label, setup in (("historical-100-bed", historic), ("icu-110-bed", current)):
        # Keep the workload parameters matched while adapting only the topology.
        setup = HospitalSettings(setup.topology,
                                 SimulationConfig(interval_s=args.interval,
                                                  packet_bits=1024,
                                                  sampling_intervals_s=(args.interval,) * 3,
                                                  adaptive_sampling=False), setup.radio,
                                 setup.infrastructure_power)
        config_path = args.output / f"{label}.config.json"
        config_path.write_text(json.dumps(setup.export(), indent=2) + "\n")
        for channels in (3, 4):
            for seed in args.seeds:
                result = run_channel_plan(label, channels, "combined", -1, "pi4", seed,
                                          args.duration, args.interval, False, args.binary, setup)
                result["topology"] = label
                result["configuration"] = str(config_path)
                result["application_payload_bytes"] = 128
                result["socket_packet_bytes_including_sequence_timestamp_header"] = 140
                path = args.output / f"{label}-reuse{channels}-seed{seed}.json"
                path.write_text(json.dumps(result, indent=2) + "\n")
                all_rows.append(result)
                print(f"{label} reuse={channels} seed={seed} stations={result['stations']} "
                      f"APs={result['aps']} generated={result['generated']} "
                      f"PDR={100*result['pdr']:.3f}% meanAoI={result['mean_aoi_s']:.3f}s",
                      flush=True)
    with (args.output / "summary.csv").open("w", newline="") as stream:
        fields = ("topology", "channels", "seed", "stations", "aps", "generated", "received",
                  "pdr", "goodput_bps", "mean_aoi_s", "mean_delay_s",
                  "mac_failed_data_attempts", "mac_final_data_failures")
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows({key: row.get(key) for key in fields} for row in all_rows)
    (args.output / "summary.json").write_text(json.dumps({
        "protocol": {"profile": "802.11n HT MCS0", "propagation": "combined direct+RIS",
                     "payload_bits": 1024, "application_payload_bytes": 128,
                     "socket_packet_bytes_including_SeqTsHeader": 140,
                     "sampling_interval_s": args.interval, "duration_s": args.duration,
                     "seeds": args.seeds, "channel_plan": "ward_id modulo channels",
                     "note": "Each channel group is a separate ns-3 run; cross-channel adjacent leakage is not simulated."},
        "runs": all_rows,
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
