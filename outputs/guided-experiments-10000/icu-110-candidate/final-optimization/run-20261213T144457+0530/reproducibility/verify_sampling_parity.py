#!/usr/bin/env python3
"""Compare fixed per-priority generation timestamps in Python and persistent ns-3."""
from __future__ import annotations
import csv, json, tempfile
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
NS3 = ROOT / "NS-3 Simulation"
import sys
sys.path.insert(0, str(NS3 / "src"))
from wardrl.hospital.settings import HospitalSettings
from hospital_ns3.ns3_adapter import run_channel_plan

CONFIG = NS3 / "config/dynamic-test/one-ward-two-beds.json"
BINARY = NS3 / "build/hospital-ns3"
SEED, DURATION, STEP = 95606, 3.0, 0.05
settings = HospitalSettings.load(CONFIG)
settings = replace(settings, network=replace(settings.network,
    adaptive_sampling=False, adaptive_backpressure=False,
    priority_change_probability=0.0))
python_sim = settings.simulation(SEED)
python_events = {pid: [] for pid in python_sim.patients}
previous = {pid: 0 for pid in python_sim.patients}
for _ in range(round(DURATION / STEP)):
    now = python_sim.time_s
    python_sim.step(policy="aoi")
    for pid, patient in python_sim.patients.items():
        if patient.offered > previous[pid]:
            python_events[pid].append(round(now, 9))
            previous[pid] = patient.offered

intervals = {pid: settings.network.sampling_intervals_s[
    python_sim.patients[pid].priority] for pid in python_sim.patients}
with tempfile.TemporaryDirectory(prefix="hospital-parity-") as tmp:
    event_dir = Path(tmp) / "events"
    payload = run_channel_plan("parity", 1, "reflected", -1, "pi4", SEED,
        DURATION, STEP, False, BINARY, settings, packet_event_dir=event_dir,
        stagger_fraction=0., association_mode="balanced",
        patient_sampling_intervals=intervals,
        control_callback=lambda _state, _channel: {},
        control_interval=.5)
    # The adapter's internal event directory names the group by channel and run.
    ns3_events = {pid: [] for pid in python_sim.patients}
    for event_file in event_dir.glob("*.csv"):
        with event_file.open(newline="") as stream:
            for row in csv.DictReader(stream):
                if row.get("event") == "generated":
                    pid = int(row["patient_id"])
                    ns3_events[pid].append(round(float(row["generation_s"]) - 1.0, 9))

exact = {str(pid): python_events[pid] == ns3_events[pid] for pid in python_events}
result = {
    "seed": SEED, "duration_s": DURATION, "simulation_step_s": STEP,
    "packet_intervals_s": intervals,
    "python_generation_times_s": python_events,
    "ns3_generation_times_relative_to_epoch_s": ns3_events,
    "exact_per_patient_match": exact,
    "all_exact": all(exact.values()),
    "scope": "fixed priority-specific periodic workload; adaptive event triggers are separately state-dependent on packet deliveries and queues",
    "ns3_packet_result": {"generated": payload["generated"], "received": payload["received"],
                          "pdr": payload["pdr"]},
}
out = Path(__file__).resolve().parents[1] / "corrections/sampling-parity-periodic.json"
out.write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps({"all_exact": result["all_exact"], "counts": {
    "python": {str(k): len(v) for k,v in python_events.items()},
    "ns3": {str(k): len(v) for k,v in ns3_events.items()}}, "output": str(out)}, indent=2))
if not result["all_exact"]:
    raise SystemExit(1)
