"""Specification: WardAction.max_packets in the persistent hospital runner.

Supervisor-written acceptance test for task ``ns3-persistent-packet-caps``.
Python semantics (wardrl.hospital.sim): a patient may send at most
``max(0.05, max_packets)`` packets per Python step of ``network.interval_s``.
The persistent ns-3 runner applies caps per controller interval, so the cap
sent to ns-3 is ``ceil(max(0.05, max_packets) * control_interval_s /
python_step_s)`` packets (at least 1). Caps are opt-in
(``--mahdrl-packet-caps on``) so historical runs reproduce unchanged.
"""
import json
from pathlib import Path

import pytest

from hospital_ns3 import closed_loop, persistent_hospital
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import WardAction
from wardrl.hospital.topology import HospitalTopology

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/dynamic-test/one-ward-two-beds.json"
BINARY = ROOT / "build/hospital-ns3"


def wards():
    return HospitalTopology(HospitalSettings.load(CONFIG).topology).wards


def ids(ws):
    return sorted(bed.id for ward in ws for bed in ward.beds)


def caps(max_packets, control_interval_s, python_step_s):
    ws = wards()
    return persistent_hospital.persistent_packet_caps(
        {ward.id: WardAction(code=0, max_packets=max_packets) for ward in ws}, ws,
        control_interval_s=control_interval_s, python_step_s=python_step_s)


def test_cap_is_scaled_from_python_step_to_controller_interval():
    pids = ids(wards())
    assert caps(1., 1., .25) == {pid: 4 for pid in pids}
    assert caps(2., .5, .25) == {pid: 4 for pid in pids}
    assert caps(.25, 1., .25) == {pid: 1 for pid in pids}
    assert caps(1.1, 1., .25) == {pid: 5 for pid in pids}   # ceil, never under-admits
    # Python floors the cap at 0.05 packets/step and ns-3 needs >= 1 packet/interval.
    assert caps(0., 1., .25) == {pid: 1 for pid in pids}
    assert all(isinstance(value, int) for value in caps(1., 1., .25).values())


def test_missing_cap_means_uncapped_and_invalid_intervals_are_rejected():
    assert caps(None, 1., .25) == {}
    with pytest.raises(ValueError):
        caps(1., 0., .25)
    with pytest.raises(ValueError):
        caps(1., 1., 0.)


class FakePolicy:
    """Deterministic stand-in for the frozen policy: fixed actions, no weights."""

    def __init__(self, max_packets):
        self.max_packets = max_packets

    def decision(self, observations, greedy=True):
        return ({ward_id: WardAction(code=0, charging_fraction=.6, sampling_scale=1.,
                                     max_packets=self.max_packets)
                 for ward_id, *_rest in observations}, None, None, None, None)


def run(tmp_path, monkeypatch, label, flag, max_packets=0.):
    monkeypatch.setattr(closed_loop, "load_checkpoint", lambda path: FakePolicy(max_packets))
    checkpoint = tmp_path / "fake.pt"
    checkpoint.write_bytes(b"not a real checkpoint; loader is replaced")
    out = tmp_path / f"{label}.json"
    persistent_hospital.main(["--config", str(CONFIG), "--output", str(out), "--binary", str(BINARY),
                              "--seed", "48201", "--duration", "5", "--interval", ".25",
                              "--control-interval", "1", "--channels", "1", "--propagation", "reflected",
                              "--controller", "mahdrl", "--checkpoint", str(checkpoint),
                              "--tpc", "off", "--charger", "off", "--initial-battery-j", "50",
                              "--mahdrl-packet-caps", flag])
    rows = [json.loads(line) for line in out.with_suffix(".patients.jsonl").read_text().splitlines()]
    final = {}
    for row in rows:
        final[row["patient_id"]] = row
    return json.loads(out.read_text()), final


@pytest.mark.skipif(not BINARY.is_file(), reason="ns-3 executable not built")
def test_persistent_mahdrl_caps_change_admissions_only_when_enabled(tmp_path, monkeypatch):
    off_result, off = run(tmp_path, monkeypatch, "off", "off")
    on_result, on = run(tmp_path, monkeypatch, "on", "on")
    assert on_result.get("mahdrl_packet_caps") == "on" and off_result.get("mahdrl_packet_caps") == "off"
    assert sorted(off) == sorted(on) == ids(wards())
    # Offered load is identical; with max_packets=0 the cap is 1 packet per 1 s interval
    # (python step 0.05 s in this config) against 4 samples per second.
    assert sum(r["generated_total"] for r in on.values()) == sum(r["generated_total"] for r in off.values()) > 0
    assert all(r["packet_cap_drops_total"] == 0 for r in off.values())
    assert all(r["packet_cap"] == 0 for r in off.values())
    assert all(r["packet_cap_drops_total"] > 0 for r in on.values())
    assert all(r["packet_cap"] == 1 for r in on.values())
    assert sum(r["received_total"] for r in on.values()) < sum(r["received_total"] for r in off.values())
