"""Extreme delayed duplicate through both ns-3 STA sockets and the real server."""
import csv
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
BINARY = ROOT / 'NS-3 Simulation/build/hospital-ns3'


def test_stale_copy_crosses_uint32_wrap_and_is_suppressed_on_both_sockets(tmp_path):
    geometry = tmp_path / 'geometry.txt'
    events = tmp_path / 'events.csv'
    geometry.write_text(
        '2 2\n'
        '0 0 1 0 1 0.004 1 0 0.05 6\n'
        '1 0 1 0 1 0.25 1 0 0.05 0\n'
        '0 1 2 0 1 0.004 0\n'
        '4 1 2 1 1 0.004 0\n'
        '0 2 40\n0 3 45\n1 2 42\n1 3 55\n'
    )
    first = 2**32 - 700
    result = subprocess.run([
        str(BINARY), f'--input={geometry}', '--duration=14', '--interval=0.004',
        '--bytes=24', '--seed=97301', '--duplicateIcu=1',
        f'--testSequenceStart={first}', '--testReplayAfterUnique=2200',
        f'--eventFile={events}',
    ], check=True, capture_output=True, text=True, timeout=120)
    data = json.loads(result.stdout)
    station = data['per_station_radio'][0]
    with events.open(newline='') as stream:
        rows = [r for r in csv.DictReader(stream) if r['station'] == '0']
    generated = {int(r['sequence']) for r in rows if r['event'] == 'generated'}
    delivered = [int(r['sequence']) for r in rows if r['event'] == 'received']
    stale = [r for r in rows if r['event'] == 'duplicate_received' and int(r['sequence']) == first]

    assert station['received'] >= 2200
    assert station['test_replay_primary_sent'] == station['test_replay_backup_sent'] == 1
    assert {r['leg'] for r in stale} == {'0', '1'}
    assert station['duplicate_stale_packets'] >= 2
    assert len(generated) == station['generated']
    assert len(delivered) == len(set(delivered)) == station['received']
    assert set(delivered).issubset(generated)
    assert 0 in generated and first in generated  # a real uint32 wrap occurred
    assert station['generated'] == station['received'] + len(generated - set(delivered))
    assert station['received'] <= station['generated']
