"""Execution parity, step 1: every learned action value sent to ns-3 equals an
independent recomputation from the Python training simulator's own functions.

The persistent runner is driven by a deterministic stand-in policy with every
action field active. Each control message is captured and, for the same
controller state, recomputed here from Python references only:
``HospitalSimulation._controls`` (active APs), ``HospitalSimulation._allocate``
(rate budgets), and ``sampling_controls`` (sampling periods). Remaining
semantic differences (admission drop vs Python queueing, DCF access vs the
Python channel score) are quantified separately, not asserted away here.
"""
import json
import math

import numpy as np
import pytest

from hospital_ns3 import persistent_hospital
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import HospitalSimulation, WardAction, sampling_controls

from _action_fixture import BINARY, make_config, run

FIELDS = dict(rate_fraction=.3, patient_weights={1: 2.5, 2: .35, 3: 1., 4: 2.5, 5: .35, 6: 1.},
              ap_limit=1, max_packets=1.)
SAMPLING_SCALE = 1.  # fixed by the shared stand-in policy
FLAGS = ["--mahdrl-rate-allocation", "on", "--mahdrl-ap-activation", "on",
         "--sampling-profile", "priority-config"]


def expected_caps(controller, net, ward, control_interval_s):
    pids = [bed.id for bed in ward.beds]
    rate_caps = np.full(len(pids), float(net.max_patient_rate_bps))
    rate_caps = np.minimum(rate_caps, max(.05, FIELDS["max_packets"]) * net.packet_bits / net.interval_s)
    scores = np.array([float(np.clip(FIELDS["patient_weights"].get(pid, 1.), .1, 10.)) for pid in pids])
    aps = [controller.parity_ap_of.get(pid) for pid in pids]
    for ap in sorted({a for a in aps if a is not None}):
        mask = np.array([a == ap for a in aps])
        rate_caps[mask] = HospitalSimulation._allocate(scores[mask], rate_caps[mask], net.ap_rate_bps,
                                                       net.min_patient_rate_bps)
    rates = HospitalSimulation._allocate(scores, rate_caps, net.ward_rate_bps * FIELDS["rate_fraction"],
                                         net.min_patient_rate_bps)
    return {str(pid): max(1, math.ceil(float(r) * control_interval_s / net.packet_bits - 1e-9))
            for pid, r in zip(pids, rates)}


@pytest.mark.skipif(not BINARY.is_file(), reason="ns-3 executable not built")
def test_sent_action_values_match_python_reference(tmp_path, monkeypatch):
    config = make_config(tmp_path, beds=6, aps=2)
    settings = HospitalSettings.load(config)
    net = settings.network
    captured = []
    original_mahdrl = persistent_hospital.HospitalController.mahdrl
    original_action = persistent_hospital.HospitalController.action

    def mahdrl(self, rows, deltas, dt):
        # Record the association state the decision is based on (input to _allocate).
        self.parity_ap_of = {pid: rows.get(pid, {}).get("ap_id") for pid in self.sim.patients}
        self.parity_decided = True
        return original_mahdrl(self, rows, deltas, dt)

    def action(self):
        message = original_action(self)
        if getattr(self, "parity_decided", False):
            captured.append((self, json.loads(json.dumps(message)), dict(self.parity_ap_of),
                             self.ap_activation_overrides))
        return message

    monkeypatch.setattr(persistent_hospital.HospitalController, "mahdrl", mahdrl)
    monkeypatch.setattr(persistent_hospital.HospitalController, "action", action)
    result, final, rows = run(tmp_path, monkeypatch, "parity", config, FLAGS, duration=8., **FIELDS)
    assert len(captured) >= 6
    ward = settings.simulation(48201).topology.wards[0]
    reference = settings.simulation(48201)
    active = set(reference._controls(reference.topology.wards[0], WardAction(code=0, ap_limit=1))[1])
    compared = 0
    for controller, message, ap_of, overrides in captured:
        controller.parity_ap_of = ap_of
        # 1. Per-patient admission budgets.
        assert message["patient_packet_caps"] == expected_caps(controller, net, ward, 1.)
        # 2. Active APs (no safety override in this layout).
        assert overrides == 0
        enabled = {int(key.split(":")[1]) for key, value in message["hospital_ap_enabled"].items() if value}
        assert enabled == active
        # 3. Sampling periods per patient.
        for pid, period in message["patient_sampling_intervals_s"].items():
            priority = controller.sim.patients[int(pid)].priority
            assert period == pytest.approx(sampling_controls(net, priority, SAMPLING_SCALE)["interval_s"])
        compared += 1
    assert compared == len(captured)
    # The applied values took effect in ns-3: caps reported back and all stations on the active AP.
    assert all(r["packet_cap"] >= 1 for r in final.values())
    assert all(r["ap_id"] in active for r in final.values())
