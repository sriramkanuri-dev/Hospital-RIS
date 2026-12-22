#!/usr/bin/env python3
"""Event-level adaptive-sampling parity: Python simulator vs persistent ns-3 (one ward, two beds).

Same seed, priorities fixed, identical scripted actions (no controller changes), clean links so
every packet is delivered (controlled delivery outcome). Compares the generation timestamps
of every packet. Usage: verify_adaptive_parity.py BINARY OUT.json [DURATION]"""
import csv, json, sys, tempfile
from dataclasses import replace
from pathlib import Path
ROOT = Path('/home/ideapad/Documents/CNNP/PROJECT'); NS3 = ROOT / 'NS-3 Simulation'
sys.path.insert(0, str(NS3 / 'src'))
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import sampling_controls
from hospital_ns3.ns3_adapter import run_channel_plan

binary, out = Path(sys.argv[1]), Path(sys.argv[2]); DURATION = float(sys.argv[3]) if len(sys.argv) > 3 else 6.
SEED, STEP = 95606, .05
settings = HospitalSettings.load(NS3 / 'config/dynamic-test/one-ward-two-beds.json')
settings = replace(settings, network=replace(settings.network, adaptive_sampling=True, adaptive_backpressure=True,
                                             priority_change_probability=0.))
sim = settings.simulation(SEED)
py = {pid: [] for pid in sim.patients}; prev = {pid: 0 for pid in sim.patients}; py_rx = {pid: [] for pid in sim.patients}
last_gen = {pid: None for pid in sim.patients}
for _ in range(round(DURATION / STEP)):
    now = sim.time_s
    sim.step(policy='aoi')
    for pid, p in sim.patients.items():
        if p.offered > prev[pid]:
            py[pid].append(round(now, 9)); prev[pid] = p.offered
        if p.has_delivery and p.latest_generation_s != last_gen[pid]:
            last_gen[pid] = p.latest_generation_s; py_rx[pid].append(round(p.latest_generation_s, 9))
controls = {pid: sampling_controls(settings.network, sim.patients[pid].priority, 1.) for pid in sim.patients}
action = {'patient_sampling_intervals_s': {str(p): c['interval_s'] for p, c in controls.items()},
          'patient_sampling_thresholds_s': {str(p): c['threshold_s'] for p, c in controls.items()},
          'patient_sampling_cooldowns_s': {str(p): c['cooldown_s'] for p, c in controls.items()}}
with tempfile.TemporaryDirectory(prefix='adaptive-parity-') as tmp:
    ev = Path(tmp) / 'events'
    payload = run_channel_plan('parity', 1, 'reflected', -1, 'pi4', SEED, DURATION, STEP, False, binary, settings,
                               packet_event_dir=ev, stagger_fraction=0., association_mode='balanced',
                               patient_sampling_intervals={p: c['interval_s'] for p, c in controls.items()},
                               control_callback=lambda _s, _c: action, control_interval=.05)
    ns = {pid: [] for pid in sim.patients}; lost = 0
    for f in ev.glob('*.csv'):
        for row in csv.DictReader(f.open(newline='')):
            if row['event'] == 'generated':
                ns[int(row['patient_id'])].append(round(float(row['generation_s']) - 1., 9))
received = payload['received']; generated = payload['generated']
res = {'binary': str(binary), 'seed': SEED, 'duration_s': DURATION, 'controls': {str(k): v for k, v in controls.items()},
       'python_generation_times_s': {str(k): v for k, v in py.items()},
       'ns3_generation_times_s': {str(k): sorted(v) for k, v in ns.items()},
       'counts': {'python': {str(k): len(v) for k, v in py.items()}, 'ns3': {str(k): len(v) for k, v in ns.items()}},
       'ns3_generated': generated, 'ns3_received': received,
       'exact_per_patient': {str(k): py[k] == sorted(ns[k]) for k in py}}
res['all_exact'] = all(res['exact_per_patient'].values())
out.parent.mkdir(parents=True, exist_ok=True); out.write_text(json.dumps(res, indent=1))
print(json.dumps({k: res[k] for k in ('counts', 'ns3_generated', 'ns3_received', 'exact_per_patient', 'all_exact', 'controls')}, indent=1))
for k in py:
    print(k, 'py', py[k][:14]); print(k, 'ns', sorted(ns[k])[:14])
