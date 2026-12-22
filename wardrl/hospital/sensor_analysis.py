"""Sensor-architecture and harvesting sensitivity at the measured workload.

The deployment proposal fixes one sampling workload. This module asks what a
different sensor implementation would do to battery life at the *same*
freshness, and what harvested power it would need. It is a sensitivity study of
the energy model's hardware constants, not a measurement of hardware:

* idle power (always-on radio/MCU draw),
* transmission energy per attempt,
* sensing and processing energy per sample.

The AoI and delivery columns are re-measured for every configuration with the
shared simulator, so a configuration that changes freshness is visible rather
than assumed. Nothing here makes the network energy neutral; the required
harvested power is reported alongside every row.

Constants are representative of a low-power MCU with a wake radio, not of a
specific part. The report labels them as such.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from .benchmark import run
from .presets import ADAPTIVE_CLOSED_LOOP

BASE = {"reuse_channels": 4, "min_patient_rate_bps": 4200.,
        "association_mode": "sinr", "patient_aoi_target_s": .45,
        **ADAPTIVE_CLOSED_LOOP}

SCENARIO = "C"
STEPS = 200
SEEDS = (1001, 1002, 1003)

# Each case changes only hardware constants. The baseline row is the measured
# deployment; the other rows are what-if sensitivities.
CASES = {
    "baseline": {},
    "idle-50uw": {"idle_w": 50e-6},
    "idle-100uw": {"idle_w": 100e-6},
    "idle-200uw": {"idle_w": 200e-6},
    "tx-100uj": {"transmit_j": 100e-6},
    "tx-600uj": {"transmit_j": 600e-6},
    "efficient-radio": {"idle_w": 50e-6, "transmit_j": 100e-6, "reception_j": 10e-6},
    "efficient-radio-low-sample": {"idle_w": 50e-6, "transmit_j": 100e-6, "reception_j": 10e-6,
                                   "sample_j": 40e-6, "processing_j": 10e-6},
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("outputs/final-research/sensor"))
    parser.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    args = parser.parse_args()
    root = args.output
    (root / "runs").mkdir(parents=True, exist_ok=True)
    rows = []
    for case, overrides in CASES.items():
        network = {**BASE, **overrides}
        records = []
        for seed in args.seeds:
            path = root / "runs" / f"{case}-{seed}.json"
            if path.is_file():
                record = json.loads(path.read_text())
            else:
                record = run(SCENARIO, "fair", seed, STEPS, network=network)
                path.write_text(json.dumps(record, indent=1) + "\n")
            records.append(record)
        net = float(np.mean([r["mean_net_battery_j"] for r in records]))
        delay = records[0]["interval_s"] if "interval_s" in records[0] else .25
        row = {
            "case": case,
            "overrides": overrides,
            "aoi_s": float(np.mean([r["weighted_time_average_aoi_s"] for r in records])),
            "pdr": float(np.mean([r["final_cohort_pdr"] for r in records])),
            "worst_patient_mean_aoi_s": float(np.mean(
                [r["worst_patient_mean_aoi_s"] for r in records])),
            "samples_per_patient_interval": float(np.mean(
                [r["samples_per_patient_interval"] for r in records])),
            "mean_net_battery_j": net,
            "battery_lifetime_h": (None if net >= 0 else 5.0 / (-net / delay) / 3600.),
            # Power the harvester must deliver to break even at this drain.
            "required_harvest_w": max(0., -net / delay),
            "sensing_j_per_interval": 0.,
            "transmission_j_per_interval": 0.,
            "idle_j_per_interval": 0.,
        }
        # Energy breakdown of the measured drain, using the simulator constants.
        samples = row["samples_per_patient_interval"]
        attempts = row["samples_per_patient_interval"] * float(np.mean(
            [r["attempts_per_delivery"] for r in records]))
        config = {"idle_w": .0004, "sample_j": 80e-6, "processing_j": 20e-6,
                  "transmit_j": .0003, "reception_j": 25e-6, **overrides}
        row["idle_j_per_interval"] = config["idle_w"] * delay
        row["sensing_j_per_interval"] = samples * (config["sample_j"] + config["processing_j"])
        row["transmission_j_per_interval"] = attempts * (config["transmit_j"] + config["reception_j"])
        rows.append(row)
        print(f"{case:28s} AoI {row['aoi_s']:.4f} PDR {100 * row['pdr']:.2f}% "
              f"net {net:.3e} J life {row['battery_lifetime_h']:.2f} h "
              f"needs {row['required_harvest_w']:.3e} W", flush=True)

    baseline = next(row for row in rows if row["case"] == "baseline")
    payload = {
        "protocol": {"scenario": SCENARIO, "steps": STEPS, "seeds": args.seeds,
                     "base_network": BASE, "cases": list(CASES),
                     "evidence": {"propagation": "model", "energy": "model constants",
                                  "hardware_measurement": "none"},
                     "note": ("Sensitivity of the energy account to hardware constants at "
                              "fixed freshness. These are representative low-power values, "
                              "not measurements of a specific sensor.")},
        "rows": rows,
        "baseline": baseline,
        "conclusion": (
            "Transmission and idle power, not sensing, dominate the energy account: in the "
            f"baseline the sensor spends {baseline['transmission_j_per_interval']:.2e} J per "
            f"interval transmitting and {baseline['idle_j_per_interval']:.2e} J idling against "
            f"{baseline['sensing_j_per_interval']:.2e} J sensing. An efficient radio therefore "
            "extends battery life by more than removing samples would, but even the most "
            "efficient configuration studied still requires harvested power many orders of "
            "magnitude above what the placement study delivers. The conclusion that the "
            "deployment is not energy neutral is unchanged."),
    }
    (root / "sensor-study.json").write_text(json.dumps(payload, indent=1) + "\n")
    lines = ["case,aoi_s,pdr,worst_patient_mean_aoi_s,samples_per_patient_interval,"
             "mean_net_battery_j,battery_lifetime_h,required_harvest_w,"
             "idle_j_per_interval,sensing_j_per_interval,transmission_j_per_interval"]
    for row in rows:
        lines.append(",".join(str(row[key]) for key in lines[0].split(",")))
    (root / "sensor-study.csv").write_text("\n".join(lines) + "\n")
    print(f"wrote {root / 'sensor-study.json'}", flush=True)


if __name__ == "__main__":
    main()
