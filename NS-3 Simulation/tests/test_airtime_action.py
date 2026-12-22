"""Spec: learned ward rate_fraction reaches persistent ns-3 as an admission budget.

This is application-level admission shaping with the Python budget
`ward_rate_bps * rate_fraction` (after per-AP `ap_rate_bps` sharing). It is not
802.11 MAC airtime control; ns-3 contention (DCF) still decides channel access.
"""
import pytest

from hospital_ns3 import persistent_hospital
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import WardAction
from wardrl.hospital.topology import HospitalTopology

from _action_fixture import BASE_CONFIG, BINARY, make_config, run


def caps(fraction, interval=1., ap_of=None, config=BASE_CONFIG):
    settings = HospitalSettings.load(config)
    net, wards = settings.network, HospitalTopology(settings.topology).wards
    ap_of = ap_of if ap_of is not None else {bed.id: 1 for w in wards for bed in w.beds}
    return net, persistent_hospital.persistent_rate_allocation_caps(
        {w.id: WardAction(rate_fraction=fraction) for w in wards}, wards, ap_of, network=net,
        control_interval_s=interval, python_step_s=net.interval_s)


def test_budget_scales_with_rate_fraction_and_interval():
    net, full = caps(1.)
    _, quarter = caps(.02)
    _, zero = caps(0.)
    assert sum(quarter.values()) < sum(full.values())
    assert set(zero.values()) == {1}          # starvation floor, never uncapped (0)
    _, longer = caps(.02, interval=2.)
    assert all(longer[pid] >= 2 * quarter[pid] - 1 for pid in quarter)
    # Never more than the ward budget plus one rounding packet per patient.
    assert sum(quarter.values()) <= net.ward_rate_bps * .02 / net.packet_bits + len(quarter)


def test_non_finite_fraction_means_zero_budget_like_python():
    _, nan = caps(float("nan"))
    assert set(nan.values()) == {1}


def test_invalid_intervals_are_rejected():
    with pytest.raises(ValueError):
        caps(1., interval=0.)


@pytest.mark.skipif(not BINARY.is_file(), reason="ns-3 executable not built")
def test_rate_fraction_changes_ns3_admissions_only_when_enabled(tmp_path, monkeypatch):
    config = make_config(tmp_path)
    off_result, off, _ = run(tmp_path, monkeypatch, "off", config, [], rate_fraction=0.)
    on_result, on, _ = run(tmp_path, monkeypatch, "on", config, ["--mahdrl-rate-allocation", "on"],
                           rate_fraction=0.)
    assert off_result["mahdrl_rate_allocation"] == "off"
    assert sum(r["generated_total"] for r in on.values()) == sum(r["generated_total"] for r in off.values())
    assert all(r["packet_cap_drops_total"] == 0 for r in off.values())
    assert all(r["packet_cap"] == 1 and r["packet_cap_drops_total"] > 0 for r in on.values())
    assert sum(r["received_total"] for r in on.values()) < sum(r["received_total"] for r in off.values())
