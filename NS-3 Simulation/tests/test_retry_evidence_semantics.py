"""F09: distinguish application retry events from radio retransmissions."""
import csv
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
BINARY = ROOT / 'NS-3 Simulation/build/hospital-ns3'


def test_retry_event_is_timed_application_resubmission(tmp_path):
    geometry = tmp_path / 'geometry.txt'
    geometry.write_text('1 1\n0 0 1 0 1 .2 1 .15 .05 6 2\n'
                        '1 0 2 0 1 .2 1\n0 1 40\n')
    events = tmp_path / 'events.csv'
    result = subprocess.run([str(BINARY), f'--input={geometry}', '--duration=2',
                             '--seed=97301', '--interval=.2', '--samplingQuantum=.05',
                             '--adaptiveBackpressure=1', '--testDropFirst=1',
                             f'--eventFile={events}'], check=True, capture_output=True,
                            text=True, timeout=30)
    station = json.loads(result.stdout)['per_station_radio'][0]
    with events.open(newline='') as stream:
        retries = [row for row in csv.DictReader(stream) if row['event'] == 'retry']
    assert len(retries) == station['application_retry_attempts'] == 1
    assert retries[0]['sequence'] == '0'
    assert float(retries[0]['event_time_s']) > float(retries[0]['generation_s'])
    assert retries[0]['detail'] == 'application_resubmission'
    assert retries[0]['leg'] == '-1'  # application-level retry, before leg selection
    assert station['data_mpdu_retries'] == station['mac_failed'] == 0


def test_opt_in_hop_correlation_tracks_selected_station_under_duplication(tmp_path):
    """F09: arbitrary station opt-in trace correlates both legs end-to-end with zero side effects."""
    import glob
    import os

    geometry = tmp_path / 'geometry.txt'
    geometry.write_text('''1 2
0 0 1 0 1 0.25 1 0 0.05 6
0 1 2 0 1 0.25 1
4 1 2 1 1 0.25 1
0 1 -1 200
0 1 1 40
0 2 -1 200
0 2 1 45
I 1 1
''')
    # Untraced baseline
    base = subprocess.run([str(BINARY), f'--input={geometry}', '--duration=3',
                           '--seed=97301', '--duplicateIcu=1'],
                          check=True, capture_output=True, text=True, timeout=30)
    base_st = json.loads(base.stdout)['per_station_radio'][0]

    # Traced run for arbitrary station 0
    prefix = tmp_path / 'hoptrace'
    env = dict(os.environ)
    env['HOSPITAL_DELIVERY_TRACE'] = str(prefix)
    env['HOSPITAL_DELIVERY_TRACE_STATIONS'] = '0'
    traced = subprocess.run([str(BINARY), f'--input={geometry}', '--duration=3',
                             '--seed=97301', '--duplicateIcu=1'],
                            env=env, check=True, capture_output=True, text=True, timeout=30)
    traced_st = json.loads(traced.stdout)['per_station_radio'][0]

    # Zero material trace effect on simulation outcomes
    assert traced_st['generated'] == base_st['generated']
    assert traced_st['received'] == base_st['received']
    assert traced_st['redundant_copies_submitted'] == base_st['redundant_copies_submitted']
    assert traced_st['duplicate_packets_suppressed'] == base_st['duplicate_packets_suppressed']

    files = glob.glob(f'{prefix}-*.jsonl')
    assert len(files) == 1
    rows = [json.loads(line) for line in Path(files[0]).read_text().splitlines() if line.strip()]
    stages = {r['stage'] for r in rows}
    assert {'socket', 'sequence', 'mac_enqueue', 'phy_tx', 'ap_mac_rx', 'server_rx', 'server_dup'} <= stages
    assert {r['leg'] for r in rows if r['stage'] == 'socket'} == {0, 1}
    assert {r['leg'] for r in rows if r['stage'] == 'phy_tx'} == {0, 1}
    assert {r['leg'] for r in rows if r['stage'] == 'server_rx'} == {0, 1}
    assert any(r['stage'] == 'server_dup' for r in rows)
    # Correlate at least one logical sequence across socket -> server_rx
    rx_seqs = {r['value'] for r in rows if r['stage'] == 'server_rx'}
    sock_seqs = {r['value'] for r in rows if r['stage'] == 'sequence'}
    assert rx_seqs and rx_seqs <= sock_seqs

