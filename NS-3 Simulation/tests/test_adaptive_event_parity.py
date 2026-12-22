"""Event-level adaptive-sampling parity between wardrl.hospital.sim and persistent ns-3.

The oracle is the Python simulator's adaptive rule evaluated in exact rational
arithmetic on the 50 ms decision grid with every sample delivered before the
next decision (the controlled delivery outcome of a clean one-ward link):
  timer due            -> periodic sample, timer = t + interval
  AoI >= threshold and
  cooldown elapsed     -> adaptive sample, timer = t + cooldown
ns-3 must reproduce every generation timestamp. Before the 2026-12-13 fix the
ns-3 trigger was frozen at the previous send and fired at the cooldown rate.
"""
import csv
import json
import math
import os
import shutil
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
import tempfile

import pytest

from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import adaptive_sampling_decision, sampling_controls
from wardrl.hospital.learning import reward as shared_reward
from hospital_ns3.ns3_adapter import run_channel_plan
from hospital_ns3.persistent_hospital import ns3_reward_snapshot

ROOT = Path(__file__).resolve().parents[1]
BINARY = ROOT / 'build/hospital-ns3'
CONFIG = ROOT / 'config/dynamic-test/one-ward-two-beds.json'


def preserve_trace(label, events_dir, payload, paired=None):
    """Optionally retain test-generated raw evidence in the caller's run folder."""
    destination = os.environ.get('HOSPITAL_PARITY_ARTIFACT_DIR')
    if not destination:
        return
    target = Path(destination) / label
    target.mkdir(parents=True, exist_ok=True)
    for path in Path(events_dir).glob('*.csv'):
        shutil.copy2(path, target / path.name)
    summary = {key: payload.get(key) for key in (
        'generated', 'received', 'pdr', 'mean_aoi_s', 'mean_delay_s', 'goodput_bps',
        'mac_failed_data_attempts', 'mac_final_data_failures', 'test_injected_drops',
        'per_channel', 'patient_ap_association') if key in payload}
    (target / 'summary.json').write_text(json.dumps(
        {'evidence_kind': 'deterministic ns-3 test trace', 'summary': summary,
         'paired_python_trace': paired}, indent=2, sort_keys=True) + '\n')


def oracle(interval, cooldown, threshold, duration, quantum='0.05'):
    q = Fraction(quantum); interval, cooldown, threshold = (Fraction(str(x)) for x in (interval, cooldown, threshold))
    timer, last, latest, times = Fraction(0), Fraction(0), Fraction(0), []
    for k in range(int(Fraction(str(duration)) / q)):
        t = k * q
        sample, next_timer, _ = adaptive_sampling_decision(float(t), float(timer), float(latest),
            float(last), float(interval), float(cooldown), float(threshold), False, float(q))
        timer = Fraction(str(round(next_timer, 9)))
        if sample:
            last = latest = t
            times.append(round(float(t), 9))
    return times


def test_oracle_matches_documented_python_rule():
    # interval 0.35 s, cooldown 0.15 s, threshold 0.22 s: the AoI trigger fires 0.25 s
    # after each delivery and the cooldown timer 0.15 s later.
    assert oracle(.35, .15, .22, 1.) == [0., .25, .4, .65, .8]


def test_ns3_reward_adapter_preserves_training_reward_semantics():
    """Use a deterministic transition to lock reward field meanings.

    The PHY-derived interference estimate is deliberately kept separate; all
    application AoI/delivery/deadline/handover/energy terms enter the same shared
    reward implementation used by PPO.
    """
    settings = HospitalSettings.load(CONFIG)
    sim = settings.simulation(95605)
    pid = next(iter(sim.patients)); ward = next(w for w in sim.topology.wards
                                                if any(b.id == pid for b in w.beds))
    rows = {pid: {'age_s': .3, 'generated': 3, 'received': 2, 'data_mpdu_tx': 4,
                  'data_mpdu_retries': 1, 'handover_confirmations': 1,
                  'application_pending_packets': 1}}
    deltas = {pid: {'aoi_integral_s2': .01, 'sinr_samples': 1,
                    'sinr_sum_linear': 10., 'rx_signal_dbm_sum': -60.,
                    'generated': 1., 'received': 1.}}
    energy = {pid: {'battery_before_j': 5., 'battery_after_j': 4.99,
                    'energy_stored_j': 1e-5}}
    snapshot, debt = ns3_reward_snapshot(settings, sim, rows, deltas, energy,
        {(ward.id, ap): True for ap in ward.access_points}, {ward.id: .5},
        {pid: True}, {pid: 0.}, 1., .05)
    patient = snapshot['patients'][0]
    assert patient['attempted'] == 3.  # first MAC transmissions; retries are not new packets
    assert patient['received'] == 2.
    assert patient['interval_mean_aoi_s'] == pytest.approx(.2)
    assert patient['handovers'] == 1.
    assert patient['stored_j'] == pytest.approx(1e-5)
    assert debt[pid] == pytest.approx(0.)
    previous = {'time_s': .95, 'patients': [{'id': pid, 'attempted': 2., 'received': 1.,
                                             'handovers': 0., 'aoi_s': .25}]}
    score = shared_reward(snapshot, previous, freshness=True, joint=True)
    assert math.isfinite(score)
    assert score < 0.  # measured AoI/deadline and missed-delivery costs remain penalties
    misses = max(0., patient['attempted'] - previous['patients'][0]['attempted']) - (
        patient['received'] - previous['patients'][0]['received'])
    interference = patient['interference_w'] / (1e-12 + patient['interference_w'])
    normal_fairness = (min(5., patient['aoi_s'] / patient['deadline_s'])
                       if patient['priority'] == 'normal' else 0.)
    expected = (-min(5., patient['interval_mean_aoi_s'] / patient['deadline_s'])
        - .25 * float(patient['aoi_s'] > patient['deadline_s'])
        - .2 * float(patient['outage']) - .05 * min(1., misses)
        - .02 * .5 - .05 * normal_fairness - .02 * interference - .01
        - .03 * 1. - .03 * patient['deadline_drift'] + .02 * .1
        - .02 * 1. - .03 * 1.)
    assert score == pytest.approx(expected)


@pytest.mark.skipif(not BINARY.is_file(), reason='build ns-3 first')
def test_ns3_adaptive_generation_times_match_python_rule_exactly():
    settings = HospitalSettings.load(CONFIG)
    settings = replace(settings, network=replace(settings.network, adaptive_sampling=True,
                                                 adaptive_backpressure=True, priority_change_probability=0.))
    sim = settings.simulation(95606)
    controls = {pid: sampling_controls(settings.network, sim.patients[pid].priority, 1.) for pid in sim.patients}
    action = {'patient_sampling_intervals_s': {str(p): c['interval_s'] for p, c in controls.items()},
              'patient_sampling_thresholds_s': {str(p): c['threshold_s'] for p, c in controls.items()},
              'patient_sampling_cooldowns_s': {str(p): c['cooldown_s'] for p, c in controls.items()}}
    duration = 6.
    with tempfile.TemporaryDirectory() as tmp:
        events = Path(tmp) / 'events'
        payload = run_channel_plan('parity', 1, 'reflected', -1, 'pi4', 95606, duration, .05, False, BINARY,
                                   settings, packet_event_dir=events, stagger_fraction=0.,
                                   association_mode='balanced',
                                   patient_sampling_intervals={p: c['interval_s'] for p, c in controls.items()},
                                   control_callback=lambda _s, _c: action, control_interval=.05)
        ns3 = {pid: [] for pid in sim.patients}
        for path in events.glob('*.csv'):
            for row in csv.DictReader(path.open(newline='')):
                if row['event'] == 'generated':
                    ns3[int(row['patient_id'])].append(round(float(row['generation_s']) - 1., 9))
        expected = {pid: oracle(c['interval_s'], c['cooldown_s'], c['threshold_s'], duration)
                    for pid, c in controls.items()}
        preserve_trace('adaptive-sampling', events, payload, {'python_generation_times_s': expected,
            'ns3_generation_times_s': ns3, 'matched': ns3 == expected})
    assert payload['received'] == payload['generated']  # controlled outcome: every sample delivered
    for pid, c in controls.items():
        assert sorted(ns3[pid]) == expected[pid], pid


@pytest.mark.skipif(not BINARY.is_file(), reason='build ns-3 first')
def test_adaptive_backpressure_retries_pending_sample_without_regenerating_it():
    """A deterministic sink loss checks delivery-dependent trigger and queue parity.

    The first server arrival per patient is deliberately dropped by a test-only
    hook. The outstanding application packet must keep its original sequence and
    generation timestamp, block a new sample under backpressure, retry, and clear
    only after the first valid server delivery. This is not PHY/MAC performance
    evidence; radio contention/retries remain genuine ns-3 behavior.
    """
    settings = HospitalSettings.load(CONFIG)
    settings = replace(settings, network=replace(settings.network, adaptive_sampling=True,
        adaptive_backpressure=True, adaptive_stale_replacement=False, priority_change_probability=0.))
    sim = settings.simulation(95607)
    controls = {pid: sampling_controls(settings.network, sim.patients[pid].priority, 1.)
                for pid in sim.patients}
    action = {'patient_sampling_intervals_s': {str(p): c['interval_s'] for p, c in controls.items()},
              'patient_sampling_thresholds_s': {str(p): c['threshold_s'] for p, c in controls.items()},
              'patient_sampling_cooldowns_s': {str(p): c['cooldown_s'] for p, c in controls.items()}}
    duration = 6.
    pending_seen = []
    with tempfile.TemporaryDirectory() as tmp:
        events = Path(tmp) / 'events'
        payload = run_channel_plan('parity', 1, 'reflected', -1, 'pi4', 95607, duration, .05, False,
            BINARY, settings, packet_event_dir=events, stagger_fraction=0., association_mode='balanced',
            patient_sampling_intervals={p: c['interval_s'] for p, c in controls.items()},
            patient_sampling_thresholds={p: c['threshold_s'] for p, c in controls.items()},
            patient_sampling_cooldowns={p: c['cooldown_s'] for p, c in controls.items()},
            control_callback=lambda state, _channel: pending_seen.extend(
                int(row.get('application_pending_packets', 0)) for row in state['per_station']) or action,
            control_interval=.05, server_arp_prefill=True, test_drop_first=1)
        ns3 = {pid: [] for pid in sim.patients}
        for path in events.glob('*.csv'):
            for row in csv.DictReader(path.open(newline='')):
                if row['event'] == 'generated':
                    ns3[int(row['patient_id'])].append(round(float(row['generation_s']) - 1., 9))
        event_rows = [row for path in events.glob('*.csv')
                      for row in csv.DictReader(path.open(newline=''))]
        expected = {pid: oracle(c['interval_s'], c['cooldown_s'], c['threshold_s'], duration)
                    for pid, c in controls.items()}
        preserve_trace('adaptive-backpressure', events, payload, {'python_generation_times_s': expected,
            'ns3_generation_times_s': ns3, 'matched': ns3 == expected,
            'delivery_feedback': 'first server arrival injected lost, original sequence retried'})
    assert payload['test_injected_drops'] == len(sim.patients)
    assert payload['received'] == payload['generated']
    assert max(pending_seen) >= 1
    for pid, c in controls.items():
        assert sorted(ns3[pid]) == oracle(c['interval_s'], c['cooldown_s'], c['threshold_s'], duration), pid
    assert all(row['application_pending_packets'] == 0 for row in payload['per_channel'][0]['per_patient_radio'])
    for pid in sim.patients:
        generated = [row for row in event_rows if row['event'] == 'generated'
                     and int(row['patient_id']) == pid]
        retries = [row for row in event_rows if row['event'] == 'retry'
                   and int(row['station']) == pid - 1]
        assert retries, f'no application retry trace for patient {pid}'
        first = generated[0]
        retry = next(row for row in retries if row['sequence'] == first['sequence'])
        assert retry['generation_s'] == first['generation_s']


@pytest.mark.skipif(not BINARY.is_file(), reason='build ns-3 first')
def test_controller_actions_are_applied_to_live_ris_ap_sampling_and_tx_power(tmp_path):
    raw = json.loads(CONFIG.read_text())
    raw['wards'][0]['manual_aps'] = 2
    config_path = tmp_path / 'two-ap.json'; config_path.write_text(json.dumps(raw))
    settings = HospitalSettings.load(config_path)
    observed = []
    def action(state, _channel):
        # Commissioning first associates to AP 1. A later target change is a
        # genuine confirmed roam, rather than a changed startup association.
        target_ap = 1 if state['time_s'] < 3. else 2
        code = 1 if target_ap == 1 else 2
        observed.append((state['time_s'], state['applied_ris_codes'].get('1'),
                         state['per_station'][0].get('ap_index'),
                         state['per_station'][0].get('interval_s'),
                         state['per_station'][0].get('tx_power_dbm')))
        return {'ris_codes': {'1': code}, 'patient_ap_association': {'1': target_ap},
                'patient_sampling_intervals_s': {'1': .1, '2': .1},
                'patient_sampling_thresholds_s': {'1': 0., '2': 0.},
                'patient_sampling_cooldowns_s': {'1': .05, '2': .05},
                'patient_tx_power_dbm': {'1': 10.}}
    with tempfile.TemporaryDirectory() as tmp:
        events = Path(tmp) / 'events'
        # Direct plus reflected propagation makes both preconfigured APs
        # reachable; reflected-only was not a valid roam test for AP 2 in this
        # compact fixture because its beacon was below the receiver threshold.
        payload = run_channel_plan('parity-actions', 1, 'combined', -1, 'pi4', 95608, 6., .05,
            False, BINARY, settings, packet_event_dir=events, stagger_fraction=0.,
            control_callback=action, control_interval=.05, server_arp_prefill=True)
        packet_rows = [row for path in events.glob('*.csv') for row in csv.DictReader(path.open(newline=''))]
        preserve_trace('controller-actions', events, payload, {'applied_action_observations': observed,
            'expected': {'shared_ris_code': 2, 'final_ap_id': 2, 'confirmed_handover': True,
                         'sampling_interval_s': .1, 'tx_power_dbm': 10.},
            'propagation': 'combined; the reflected-only fixture could not receive AP-2 beacon'})
    assert any(code == 2 for _, code, *_ in observed)
    assert any(interval == .1 for *_, interval, power in observed if interval is not None)
    assert any(power is not None and abs(power - 10.) < 1e-6 for *_, power in observed)
    station = next(row for row in payload['per_channel'][0]['per_patient_radio'] if row['station'] == 0)
    assert station['ap_id'] == 2
    assert station['handover_confirmations'] >= 1
    assert any(row['event'] == 'generated' and row['station'] == '0'
               and row['tx_power_dbm'] and abs(float(row['tx_power_dbm']) - 10.) < .1
               for row in packet_rows)
