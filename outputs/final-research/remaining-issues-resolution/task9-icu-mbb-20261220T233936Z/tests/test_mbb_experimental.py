"""Task 9 experimental make-before-break binary (outputs/.../task9-icu-mbb-*/hospital-ns3-mbb).

Run from PROJECT root:  PYTHONPATH='NS-3 Simulation/src:.' .venv/bin/python -m pytest -q <this file>
HOSPITAL_MBB_BINARY selects the binary under test (default: the Task 9 experimental build)."""
import json
import os
from pathlib import Path
import pytest
from hospital_ns3 import persistent_hospital

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[3]
BASE = ROOT / 'outputs/guided-experiments-10000/icu-110-candidate'
BINARY = Path(os.environ.get('HOSPITAL_MBB_BINARY', str(HERE / 'hospital-ns3-mbb')))
VALIDATED = ROOT / 'NS-3 Simulation/build/hospital-ns3'


def run(tmp_path, monkeypatch, name, binary, extra=()):
    out = tmp_path / f'{name}.json'; raw = tmp_path / f'{name}.raw.jsonl'
    original = persistent_hospital.HospitalController.tick
    def capture(self, states):
        with raw.open('a') as f:
            for state in states.values():
                for row in state['per_patient']:
                    if 101 <= int(row['patient_id']) <= 110:
                        f.write(json.dumps(dict(time_s=state['time_s'], **row)) + '\n')
        return original(self, states)
    monkeypatch.setattr(persistent_hospital.HospitalController, 'tick', capture)
    monkeypatch.delenv('HOSPITAL_NS3_ATTRIBUTES', raising=False)
    persistent_hospital.main([
        '--config', str(BASE/'final-optimization/candidates/dynamic-20261214/config/hospital_v2_dynamic_50j_rxfloor.json'),
        '--binary', str(binary), '--output', str(out), '--seed', '97301', '--duration', '60',
        '--interval', '.05', '--control-interval', '.5', '--channels', '3', '--propagation', 'reflected',
        '--sampling-profile', 'priority-adaptive', '--charger', 'off', '--initial-battery-j', '50',
        '--server-arp-prefill', '--controller', 'mahdrl', '--checkpoint', str(BASE/'best.pt'),
        '--tpc', 'on', '--watchdog-ticks', '3', '--mahdrl-rate-allocation', 'on',
        '--mahdrl-ap-activation', 'on', '--mahdrl-association', 'parity',
        '--ris-policy', 'geometry-live-minimax', '--event-trace', *extra])
    last = {}
    for line in raw.read_text().splitlines():
        row = json.loads(line); last[row['patient_id']] = row
    return json.loads(out.read_text()), last


def test_make_before_break_releases_old_ap_over_ds(tmp_path, monkeypatch):
    if not BINARY.is_file():
        pytest.skip('experimental binary missing')
    data, last = run(tmp_path, monkeypatch, 'mbb', BINARY,
                     ['--ns3-attribute', 'ns3::HospitalStaWifiMac::MakeBeforeBreak=true'])
    mbb = sum(r['mbb_handovers'] for r in last.values())
    released = sum(r['ds_releases'] for r in last.values())
    assert mbb > 0
    # Every make-before-break roam ends with the old AP releasing the station's AID over the
    # DS (confirmation, timeout or retarget) unless it had already released it; none is left
    # pending at the end of the run.
    assert 0 < released <= mbb and not any(r['ds_release_pending'] for r in last.values())
    assert all(r['received'] <= r['generated'] for r in last.values())


def test_make_before_break_off_is_identical_to_validated_binary(tmp_path, monkeypatch):
    if not (BINARY.is_file() and VALIDATED.is_file()):
        pytest.skip('binaries missing')
    a, _ = run(tmp_path, monkeypatch, 'validated', VALIDATED)
    b, _ = run(tmp_path, monkeypatch, 'experimental-off', BINARY)
    for key in ('generated', 'received', 'per_patient', 'ap_changes', 'deadline_validation', 'energy', 'final_ris_codes'):
        assert a[key] == b[key], key
