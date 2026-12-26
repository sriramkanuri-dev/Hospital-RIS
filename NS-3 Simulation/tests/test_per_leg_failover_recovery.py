"""Controlled ns-3.44 per-leg outage and recovery on the Task 10 simulator."""
import csv
import json
import os
import subprocess
from pathlib import Path
from hospital_ns3.deadline_metrics import analyze_packet_events


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BINARY = ROOT / 'NS-3 Simulation/build/hospital-ns3'


def run_fixture(tmp_path, blackhole=True, patient_interval=0.25):
    geometry = tmp_path / 'geometry.txt'
    geometry.write_text(f'''2 2
0 0 1 0 1 {patient_interval} 1 0 0.05 6
1 0 1 0 1 0.25 1 0 0.05 0
0 1 2 0 1 0.25 0
4 1 2 1 1 0.25 0
0 2 40
0 3 45
1 2 42
1 3 55
''')
    events = tmp_path / 'events.csv'
    binary = Path(os.environ.get('HOSPITAL_TASK10_BINARY', DEFAULT_BINARY))
    args = [str(binary), f'--input={geometry}', '--duration=12', '--interval=0.25',
            '--seed=97301', '--failoverIcu=1', f'--eventFile={events}']
    if blackhole:
        args += ['--testPrimaryBlackholeStart=1', '--testPrimaryBlackholeEnd=3']
    completed = subprocess.run(args, check=True, capture_output=True, text=True, timeout=30)
    with events.open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    return json.loads(completed.stdout), rows


def test_primary_blackhole_backup_delivery_and_proven_failback(tmp_path):
    result, events = run_fixture(tmp_path)
    station = result['per_station_radio'][0]
    assert station['redundant_ap_index'] == 1
    assert station['failover_switches'] == 2
    assert station['failover_active_at_end'] is False
    assert station['primary_associated_at_end'] and station['backup_associated_at_end']
    assert station['backup_receipts'] > 0 and station['primary_receipts'] > 0
    assert station['primary_probe_submitted'] > 0
    assert station['primary_mac_failed'] > 0
    assert station['primary_data_mpdu_tx'] + station['backup_data_mpdu_tx'] == station['data_mpdu_tx']
    assert (station['primary_data_mpdu_retries'] + station['backup_data_mpdu_retries'] ==
            station['data_mpdu_retries'])
    assert station['received'] >= station['generated'] - 1
    # Physical copies are counted, but only one unique logical packet is delivered.
    assert (station['primary_receipts'] + station['backup_receipts'] ==
            station['received'] + station['duplicate_packets_suppressed'])
    assert station['duplicate_packets_suppressed'] > 0
    active = [float(x['server_receive_s']) for x in events if x['event'] == 'failover_active']
    back = [float(x['server_receive_s']) for x in events if x['event'] == 'failback_primary_proven']
    assert len(active) == len(back) == 1
    assert 2.0 <= active[0] <= 2.5  # blackout begins at absolute 2 s
    assert 8.0 <= back[0] < 11.0  # recovery proof and 5 s dwell
    backup_window = [float(x['server_receive_s']) for x in events
                     if x['event'] == 'received' and 2.0 < float(x['server_receive_s']) < 4.0
                     and x['station'] == '0']
    assert backup_window and min(backup_window) - active[0] < 0.25


def test_no_outstanding_primary_packet_does_not_trigger_failover(tmp_path):
    result, _ = run_fixture(tmp_path, blackhole=False, patient_interval=2.0)
    station = result['per_station_radio'][0]
    assert station['received'] == station['generated']
    assert station['failover_switches'] == 0
    assert station['backup_receipts'] == 0
    assert station['primary_probe_submitted'] == 0


def test_failover_state_events_do_not_change_deadline_denominators(tmp_path):
    trace = tmp_path / 'events.csv'
    trace.write_text('event,patient_id,sequence,generation_s,server_receive_s\n'
                     'generated,101,1,1.0,\n'
                     'failover_active,101,,,1.3\n'
                     'received,101,1,1.0,1.4\n'
                     'failback_primary_proven,101,,,6.5\n')
    report = analyze_packet_events([trace], {101: 'critical'}, {'critical': 2.0}, 4.0)
    assert report['counts']['generated'] == 1
    assert report['counts']['received_event_keys'] == 1
    assert report['counts']['deadline_violations'] == 0
