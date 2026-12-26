"""Receiver-sensitivity (preamble-detection floor) model in the Python simulator."""
from dataclasses import replace

import numpy as np
import pytest

from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import SimulationConfig, WardAction

CONFIG = "configs/hospital_v2_selected.json"


def _run(settings, code, steps=200, seed=95602):
    sim = settings.simulation(seed)
    rows = []
    for _ in range(steps):
        snap = sim.step(actions={w.id: WardAction(code=code) for w in sim.topology.wards})
        rows.append(snap)
    return sim, rows


def test_default_has_no_floor_and_is_unchanged():
    assert SimulationConfig().rx_sensitivity_dbm is None
    base = HospitalSettings.load(CONFIG)
    explicit = replace(base, network=replace(base.network, rx_sensitivity_dbm=None))
    a = [s["patients"] for s in _run(base, 7, 40)[1]]
    b = [s["patients"] for s in _run(explicit, 7, 40)[1]]
    assert a == b


def test_invalid_sensitivity_rejected():
    with pytest.raises(ValueError):
        SimulationConfig(rx_sensitivity_dbm=float("nan"))
    with pytest.raises(ValueError):
        SimulationConfig(rx_sensitivity_dbm=-82., rx_sensitivity_margin_db=-1.)


def test_floor_blocks_undetectable_frames_and_association():
    base = HospitalSettings.load(CONFIG)
    floored = replace(base, network=replace(base.network, rx_sensitivity_dbm=-82.))
    sim, rows = _run(floored, 7, 200)
    floor_w = 1e-3 * 10 ** (-82. / 10)
    for snap in rows:
        for r in snap["patients"]:
            if r.get("ap") is None or "received_signal_w" not in r:
                continue
            if r["received_signal_w"] < floor_w:
                assert r["packet_success_probability"] == 0.
    # Patient 45 (ward 5): AP-1 static gain -87.8 dB, AP-2 -102.9 dB (undetectable).
    # Load balancing must not park it on AP-2.
    on_ap2 = sum(1 for snap in rows for r in snap["patients"] if r["id"] == 45 and r["ap"] == 2)
    assert on_ap2 < len(rows) * .1


def test_floor_makes_ris_code_6_distinguishable_from_7_for_icu():
    base = HospitalSettings.load(CONFIG)
    floored = replace(base, network=replace(base.network, rx_sensitivity_dbm=-82.))

    def icu_peak(settings, code):
        _, rows = _run(settings, code, 600)
        return {pid: max(r["aoi_s"] for s in rows for r in s["patients"] if r["id"] == pid) for pid in (101, 102, 109)}

    old6, old7 = icu_peak(base, 6), icu_peak(base, 7)
    new6, new7 = icu_peak(floored, 6), icu_peak(floored, 7)
    # Historical model: codes indistinguishable for the weakest ICU beds.
    assert max(old6.values()) <= .4 and max(old7.values()) <= .4
    # Corrected model: code 6 (worst-path gain -96.1 dB) starves weak ICU beds; code 7 does not.
    assert max(new6.values()) > 2 * max(new7.values())
