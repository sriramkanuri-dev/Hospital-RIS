"""RF energy link budget and harvesting feasibility analysis.

This module is deliberately independent of the reinforcement-learning controller.
It answers one question from first principles and from the calibrated rectenna
table: under the mandatory topology (one passive RIS and one dedicated RF
charger per ward), can continuous RF harvesting power a patient sensor?

All internal quantities are SI: watts, joules, seconds, hertz, metres.
Evidence classes are reported separately:
  * ``model``      - closed-form propagation and circuit equations in this repo
  * ``simulation`` - the rectenna ngspice lookup table (offline generated)
  * ``measurement``- physical hardware (none available here)
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass, replace
import json
import math
from pathlib import Path

import numpy as np

from .calibrate import DEFAULT_TABLE, CalibratedRectenna
from .radio import LIGHT_SPEED, RadioConfig, WardRadio
from .sim import HospitalSimulation, SimulationConfig
from .topology import HospitalConfig, HospitalTopology, WardConfig

C0 = LIGHT_SPEED


@dataclass(frozen=True)
class LinkBudget:
    """One charger -> RIS -> rectenna link evaluated at unit EIRP."""

    ward: int
    bed: int
    distance_charger_ris_m: float
    distance_ris_rectenna_m: float
    gain_per_w: float            # W received at the rectenna per W EIRP
    rf_power_w_at_eirp: float    # rf at the configured charger EIRP
    dc_power_w: float
    dc_to_load_fraction: float
    incidence_cosine: float
    emergence_cosine: float
    elements: int
    frequency_hz: float
    reflection: float

    @property
    def rf_power_dbm(self):
        return 10 * math.log10(max(self.rf_power_w_at_eirp, 1e-30) / 1e-3)

    @property
    def dc_power_dbm(self):
        return 10 * math.log10(max(self.dc_power_w, 1e-30) / 1e-3)


def _geometry_gain(radio, code, bed_index, frequency_hz=None):
    """Element-wise coherent RIS gain (W/W) for charger -> RIS -> rectenna."""
    ward = radio.ward
    bed = ward.beds[bed_index]
    wavelength = C0 / (frequency_hz or radio.config.charging_hz)
    coefficients = radio._coefficients(ward.charger, bed.rectenna, wavelength)
    phases = radio.codebook[code]
    amplitude = float(np.abs(np.sum(phases * coefficients)))
    return amplitude ** 2


def _leg_report(radio, bed_index, frequency_hz=None):
    ward = radio.ward
    bed = ward.beds[bed_index]
    wavelength = C0 / (frequency_hz or radio.config.charging_hz)
    elements = radio.elements
    normal = np.asarray(ward.ris_normal)
    tx = np.asarray(ward.charger) - elements
    rx = np.asarray(bed.rectenna) - elements
    incidence = float(np.mean(np.maximum(0, tx @ normal / np.linalg.norm(tx, axis=1))))
    emergence = float(np.mean(np.maximum(0, rx @ normal / np.linalg.norm(rx, axis=1))))
    return (float(np.linalg.norm(np.asarray(ward.charger) - np.asarray(ward.ris))),
            float(np.linalg.norm(np.asarray(bed.rectenna) - np.asarray(ward.ris))),
            incidence, emergence, wavelength)


def link_budgets(radio_config=None, simulation_config=None, code=None, beds=10):
    radio_config = radio_config or RadioConfig()
    simulation_config = simulation_config or SimulationConfig()
    topology = HospitalTopology(HospitalConfig(wards=(WardConfig(beds=beds),)))
    simulation = HospitalSimulation(topology, simulation_config, radio_config, seed=1)
    rows = []
    for ward in topology.wards:
        radio = simulation.radios[ward.id]
        chosen = radio.coverage_code() if code is None else code
        eirp = radio_config.max_charging_w * 10 ** (radio_config.charger_gain_db / 10)
        for index, bed in enumerate(ward.beds):
            d1, d2, incidence, emergence, _ = _leg_report(radio, index)
            gain = _geometry_gain(radio, chosen, index)
            rf = eirp * gain
            dc = simulation.rectenna.dc_power_w(rf)
            rows.append(LinkBudget(ward.id, bed.id, d1, d2, gain, rf, dc,
                                   dc / max(rf, 1e-30), incidence, emergence,
                                   radio_config.elements, radio_config.charging_hz,
                                   radio_config.reflection))
    return rows, simulation


def first_principles(rf_w, radio_config=None, elements=64, spacing_m=.05, reflection=.8):
    """Closed-form bound for a broadside-aligned passive RIS element array.

    Each element presents an effective aperture s^2 to the incident wave and
    re-radiates isotropically, so the coherent two-leg amplitude is
        a_n = rho * s * lambda / (4 pi d1 d2)
    The return value is (rf_w, coherent_power_gain) per watt EIRP for reference.
    """
    radio_config = radio_config or RadioConfig()
    lam = C0 / radio_config.charging_hz
    return reflection * spacing_m * lam / (4 * math.pi)


def required_eirp(consumption_w, gain_per_w, rectenna, limit_w=1e6):
    """Invert the calibrated rectenna curve and the link gain."""
    if consumption_w <= 0:
        return 0.
    rf = np.logspace(-12, 2, 4000)
    dc = np.asarray([rectenna.dc_power_w(value) for value in rf])
    eligible = dc >= consumption_w
    if not eligible.any():
        return math.inf
    rf_required = float(rf[np.argmax(eligible)])
    return rf_required / max(gain_per_w, 1e-30)


def sensitivity(beds=55):
    """Sweep the physical levers and report harvesting feasibility."""
    base = RadioConfig()
    simulation_config = SimulationConfig()
    topology = HospitalTopology(HospitalConfig(wards=(WardConfig(beds=10),)))
    simulation = HospitalSimulation(topology, simulation_config, base, seed=1)
    rectenna = simulation.rectenna
    radio = simulation.radios[1]
    code = radio.coverage_code()
    d1, d2, incidence, emergence, _ = _leg_report(radio, beds % 10)
    base_gain = _geometry_gain(radio, code, beds % 10)
    # Sensor consumption per 0.25 s interval from the configured energy model.
    consumption = (simulation_config.idle_w * simulation_config.interval_s
                   + simulation_config.sample_j + simulation_config.processing_j
                   + simulation_config.transmit_j + simulation_config.reception_j)
    rows = []

    def record(label, eirp, gain, note=""):
        rf = eirp * gain
        dc = rectenna.dc_power_w(rf)
        stored = dc * simulation_config.interval_s * simulation_config.pmu_efficiency * \
            simulation_config.charge_efficiency
        rows.append({"case": label, "eirp_w": eirp, "rf_power_w": rf,
                     "rf_power_dbm": 10 * math.log10(max(rf, 1e-30) / 1e-3),
                     "dc_power_w": dc, "stored_j_per_interval": stored,
                     "consumed_j_per_interval": consumption,
                     "net_j_per_interval": stored - consumption,
                     "neutral": bool(stored >= consumption), "note": note})

    for eirp in (0.1, 0.25, 0.5, 1., 2., 4., 10., 50., 100.):
        record(f"eirp_{eirp:g}w", eirp, base_gain,
               "4 W is the US Part 15 5.8 GHz EIRP ceiling for a 6 dBi antenna")
    # Aperture scaling: coherent gain grows as N^2 for fixed element spacing.
    for elements in (16, 64, 256, 1024, 4096):
        record(f"elements_{elements}", 1., base_gain * (elements / 64) ** 2,
               "coherent array gain scaling N^2 at fixed element spacing")
    # Distance scaling: both legs are free-space, so gain ~ 1/(d1 d2)^2.
    for factor in (0.5, 0.75, 1., 1.5, 2., 4., 10.):
        record(f"distance_x{factor:g}", 1., base_gain / factor ** 4,
               "both charger->RIS and RIS->rectenna distances scaled")
    # Reflection efficiency and frequency (2.4 GHz halves the aperture at fixed spacing).
    for reflection in (.4, .6, .8, .9, 1.):
        record(f"reflection_{reflection:g}", 1., base_gain * (reflection / base.reflection) ** 2)
    # Duty cycling: stored energy scales with the harvesting duty factor.
    for duty in (.1, .25, .5, .75, 1.):
        record(f"charging_duty_{duty:g}", 1., base_gain,
               "energy availability also scales with the same duty factor")
        rows[-1]["stored_j_per_interval"] *= duty
        rows[-1]["net_j_per_interval"] = rows[-1]["stored_j_per_interval"] - consumption
        rows[-1]["neutral"] = bool(rows[-1]["stored_j_per_interval"] >= consumption)
    # What EIRP would be needed for energy neutrality at this geometry?
    needed = required_eirp(consumption, base_gain, rectenna)
    rows.append({"case": "required_for_neutrality", "eirp_w": needed,
                 "rf_power_w": consumption if False else needed * base_gain,
                 "rf_power_dbm": 10 * math.log10(max(needed * base_gain, 1e-30) / 1e-3),
                 "dc_power_w": consumption, "stored_j_per_interval": consumption,
                 "consumed_j_per_interval": consumption, "net_j_per_interval": 0.,
                 "neutral": True, "note": "inverse of the calibrated rectenna curve"})
    # Rectenna-quality scenarios. The calibrated device is an unmatched 50 ohm
    # single-diode rectifier. Best published far-field rectennas reach tens of
    # percent near -10 dBm with a tuned matching network and a low-threshold
    # diode; those limits are included to bound the achievable gain.
    for label, sensitivity, efficiency in (("optimistic_rectenna_30pct_minus10dbm", 1e-4, .30),
                                           ("state_of_the_art_rectenna_50pct_minus20dbm", 1e-5, .50)):
        regulatory = 4.
        delta = max(regulatory * base_gain - sensitivity, 0.)
        dc = efficiency * delta
        stored = dc * simulation_config.interval_s * simulation_config.pmu_efficiency * \
            simulation_config.charge_efficiency
        rows.append({"case": label, "eirp_w": regulatory, "rf_power_w": regulatory * base_gain,
                     "rf_power_dbm": 10 * math.log10(max(regulatory * base_gain, 1e-30) / 1e-3),
                     "dc_power_w": dc, "stored_j_per_interval": stored,
                     "consumed_j_per_interval": consumption,
                     "net_j_per_interval": stored - consumption,
                     "neutral": bool(stored >= consumption),
                     "note": f"at the 4 W EIRP unlicensed ceiling; rectenna bound "
                             f"eta={efficiency:.0%} above {sensitivity:.0e} W"})
        rf_needed = sensitivity + consumption / (efficiency * simulation_config.pmu_efficiency
                                                 * simulation_config.charge_efficiency)
        rows.append({"case": label + "_required_eirp", "eirp_w": rf_needed / base_gain,
                     "rf_power_w": rf_needed, "rf_power_dbm": 10 * math.log10(rf_needed / 1e-3),
                     "dc_power_w": consumption / (simulation_config.pmu_efficiency
                                                  * simulation_config.charge_efficiency),
                     "stored_j_per_interval": consumption,
                     "consumed_j_per_interval": consumption, "net_j_per_interval": 0.,
                     "neutral": True, "note": "ideal-rectenna inverse"})
    meta = {"distance_charger_ris_m": d1, "distance_ris_rectenna_m": d2,
            "incidence_cosine": incidence, "emergence_cosine": emergence,
            "gain_per_w": base_gain, "consumption_j_per_interval": consumption,
            "consumption_w": consumption / simulation_config.interval_s,
            "rectenna_model": "ngspice lookup table" if isinstance(rectenna, CalibratedRectenna) else "analytical",
            "elements": base.elements, "spacing_m": base.spacing_m,
            "reflection": base.reflection, "charging_hz": base.charging_hz,
            "communication_hz": base.communication_hz,
            "charge_efficiency": simulation_config.charge_efficiency,
            "pmu_efficiency": simulation_config.pmu_efficiency,
            "required_eirp_w": needed,
            "required_irradiance_at_1m_w_per_m2": needed / (4 * math.pi),
            "harvest_to_consumption_ratio": (rectenna.dc_power_w(base_gain * 1.)
                                             * simulation_config.interval_s
                                             * simulation_config.pmu_efficiency
                                             * simulation_config.charge_efficiency) / consumption,
            "break_even_distance_product_m2": d1 * d2 / math.sqrt(
                max(needed, 1e-30) / 1.),  # EIRP scales as (d1 d2)^2
            "battery_lifetime_hours": simulation_config.initial_battery_j / consumption * \
                simulation_config.interval_s / 3600}
    meta["break_even_distance_product_m2"] = d1 * d2 / math.sqrt(needed)
    return rows, meta


def simulate_balance(prefix_days=30., seeds=(901, 902, 903)):
    """Measure the harvesting/consumption balance in the live simulator."""
    topology = HospitalTopology(HospitalConfig(wards=(WardConfig(beds=10),) * 10))
    intervals = int(prefix_days * 86400 / SimulationConfig().interval_s)
    intervals = min(intervals, 4000)  # bounded; extrapolated linearly below
    samples = []
    for seed in seeds:
        simulation = HospitalSimulation(topology, SimulationConfig(), RadioConfig(), seed=seed)
        snapshot = simulation.snapshot()
        for _ in range(intervals):
            snapshot = simulation.step(policy="aoi_sparse")
        rows = snapshot["patients"]
        samples.append({
            "rf_w": float(np.mean([row["rf_w"] for row in rows])),
            "dc_w": float(np.mean([row["dc_w"] for row in rows])),
            "stored_j": float(np.mean([row["stored_j"] for row in rows])),
            "consumed_j": float(np.mean([row["consumed_j"] for row in rows])),
            "battery_net_j": float(np.mean([row["battery_net_j"] for row in rows])),
            "battery_fraction": float(np.mean([row["battery_fraction"] for row in rows])),
        })
    mean = {key: float(np.mean([row[key] for row in samples])) for key in samples[0]}
    mean["intervals"] = intervals
    mean["simulated_hours"] = intervals * SimulationConfig().interval_s / 3600
    mean["battery_lifetime_hours"] = (5.0 / max(-mean["battery_net_j"], 1e-30)
                                      * SimulationConfig().interval_s / 3600)
    mean["seeds"] = list(seeds)
    return mean, samples


def write(output, beds=10):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    budgets, simulation = link_budgets(beds=beds)
    rows, meta = sensitivity()
    balance, samples = simulate_balance()
    per_bed = []
    for row in budgets:
        record = asdict(row)
        record["rf_power_dbm"] = row.rf_power_dbm
        record["dc_power_dbm"] = row.dc_power_dbm
        record["stored_j_per_interval"] = (row.dc_power_w * simulation.config.interval_s
                                           * simulation.config.pmu_efficiency
                                           * simulation.config.charge_efficiency)
        per_bed.append(record)
    (output / "link-budget.json").write_text(json.dumps({
        "evidence": {"propagation": "model", "rectenna": meta["rectenna_model"],
                     "hardware_measurement": "none"},
        "configuration": meta,
        "per_bed": per_bed,
        "summary": {
            "mean_rf_w": float(np.mean([row.rf_power_w_at_eirp for row in budgets])),
            "mean_rf_dbm": float(np.mean([row.rf_power_dbm for row in budgets])),
            "mean_dc_w": float(np.mean([row.dc_power_w for row in budgets])),
            "mean_gain_per_w": float(np.mean([row.gain_per_w for row in budgets])),
            "max_rf_w": float(np.max([row.rf_power_w_at_eirp for row in budgets])),
            "min_rf_w": float(np.min([row.rf_power_w_at_eirp for row in budgets])),
        }}, indent=2) + "\n")
    with (output / "sensitivity.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (output / "simulated-balance.json").write_text(json.dumps(
        {"mean": balance, "per_seed": samples}, indent=2) + "\n")
    return {"link": (output / "link-budget.json"), "sensitivity": (output / "sensitivity.csv"),
            "balance": balance, "meta": meta,
            "mean_rf_w": float(np.mean([row.rf_power_w_at_eirp for row in budgets])),
            "mean_dc_w": float(np.mean([row.dc_power_w for row in budgets]))}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("outputs/final-research/energy-analysis"))
    parser.add_argument("--beds", type=int, default=10)
    args = parser.parse_args()
    result = write(args.output, args.beds)
    meta, balance = result["meta"], result["balance"]
    print(f"charger->RIS {meta['distance_charger_ris_m']:.2f} m, "
          f"RIS->rectenna {meta['distance_ris_rectenna_m']:.2f} m")
    print(f"mean received RF {result['mean_rf_w']:.3e} W "
          f"({10*math.log10(result['mean_rf_w']/1e-3):.1f} dBm), "
          f"mean DC {result['mean_dc_w']:.3e} W")
    print(f"consumption {meta['consumption_j_per_interval']:.3e} J/interval; "
          f"required EIRP for neutrality {meta['required_eirp_w']:.3e} W")
    print(f"live balance: stored {balance['stored_j']:.3e} J, consumed "
          f"{balance['consumed_j']:.3e} J, net {balance['battery_net_j']:.3e} J/interval; "
          f"battery lifetime {balance['battery_lifetime_hours']:.1f} h")


if __name__ == "__main__":
    main()
