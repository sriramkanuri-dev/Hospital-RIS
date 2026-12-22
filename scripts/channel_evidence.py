#!/usr/bin/env python3
"""Measure the co-channel interference regime quoted in the report.

Runs the shared simulator for reuse 1 and 3, and records, per interval, the
noise floor, the aggregate interference at each patient's serving AP, the SINR
of patients that actually transmit, and the BPSK packet success probability of
those links. The output is a small JSON file; the report quotes it rather than
an estimate.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from wardrl.hospital.benchmark import scenario
from wardrl.hospital.sim import HospitalSimulation, WardAction
from wardrl.hospital.topology import HospitalTopology


def run(reuse: int, seed: int, steps: int) -> dict:
    topology, config, radio = scenario("C")
    from dataclasses import replace
    config = replace(config, reuse_channels=reuse)
    simulation = HospitalSimulation(HospitalTopology(topology), config, radio, seed)
    codes = {}
    interference, sinr, success = [], [], []
    for _ in range(steps):
        actions = {}
        for ward_id, channel in simulation.radios.items():
            if ward_id not in codes or codes[ward_id][0] is not channel:
                codes[ward_id] = (channel, channel.coverage_code())
            actions[ward_id] = WardAction(code=int(codes[ward_id][1]))
        snapshot = simulation.step(policy="aoi", actions=actions)
        for row in snapshot["patients"]:
            interference.append(row.get("interference_w"))
            if row.get("used_airtime_fraction", 0.) > 0 and row.get("sinr", 0.) > 0:
                sinr.append(row["sinr"])
                success.append(row.get("packet_success_probability"))
    from wardrl.channel import noise_power_w
    noise_w = noise_power_w(radio.bandwidth_hz, 7.)
    interference = np.asarray([v for v in interference if v is not None], dtype=float)
    sinr = np.asarray(sinr, dtype=float)
    success = np.asarray([v for v in success if v is not None], dtype=float)
    return {
        "reuse_channels": reuse, "seed": seed, "steps": steps, "policy": "aoi",
        "network": {"bandwidth_hz": radio.bandwidth_hz},
        "noise_floor_w": float(noise_w),
        "interference_median_w": float(np.median(interference)),
        "interference_mean_w": float(np.mean(interference)),
        "interference_p95_w": float(np.percentile(interference, 95)),
        "transmitting_samples": int(len(sinr)),
        "sinr_median_db": float(10 * np.log10(np.median(sinr))) if len(sinr) else None,
        "sinr_p05_db": float(10 * np.log10(np.percentile(sinr, 5))) if len(sinr) else None,
        "packet_success_median": float(np.median(success)) if len(success) else None,
        "packet_success_mean": float(np.mean(success)) if len(success) else None,
        "packet_success_p05": float(np.percentile(success, 5)) if len(success) else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("outputs/final-research/channel"))
    parser.add_argument("--seeds", type=int, nargs="+", default=[801, 802, 803])
    parser.add_argument("--steps", type=int, default=200)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    records = []
    for reuse in (1, 2, 3):
        for seed in args.seeds:
            record = run(reuse, seed, args.steps)
            records.append(record)
            print(f"reuse {reuse} seed {seed}: interference median "
                  f"{record['interference_median_w']:.3e} W, SINR p05 "
                  f"{record['sinr_p05_db']} dB, success mean "
                  f"{record['packet_success_mean']}", flush=True)
    path = args.output / "channel-evidence.json"
    path.write_text(json.dumps({"protocol": {"scenario": "C", "seeds": args.seeds,
                                             "steps": args.steps, "policy": "aoi"},
                                "records": records}, indent=1) + "\n")
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
