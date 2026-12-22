"""Fractional service must queue samples rather than rounding up admissions."""
import csv
import json
import os
from pathlib import Path
import pytest
from hospital_ns3.ns3_adapter import run_channel_plan
from wardrl.hospital.settings import HospitalSettings
from _action_fixture import BASE_CONFIG, BINARY
from hospital_ns3.persistent_hospital import persistent_rate_allocation_caps
from wardrl.hospital.sim import WardAction


def test_service_allocator_zero_fraction_and_idle_patients():
    settings = HospitalSettings.load(BASE_CONFIG)
    sim = settings.simulation(48201)
    wards = sim.topology.wards
    ids = sorted(sim.patients)
    common = dict(network=settings.network, control_interval_s=.05,
                  python_step_s=.05, return_rates=True)
    zero = persistent_rate_allocation_caps({wards[0].id: WardAction(rate_fraction=0.)},
        wards, {pid: 1 for pid in ids}, **common)
    assert set(zero.values()) == {0.}
    demand = persistent_rate_allocation_caps({wards[0].id: WardAction(rate_fraction=.01)},
        wards, {pid: 1 for pid in ids}, queued_patients={ids[0]}, **common)
    assert demand[ids[0]] == pytest.approx(settings.network.ward_rate_bps * .01)
    assert demand[ids[1]] == 0.


@pytest.mark.parametrize("rate", [0., 512., 2048.])
def test_fractional_service_keeps_queue_and_obeys_zero_budget(tmp_path, rate):
    binary = Path(os.environ.get("HOSPITAL_SERVICE_BINARY", str(BINARY)))
    if not binary.is_file():
        pytest.skip("build ns-3 first")
    settings = HospitalSettings.load(BASE_CONFIG)
    patients = settings.simulation(48201).patients
    seen = []
    action = {"patient_service_bps": {str(pid): rate for pid in patients},
              "patient_service_queue_limits": {str(pid): 6 for pid in patients}}
    artifact = Path(os.environ.get("HOSPITAL_SERVICE_ARTIFACT_DIR", str(tmp_path))) / str(int(rate))
    artifact.mkdir(parents=True, exist_ok=True)
    result = run_channel_plan("service", 1, "reflected", -1, "pi4", 48201, 6., .05, False,
        binary, settings, packet_event_dir=artifact / "events", stagger_fraction=0.,
        control_callback=lambda state, _c: seen.append(state) or action,
        control_interval=.05, server_arp_prefill=True)
    (artifact / "result.json").write_text(json.dumps(result, indent=2))
    (artifact / "ticks.json").write_text(json.dumps(seen, indent=2))
    events = [r for path in (artifact / "events").glob("*.csv")
              for r in csv.DictReader(path.open(newline=""))]
    late = [r for r in events if r["event"] == "received" and float(r["server_receive_s"]) > 2.]
    if rate == 0.:
        assert not late, "zero service must not transmit newer samples after startup"
    else:
        assert late
        # Per-patient credit cannot create more than one packet per 1024 bits;
        # allow one startup packet and a boundary packet per stream.
        assert result["received"] <= len(patients) * (int(6 * rate / 1024) + 2)
    final = result["per_channel"][0]["per_patient_radio"]
    # Python's credit recurrence, on the same 50 ms grid. First controller
    # message is at 1.05 s; as in Python's step, that interval's credit is
    # spent at once, so service decides at 1.05..6.95 s (119 decisions;
    # before the 2026-12-20 phase fix it started one quantum late at 1.10 s).
    # The single sample per stream at 1.00 s predates controlled service.
    credit, serviced = 0., 0
    for _ in range(119):
        credit = min(1023., credit) + rate * .05
        if rate > 0 and credit >= 1024:
            credit -= 1024
            serviced += 1
    assert all(r["application_submitted"] == 1 + serviced for r in final)
    assert all(r["service_bps"] == rate for r in final)
    assert all(0 < r["application_pending_packets"] <= 6 for r in final)
    assert all(r["service_queue_dropped"] > 0 for r in final)
    assert all(r["packet_cap_drops"] == 0 for r in final)
    # A valid newest-first delivery supersedes older queued samples (Python
    # discards them); overflow drops and superseded samples are counted apart.
    assert all(r["generated"] == r["received"] + r["application_pending_packets"] +
               r["service_queue_dropped"] + r["service_superseded"] for r in final)
