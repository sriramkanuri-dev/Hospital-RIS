"""Spec: learned patient_weights reach persistent ns-3 as weighted admission budgets.

Python (wardrl.hospital.sim): weights (clipped 0.1-10) multiply each patient's
score in HospitalSimulation._allocate under the ward budget. The persistent
runner uses the same allocator and converts the allocated rate into a packet
budget per controller interval (`--mahdrl-rate-allocation on`).
"""
import math

import numpy as np
import pytest

from hospital_ns3 import persistent_hospital
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import HospitalSimulation, WardAction
from wardrl.hospital.topology import HospitalTopology

from _action_fixture import BASE_CONFIG, BINARY, make_config, run


def setup(config=BASE_CONFIG):
    settings = HospitalSettings.load(config)
    return settings.network, HospitalTopology(settings.topology).wards


def caps(action, ap_of=None, interval=1.):
    net, wards = setup()
    ap_of = ap_of if ap_of is not None else {bed.id: 1 for w in wards for bed in w.beds}
    return persistent_hospital.persistent_rate_allocation_caps(
        {w.id: action for w in wards}, wards, ap_of, network=net, control_interval_s=interval,
        python_step_s=net.interval_s)


def test_weights_follow_the_python_allocator_under_a_binding_budget():
    net, wards = setup()
    a, b = sorted(bed.id for bed in wards[0].beds)
    fraction = 2 * net.min_patient_rate_bps / net.ward_rate_bps * 1.5   # budget binds
    got = caps(WardAction(rate_fraction=fraction, patient_weights={a: 10., b: .1}))
    rates = HospitalSimulation._allocate(np.array([10., .1]), np.full(2, net.max_patient_rate_bps),
                                         net.ap_rate_bps, net.min_patient_rate_bps)
    rates = HospitalSimulation._allocate(np.array([10., .1]), rates, net.ward_rate_bps * fraction,
                                         net.min_patient_rate_bps)
    assert got == {a: max(1, math.ceil(rates[0] / net.packet_bits - 1e-9)),
                   b: max(1, math.ceil(rates[1] / net.packet_bits - 1e-9))}
    assert got[a] > got[b] >= 1


def test_weights_are_clipped_and_default_to_one():
    net, wards = setup()
    a, b = sorted(bed.id for bed in wards[0].beds)
    fraction = 2 * net.min_patient_rate_bps / net.ward_rate_bps * 1.5
    assert caps(WardAction(rate_fraction=fraction, patient_weights={a: 1e6, b: 1e-6})) == \
        caps(WardAction(rate_fraction=fraction, patient_weights={a: 10., b: .1}))
    equal = caps(WardAction(rate_fraction=fraction, patient_weights=None))
    assert equal[a] == equal[b]


@pytest.mark.skipif(not BINARY.is_file(), reason="ns-3 executable not built")
def test_weighted_patient_is_admitted_more_in_ns3(tmp_path, monkeypatch):
    config = make_config(tmp_path)
    net, wards = setup(config)
    a, b = sorted(bed.id for bed in wards[0].beds)
    # Ward budget 1.5x the two guaranteed minimum rates (about 12 packets/s) shared by
    # two patients each offering 20 samples/s, so the weighted remainder binds.
    fraction = 2 * net.min_patient_rate_bps / net.ward_rate_bps * 1.5
    result, final, _ = run(tmp_path, monkeypatch, "weighted", config, ["--mahdrl-rate-allocation", "on"],
                           interval=.05, rate_fraction=fraction, patient_weights={a: 10., b: .1})
    assert result["mahdrl_rate_allocation"] == "on"
    assert final[a]["generated_total"] == final[b]["generated_total"] > 0
    assert final[a]["packet_cap"] > final[b]["packet_cap"] >= 1
    assert final[a]["packet_cap_drops_total"] < final[b]["packet_cap_drops_total"]
    assert final[a]["received_total"] > final[b]["received_total"] > 0   # floor: no starvation
