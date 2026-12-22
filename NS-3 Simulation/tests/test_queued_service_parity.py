"""Event-level parity of the opt-in ns-3 queued service with wardrl.hospital.sim.

Deterministic fixture: one ward, two beds, seed 48201, one sample per patient every
50 ms, 1024-bit packets, queue limit 6, 2048 bit/s per patient, clean reflected link
(RIS coverage code, every Python attempt succeeds and ns-3 has no MAC final failure).
Python reference semantics (``HospitalSimulation._step_ward``):
  * in each 50 ms step, sampling happens first, then credit ``min(bits-1, c) + r*dt``
    is spent in that same step;
  * the newest queued sample (``queue[-1]``) is attempted; a success discards all
    older queued samples.
ns-3 legitimately differs in MAC/PHY timing (802.11 airtime, contention, retries) and
in the start-up sample at t=0, sent before the first controller message enables the
service. Those are excluded; application queue/credit semantics are not.

Set ``HOSPITAL_SERVICE_BINARY`` to test another executable (used to show the tests
fail before the 2026-12-20 parity fix). ``HOSPITAL_SERVICE_PARITY_ARTIFACT_DIR``
retains the raw traces.
"""
import csv
import json
import math
import os
from dataclasses import replace
from pathlib import Path

import pytest

from wardrl.hospital.radio import WardRadio
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import WardAction
from hospital_ns3.ns3_adapter import run_channel_plan
from _action_fixture import BASE_CONFIG, BINARY

SEED, RATE, SAMPLE_S, STEP_S, DURATION, START = 48201, 2048., .05, .05, 6., 1.
LATE_MARGIN_S = .01  # far above one 1024-bit frame airtime, far below one step


def settings():
    s = HospitalSettings.load(BASE_CONFIG)
    return replace(s, network=replace(s.network, adaptive_sampling=False, adaptive_backpressure=False,
        adaptive_stale_replacement=False, priority_change_probability=0.,
        sampling_intervals_s=(SAMPLE_S,) * 3, queue_limit=6, packet_bits=1024))


def step_of(t):
    return math.floor(round(t / STEP_S, 6))


@pytest.fixture(scope="module")
def ns3_trace(tmp_path_factory):
    binary = Path(os.environ.get("HOSPITAL_SERVICE_BINARY", str(BINARY)))
    if not binary.is_file():
        pytest.skip("build ns-3 first")
    s = settings()
    patients = s.simulation(SEED).patients
    action = {"patient_service_bps": {str(p): RATE for p in patients},
              "patient_service_queue_limits": {str(p): 6 for p in patients}}
    root = Path(os.environ.get("HOSPITAL_SERVICE_PARITY_ARTIFACT_DIR", str(tmp_path_factory.mktemp("svc"))))
    root.mkdir(parents=True, exist_ok=True)
    ticks = []
    result = run_channel_plan("service", 1, "reflected", -1, "pi4", SEED, DURATION, SAMPLE_S, False,
        binary, s, packet_event_dir=root / "events", stagger_fraction=0.,
        control_callback=lambda st, _c: ticks.append(st) or action,
        control_interval=STEP_S, server_arp_prefill=True)
    (root / "result.json").write_text(json.dumps(result, indent=1))
    (root / "ticks.json").write_text(json.dumps(ticks))
    events = [r for p in sorted((root / "events").glob("*.csv")) for r in csv.DictReader(p.open(newline=""))]
    rel = lambda x: round(float(x) - START, 9)
    gen = {int(p): sorted(rel(r["generation_s"]) for r in events
                          if r["event"] == "generated" and int(r["patient_id"]) == p) for p in patients}
    rx = {int(p): sorted((rel(r["server_receive_s"]), rel(r["generation_s"])) for r in events
                         if r["event"] == "received" and int(r["patient_id"]) == p
                         and rel(r["generation_s"]) > 0.) for p in patients}  # exclude start-up sample
    final = {int(r["patient_id"]): r for r in result["per_channel"][0]["per_patient_radio"]}
    return dict(gen=gen, rx=rx, final=final, result=result)


@pytest.fixture(scope="module")
def python_trace():
    s = settings()
    sim = s.simulation(SEED)
    ward = sim.topology.wards[0]
    code = WardRadio(ward, s.radio).coverage_code("reflected")  # the code ns-3 uses for code=-1
    rx = {pid: [] for pid in sim.patients}
    failures = 0
    for _ in range(round(DURATION / STEP_S)):
        fraction = 0. if sim.time_s < STEP_S - 1e-9 else 2 * RATE / s.network.ward_rate_bps
        sim.events.clear()
        sim.step("aoi", {ward.id: WardAction(code=code, rate_fraction=fraction)})
        for e in sim.events:
            if e["kind"] == "packet":
                failures += not e["delivered"]
                if e["delivered"]:
                    rx[e["bed"]].append((round(e["time_s"], 9), round(e["generation_s"], 9)))
    return dict(rx=rx, failures=failures,
                final={pid: dict(offered=p.offered, received=p.received, discarded=p.discarded,
                                 queued=len(p.queue)) for pid, p in sim.patients.items()})


def test_fixture_is_a_clean_link(ns3_trace, python_trace):
    assert python_trace["failures"] == 0
    assert all(int(r["mac_final_failed"]) == 0 for r in ns3_trace["final"].values())


def test_service_sends_newest_pending_sample_and_supersedes_older(ns3_trace):
    """Fix 1: newest-first service; a valid delivery supersedes older queued samples."""
    for pid, deliveries in ns3_trace["rx"].items():
        assert deliveries
        for receive, generation in deliveries:
            newer = [g for g in ns3_trace["gen"][pid] if generation < g < receive - LATE_MARGIN_S]
            assert not newer, (pid, generation, receive, newer)
        f = ns3_trace["final"][pid]
        assert int(f["generated"]) == (int(f["received"]) + int(f["application_pending_packets"])
                                      + int(f["service_queue_dropped"]) + int(f["service_superseded"]))


def test_service_decision_phase_matches_python_step(ns3_trace, python_trace):
    """Fix 2: credit for [t, t+dt) is spent in that step, as in Python, not one step later."""
    for pid in ns3_trace["rx"]:
        assert [step_of(t) for t, _ in ns3_trace["rx"][pid]] == [step_of(t) for t, _ in python_trace["rx"][pid]]


def test_same_time_sample_is_served_by_that_service_decision(ns3_trace):
    """Fix 3: a sample generated at a decision instant is queued before that decision."""
    for pid, deliveries in ns3_trace["rx"].items():
        for receive, generation in deliveries:
            assert generation == pytest.approx(step_of(receive) * STEP_S, abs=1e-9), (pid, generation, receive)


def test_paired_queue_service_matches_python(ns3_trace, python_trace):
    """Combined event-level comparison; only the documented start-up sample differs."""
    for pid, py in python_trace["final"].items():
        f = ns3_trace["final"][pid]
        assert [g for _, g in ns3_trace["rx"][pid]] == [g for _, g in python_trace["rx"][pid]]
        assert int(f["generated"]) == py["offered"]
        assert int(f["received"]) == py["received"] + 1  # ns-3 start-up sample before service
        assert (int(f["service_queue_dropped"]) + int(f["service_superseded"])) == py["discarded"] - 1
        assert int(f["application_pending_packets"]) == py["queued"]
