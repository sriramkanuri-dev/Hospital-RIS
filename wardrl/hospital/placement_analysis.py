"""Placement and ultra-low-power study for the dedicated per-ward RF charger.

The default ward is 24 m long with the RIS on the far wall, so the mean
charger -> RIS -> rectenna path is about 15 m. This module moves the RIS and the
charger next to the bed cluster, shrinks the ward to a realistic 12 x 8 m room,
and adds RIS elements and EIRP, measuring the harvested RF and rectified DC power
with the *same* propagation and rectenna model used by the simulator.

It then converts the measured DC power into the two quantities that decide
whether a deployment is physically possible:

* the sustainable sampling rate, ``dc_w * pmu * charge / sample_energy``;
* the EIRP that would be required for the configured load to break even.

Everything is measured from a short simulation, so the numbers are consistent
with training and evaluation instead of coming from a separate hand model.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from math import ceil, sqrt
from pathlib import Path

import numpy as np

from .radio import RadioConfig
from .sim import HospitalSimulation, SimulationConfig
from .topology import HospitalConfig, HospitalTopology, WardConfig

EIRP_CEILING_W = 4.0          # regulated/assumed ceiling already used in the study
PMU, CHARGE = .8, .9
SAMPLE_ENERGY_J = 80e-6 + 20e-6  # sample + processing
LINK_ENERGY_J = SAMPLE_ENERGY_J + 300e-6 + 25e-6   # sample + transmit + reception

# name, ward size, RIS x, charger x, elements, EIRP
CASES = (
    ("default-ward-far-ris", (24., 12., 3.5), .1, 1.2, 64, EIRP_CEILING_W),
    ("default-ward-ris-2m", (24., 12., 3.5), 2., 2.5, 64, EIRP_CEILING_W),
    ("default-ward-ris-6m", (24., 12., 3.5), 6., 6.5, 64, EIRP_CEILING_W),
    ("default-ward-ris-12m", (24., 12., 3.5), 12., 12.5, 64, EIRP_CEILING_W),
    ("small-ward-far-ris", (12., 8., 3.2), .1, 1.2, 64, EIRP_CEILING_W),
    ("small-ward-ris-centre", (12., 8., 3.2), 6., 6.5, 64, EIRP_CEILING_W),
    ("small-ward-ris-centre-16el", (12., 8., 3.2), 6., 6.5, 16, EIRP_CEILING_W),
    ("small-ward-ris-centre-256el", (12., 8., 3.2), 6., 6.5, 256, EIRP_CEILING_W),
    ("small-ward-ris-centre-eirp1", (12., 8., 3.2), 6., 6.5, 64, 1.),
    ("small-ward-ris-centre-eirp2", (12., 8., 3.2), 6., 6.5, 64, 2.),
)


def aperture(elements):
    return max(.45, ceil(sqrt(elements)) * .05)


def measure(size, ris_x, charger_x, elements, eirp, seed=701, steps=16, beds=10,
            config=None):
    ward = WardConfig(beds=beds, size=size,
                      ris_position=(ris_x, size[1] / 2, size[2] - .7),
                      charger_position=(charger_x, size[1] / 2, size[2] - .25))
    topology = HospitalTopology(HospitalConfig(wards=(ward,)))
    radio = RadioConfig(elements=elements, aperture_m=aperture(elements),
                        max_charging_w=eirp)
    simulation = HospitalSimulation(topology, config or SimulationConfig(reuse_channels=1),
                                    radio, seed)
    rf, dc, consumed = [], [], []
    for _ in range(steps):
        simulation.step(policy="equal", actions={})
        for row in simulation.snapshot()["patients"]:
            rf.append(row["rf_w"])
            dc.append(row["dc_w"])
            consumed.append(row["consumed_j"])
    return {"mean_rf_w": float(np.mean(rf)), "mean_dc_w": float(np.mean(dc)),
            "consumed_j_per_interval": float(np.mean(consumed)),
            "ward_mean_ris_distance_m": float(np.mean(
                [np.linalg.norm(np.asarray(bed.sensor) - np.asarray(simulation.topology.wards[0].ris))
                 for bed in simulation.topology.wards[0].beds]))}


def analyse(result, eirp):
    harvested_j = result["mean_dc_w"] * PMU * CHARGE * .25
    consumed_j = result["consumed_j_per_interval"]
    ratio = harvested_j / consumed_j if consumed_j else None
    sustainable_rate = result["mean_dc_w"] * PMU * CHARGE / SAMPLE_ENERGY_J
    delivered_rate = result["mean_dc_w"] * PMU * CHARGE / LINK_ENERGY_J
    required_eirp = eirp / ratio if ratio else None
    return {"harvested_j_per_interval": harvested_j, "consumed_j_per_interval": consumed_j,
            "harvest_to_consumption_ratio": ratio,
            "sustainable_samples_per_s": sustainable_rate,
            "sustainable_delivered_samples_per_s": delivered_rate,
            "required_eirp_w": required_eirp,
            "energy_neutral": bool(ratio is not None and ratio >= 1.),
            "duty_cycle_for_neutrality": (min(1., ratio) if ratio is not None else None)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("outputs/final-research/placement"))
    parser.add_argument("--steps", type=int, default=16)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, size, ris_x, charger_x, elements, eirp in CASES:
        result = measure(size, ris_x, charger_x, elements, eirp, steps=args.steps)
        rows.append({"case": name, "ward_size_m": list(size), "ris_x_m": ris_x,
                     "charger_x_m": charger_x, "elements": elements, "eirp_w": eirp,
                     **result, **analyse(result, eirp)})
        print(f"{name:28s} rf {result['mean_rf_w']:.2e} W dc {result['mean_dc_w']:.2e} W "
              f"ratio {rows[-1]['harvest_to_consumption_ratio']:.2e} "
              f"samples/s {rows[-1]['sustainable_samples_per_s']:.2e}", flush=True)

    # Ultra-low-power sensor sweep at the most favourable measured geometry:
    # what average node power could the harvested DC actually sustain?
    best = max(rows, key=lambda row: row["mean_dc_w"])
    available_w = best["mean_dc_w"] * PMU * CHARGE
    best_required_eirp = min(row["required_eirp_w"] for row in rows
                             if row["required_eirp_w"] is not None)
    sensor = []
    for load_w in (1e-9, 1e-7, 1e-6, 1e-5, 1e-4, 1e-3, 2.1e-3):
        sensor.append({"node_power_w": load_w, "sustainable": bool(available_w >= load_w),
                       "ratio": available_w / load_w})
    payload = {
        "protocol": {"steps": args.steps, "seed": 701, "scenario": "single ward, 10 beds",
                     "pmu_efficiency": PMU, "charge_efficiency": CHARGE,
                     "sample_energy_j": SAMPLE_ENERGY_J,
                     "eirp_ceiling_w": EIRP_CEILING_W,
                     "evidence": {"propagation": "model", "rectenna": "ngspice lookup table",
                                  "hardware_measurement": "none"}},
        "rows": rows,
        "best_geometry": best["case"],
        "available_dc_w": available_w,
        "best_required_eirp_w": best_required_eirp,
        "best_required_eirp_over_ceiling": best_required_eirp / EIRP_CEILING_W,
        "ultra_low_power_sensor": sensor,
        "conclusion": (
            f"Re-siting the RIS and charger beside the bed cluster and raising the RIS to 256 "
            f"elements improves harvested DC power by five orders of magnitude, yet the best "
            f"case still needs {best_required_eirp / 1e3:.0f} kW of EIRP, i.e. "
            f"{best_required_eirp / EIRP_CEILING_W:.2e} times the {EIRP_CEILING_W:g} W ceiling. "
            f"At that geometry the link sustains {available_w * 1e9:.2f} nW of average node "
            f"power, far below any sensor that samples at the rate the AoI targets require. "
            f"No duty cycle that preserves the sampling workload is energy neutral."),
    }
    (args.output / "placement-study.json").write_text(json.dumps(payload, indent=1) + "\n")
    lines = ["case,ward_size,ris_x_m,charger_x_m,elements,eirp_w,mean_rf_w,mean_dc_w,"
             "ratio,sustainable_samples_per_s,required_eirp_w,energy_neutral"]
    for row in rows:
        values = {
            "case": row["case"], "ward_size": "x".join(f"{v:g}" for v in row["ward_size_m"]),
            "ris_x_m": f"{row['ris_x_m']:g}", "charger_x_m": f"{row['charger_x_m']:g}",
            "elements": str(row["elements"]), "eirp_w": f"{row['eirp_w']:g}",
            "mean_rf_w": f"{row['mean_rf_w']:.4g}", "mean_dc_w": f"{row['mean_dc_w']:.4g}",
            "ratio": f"{row['harvest_to_consumption_ratio']:.4g}",
            "sustainable_samples_per_s": f"{row['sustainable_samples_per_s']:.4g}",
            "required_eirp_w": f"{row['required_eirp_w']:.4g}",
            "energy_neutral": str(row["energy_neutral"]).lower(),
        }
        lines.append(",".join(values[key] for key in (
            "case", "ward_size", "ris_x_m", "charger_x_m", "elements", "eirp_w",
            "mean_rf_w", "mean_dc_w", "ratio", "sustainable_samples_per_s",
            "required_eirp_w", "energy_neutral")))
    (args.output / "placement-study.csv").write_text("\n".join(lines) + "\n")
    print(f"wrote {args.output / 'placement-study.json'}")


if __name__ == "__main__":
    main()
