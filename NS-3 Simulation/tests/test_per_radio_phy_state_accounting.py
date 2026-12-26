"""Issue 11 / F06: deterministic per-radio PHY state-duration accounting tests."""
import json
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
BINARY = ROOT / 'NS-3 Simulation/build/hospital-ns3'


def _sum_states(state_dict):
    return (
        state_dict['idle']
        + state_dict['cca_busy']
        + state_dict['tx']
        + state_dict['rx']
        + state_dict['switching']
        + state_dict['sleep']
        + state_dict['off']
    )


def test_single_radio_phy_state_durations_close_to_horizon(tmp_path):
    geometry = tmp_path / 'single.txt'
    geometry.write_text('1 1\n0 0 1 0 1 0.25 1 0 0.05 6\n1 0 2 0 1 0.25 1\n0 1 40\n')
    binary = os.environ.get('HOSPITAL_TASK10_BINARY', str(BINARY))
    res = subprocess.run(
        [binary, f'--input={geometry}', '--duration=2', '--seed=97301'],
        check=True, capture_output=True, text=True, timeout=30,
    )
    st = json.loads(res.stdout)['per_station_radio'][0]
    p = st['primary_phy_state_s']
    assert st['backup_phy_state_s'] is None
    assert abs(_sum_states(p) - p['total']) < 1e-9
    # Horizon is 1.0s startup + 2.0s traffic + 0.25s drain = 3.25s
    assert abs(p['total'] - 3.25) < 1e-6
    assert p['tx'] > 0.0
    assert p['rx'] > 0.0
    assert p['idle'] > 0.0
    assert all(v >= 0.0 for v in p.values())


def test_dual_radio_phy_state_durations_independent_under_duplication(tmp_path):
    geometry = tmp_path / 'dual.txt'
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
    binary = os.environ.get('HOSPITAL_TASK10_BINARY', str(BINARY))
    res = subprocess.run(
        [binary, f'--input={geometry}', '--duration=3', '--seed=97301', '--duplicateIcu=1'],
        check=True, capture_output=True, text=True, timeout=30,
    )
    st = json.loads(res.stdout)['per_station_radio'][0]
    p, b = st['primary_phy_state_s'], st['backup_phy_state_s']
    assert p is not None and b is not None
    assert abs(_sum_states(p) - p['total']) < 1e-9
    assert abs(_sum_states(b) - b['total']) < 1e-9
    assert abs(p['total'] - 4.25) < 1e-6
    assert abs(b['total'] - 4.25) < 1e-6
    assert p['tx'] > 0.0 and b['tx'] > 0.0
    assert p['rx'] > 0.0 and b['rx'] > 0.0
    assert st['primary_data_mpdu_tx'] > 0 and st['backup_data_mpdu_tx'] > 0
    assert abs((st['primary_tx_power_ratio_sum'] + st['backup_tx_power_ratio_sum']) - st['tx_power_ratio_sum']) < 1e-9
