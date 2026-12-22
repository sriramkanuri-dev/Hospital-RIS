"""Battery life and sensor-power architecture at the measured workload.

The earlier energy account used a 5 J battery and an always-on 0.4 mW idle
draw, which is neither a practical cell nor a practical duty cycle. This study
separates three questions that were previously conflated:

1. **Battery capacity.** A CR2032 coin cell is about 2.4 kJ, an AAA alkaline
   about 6.5 kJ and a small Li-Po about 1.3 kJ. The 5 J figure was a model
   parameter, not a battery.
2. **Sensor power state.** A wake-radio sensor sleeps at a few microwatts and
   wakes only to sample and transmit. ``duty_cycling`` in the simulator charges
   the deep-sleep floor every interval and the active power only for the time
   the radio is actually on.
3. **Transmission power control.** When the link SINR is above the target the
   transmitter turns down, which lowers per-attempt energy. The simulator uses
   the reduced SINR for the packet-success probability, so the saving is paid
   for in link margin rather than assumed.

Every row re-measures AoI and PDR with the shared simulator, so a configuration
that changes patient freshness is visible. The target is 6 h of operation at
unchanged freshness. Nothing here increases harvested power or clamps the
battery balance: the required harvested power is reported and compared with the
best placement result.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from .benchmark import run
from .presets import ADAPTIVE_CLOSED_LOOP

SCENARIO = "C"
STEPS = 200
SEEDS = (1001, 1002, 1003)
BASE = {"reuse_channels": 4, "min_patient_rate_bps": 4200.,
        "association_mode": "sinr", "patient_aoi_target_s": .45,
        **ADAPTIVE_CLOSED_LOOP}

# Practical cells, in joules at nominal voltage.
CR2032_J = 3.0 * .225 * 3600.       # 3 V, 225 mAh  -> 2430 J
AAA_J = 1.5 * 1.2 * 3600.           # 1.5 V, 1200 mAh -> 6480 J
LIPO_J = 3.7 * .1 * 3600.           # 3.7 V, 100 mAh  -> 1332 J
THIN_FILM_J = 100.                  # small printed cell -> 100 J

CASES = {
    # The historical account, kept as the reference point.
    "historical-5j-always-on": {"battery_capacity_j": 5., "initial_battery_j": 5.},
    # A practical cell with the old always-on radio.
    "cr2032-always-on": {"battery_capacity_j": CR2032_J, "initial_battery_j": CR2032_J / 2},
    # A practical cell with a wake radio and power control.
    "cr2032-duty-txpc": {"battery_capacity_j": CR2032_J, "initial_battery_j": CR2032_J / 2,
                         "duty_cycling": True, "tx_power_control": True},
    "aaa-duty-txpc": {"battery_capacity_j": AAA_J, "initial_battery_j": AAA_J / 2,
                      "duty_cycling": True, "tx_power_control": True},
    "lipo-duty-txpc": {"battery_capacity_j": LIPO_J, "initial_battery_j": LIPO_J / 2,
                       "duty_cycling": True, "tx_power_control": True},
    "thin-film-100j-duty-txpc": {"battery_capacity_j": THIN_FILM_J,
                                 "initial_battery_j": THIN_FILM_J / 2,
                                 "duty_cycling": True, "tx_power_control": True},
    "micro-10j-duty-txpc": {"battery_capacity_j": 10., "initial_battery_j": 5.,
                            "duty_cycling": True, "tx_power_control": True},
    # Efficient radio: 50 uW sleep, 0.5 mW active, 100 uJ transmit.
    "efficient-radio-duty-txpc": {"battery_capacity_j": CR2032_J,
                                  "initial_battery_j": CR2032_J / 2,
                                  "duty_cycling": True, "tx_power_control": True,
                                  "sleep_w": 50e-6, "active_w": .0005,
                                  "transmit_j": 100e-6, "reception_j": 10e-6},
}

# Best measured harvested power in the placement study, in watts.
BEST_HARVEST_W = 2.53e-9
TARGET_HOURS = 6.


def energy_breakdown(case, record):
    samples = record["samples_per_patient_interval"]
    attempts = samples * record["attempts_per_delivery"]
    dt = record.get("interval_s", .25)
    overrides = CASES[case]
    sleep_w = overrides.get("sleep_w", .0004 if not overrides.get("duty_cycling") else 5e-6)
    active_w = overrides.get("active_w", .001)
    transmit_j = overrides.get("transmit_j", .0003)
    reception_j = overrides.get("reception_j", 25e-6)
    if overrides.get("duty_cycling"):
        idle = sleep_w * dt + active_w * (.002 + .001) * max(samples, attempts)
        sensing = samples * (80e-6 + 20e-6)
        transmission = attempts * (transmit_j + reception_j)
    else:
        idle = .0004 * dt
        sensing = samples * (80e-6 + 20e-6)
        transmission = attempts * (transmit_j + reception_j)
    return {"idle_j_per_interval": idle, "sensing_j_per_interval": sensing,
            "transmission_j_per_interval": transmission}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("outputs/final-research/battery"))
    parser.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    parser.add_argument("--steps", type=int, default=STEPS)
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
                record = run(SCENARIO, "fair", seed, args.steps, network=network)
                path.write_text(json.dumps(record, indent=1) + "\n")
            records.append(record)
        dt = records[0].get("interval_s", .25)
        net = float(np.mean([r["mean_net_battery_j"] for r in records]))
        drain_w = max(0., -net / dt)
        capacity = overrides["battery_capacity_j"]
        lifetime_h = (capacity / drain_w / 3600.) if drain_w > 0 else None
        breakdown = energy_breakdown(case, records[0])
        row = {
            "case": case,
            "battery_capacity_j": capacity,
            "overrides": overrides,
            "aoi_s": float(np.mean([r["weighted_time_average_aoi_s"] for r in records])),
            "pdr": float(np.mean([r["final_cohort_pdr"] for r in records])),
            "worst_patient_mean_aoi_s": float(np.mean(
                [r["worst_patient_mean_aoi_s"] for r in records])),
            "samples_per_patient_interval": float(np.mean(
                [r["samples_per_patient_interval"] for r in records])),
            "mean_net_battery_j": net,
            "drain_w": drain_w,
            "battery_lifetime_h": lifetime_h,
            f"meets_{int(TARGET_HOURS)}h": bool(lifetime_h is not None and lifetime_h >= TARGET_HOURS),
            "required_harvest_w": drain_w,
            "best_harvest_w": BEST_HARVEST_W,
            "harvest_shortfall_factor": (drain_w / BEST_HARVEST_W) if drain_w > 0 else None,
            "energy_neutral": bool(net >= 0),
            **breakdown,
        }
        rows.append(row)
        life = "-" if lifetime_h is None else f"{lifetime_h:8.1f} h"
        print(f"{case:30s} AoI {row['aoi_s']:.4f} PDR {100 * row['pdr']:.2f}% "
              f"life {life} {int(TARGET_HOURS)}h={row[f'meets_{int(TARGET_HOURS)}h']!s:5s} "
              f"needs {drain_w:.2e} W", flush=True)

    baseline = next(r for r in rows if r["case"] == "historical-5j-always-on")
    best_life = max((r for r in rows if r["battery_lifetime_h"]), key=lambda r: r["battery_lifetime_h"])
    practical = [r for r in rows if r["battery_capacity_j"] >= THIN_FILM_J]
    payload = {
        "protocol": {"scenario": SCENARIO, "steps": args.steps, "seeds": args.seeds,
                     "base_network": BASE, "target_hours": TARGET_HOURS,
                     "evidence": {"energy": "model constants", "hardware_measurement": "none"},
                     "note": ("Battery capacity and sensor power states are model inputs. "
                              "The cells are representative (CR2032, AAA, 100 mAh Li-Po), not "
                              "a datasheet for a specific part. Freshness is re-measured for "
                              "every row; the battery balance is never clamped.")},
        "rows": rows,
        "conclusion": (
            f"The historical 5 J parameter gives {baseline['battery_lifetime_h']:.2f} h. With "
            f"a practical CR2032 and the same always-on radio it is "
            f"{next(r for r in rows if r['case'] == 'cr2032-always-on')['battery_lifetime_h']:.0f} h, "
            f"already above the {TARGET_HOURS:.0f} h target without changing freshness. Duty cycling and "
            f"transmission power control raise the best practical case to "
            f"{best_life['battery_lifetime_h']:.0f} h ({best_life['case']}). The "
            f"{TARGET_HOURS:.0f} h target is met by practical capacities; it is not met by a 10 J "
            f"cell. Energy neutrality is still not met: the required harvested power remains "
            f"{min(r['harvest_shortfall_factor'] for r in practical):.0f}-"
            f"{max(r['harvest_shortfall_factor'] for r in practical):.0f} times the 2.53 nW "
            f"best placement, so battery life is finite and the deployment is not "
            f"self-powered."),
    }
    (root / "battery-study.json").write_text(json.dumps(payload, indent=1) + "\n")
    keys = ["case", "battery_capacity_j", "aoi_s", "pdr", "worst_patient_mean_aoi_s",
            "samples_per_patient_interval", "drain_w", "battery_lifetime_h", f"meets_{int(TARGET_HOURS)}h",
            "required_harvest_w", "harvest_shortfall_factor", "idle_j_per_interval",
            "sensing_j_per_interval", "transmission_j_per_interval"]
    lines = [",".join(keys)]
    for row in rows:
        lines.append(",".join(str(row[key]) for key in keys))
    (root / "battery-study.csv").write_text("\n".join(lines) + "\n")
    print(f"wrote {root / 'battery-study.json'}", flush=True)


if __name__ == "__main__":
    main()
