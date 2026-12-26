"""Spec: learned AP activation (ap_limit, ICU standby rule) in persistent ns-3.

The active set is computed with the Python simulator's own `_controls` rule.
Deactivated APs are powered off in ns-3 through `hospital_ap_enabled`; their
stations move through the AID-releasing disassociation path and keep
delivering afterwards.
"""
import pytest

from hospital_ns3 import persistent_hospital
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import WardAction

from _action_fixture import BINARY, make_config, run

ICU_CONFIG = persistent_hospital.ROOT / "config/hospital_v2_selected.json"


def test_active_set_matches_python_controls_including_icu_standby():
    settings = HospitalSettings.load(ICU_CONFIG)
    sim = settings.simulation(3)
    icu = next(w for w in sim.topology.wards if w.config.kind == "icu")
    general = next(w for w in sim.topology.wards if w.config.kind != "icu" and len(w.access_points) >= 2)
    for ward in (icu, general):
        for limit in (None, 1, 2, len(ward.access_points)):
            action = WardAction(code=0, ap_limit=limit)
            assert persistent_hospital.persistent_active_aps(sim, ward, action) == \
                tuple(sim._controls(ward, action)[1])
    assert 3 not in persistent_hospital.persistent_active_aps(sim, icu, WardAction(code=0))
    assert len(persistent_hospital.persistent_active_aps(sim, general, WardAction(code=0, ap_limit=1))) == 1


def late_delivery(rows, start=6.):
    late = {}
    for r in rows:
        if r["time_s"] >= start:
            late[r["patient_id"]] = late.get(r["patient_id"], 0) + r["received_delta"]
    return late


@pytest.mark.skipif(not BINARY.is_file(), reason="ns-3 executable not built")
def test_ap_limit_powers_off_ap_and_moved_stations_keep_delivering(tmp_path, monkeypatch):
    config = make_config(tmp_path, beds=6, aps=2)
    result, final, rows = run(tmp_path, monkeypatch, "limit", config, ["--mahdrl-ap-activation", "on"],
                              duration=10., ap_limit=1)
    assert result["mahdrl_ap_activation"] == "on" and result["ap_activation_safety_overrides"] == 0
    sim = HospitalSettings.load(config).simulation(48201)
    (active,) = persistent_hospital.persistent_active_aps(sim, sim.topology.wards[0], WardAction(code=0, ap_limit=1))
    assert all(r["ap_id"] == active for r in final.values())
    moved = [pid for pid, r in final.items() if r["deassoc_events"] >= 1]
    assert moved and all(final[pid]["assoc_events"] >= 2 for pid in moved)   # real re-association
    late = late_delivery(rows)
    assert len(late) == 6 and all(value > 0 for value in late.values())


@pytest.mark.skipif(not BINARY.is_file(), reason="ns-3 executable not built")
def test_safety_guard_keeps_an_ap_on_instead_of_stranding_a_patient(tmp_path, monkeypatch):
    # In this layout no single AP has a feasible uplink to all four beds.
    config = make_config(tmp_path, beds=4, aps=2)
    result, final, rows = run(tmp_path, monkeypatch, "guard", config, ["--mahdrl-ap-activation", "on"],
                              duration=10., ap_limit=1)
    assert result["ap_activation_safety_overrides"] > 0
    assert all(r["ap_id"] is not None for r in final.values())
    late = late_delivery(rows)
    assert len(late) == 4 and all(value > 0 for value in late.values())
