"""Lost Disassociation ACK must not lock the ward's shared phase barrier."""
import json
import os
from pathlib import Path
import pytest
from hospital_ns3 import persistent_hospital

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'outputs/guided-experiments-10000/icu-110-candidate'


def test_dynamic_icu_resumes_after_old_ap_releases_station(tmp_path, monkeypatch):
    binary = Path(os.environ.get('HOSPITAL_ROAM_BINARY', str(ROOT/'NS-3 Simulation/build/hospital-ns3')))
    if not binary.is_file():
        pytest.skip('build ns-3 first')
    out = Path(os.environ.get('HOSPITAL_ROAM_ARTIFACT_DIR', str(tmp_path)))
    out.mkdir(parents=True, exist_ok=True)
    result = out/'roam.json'
    original = persistent_hospital.HospitalController.tick
    def capture(self, states):
        with (out/'raw-icu-ticks.jsonl').open('a') as f:
            for state in states.values():
                for row in state['per_patient']:
                    if 101 <= int(row['patient_id']) <= 110:
                        f.write(json.dumps(dict(time_s=state['time_s'], **row))+'\n')
        return original(self, states)
    monkeypatch.setattr(persistent_hospital.HospitalController, 'tick', capture)
    persistent_hospital.main([
        '--config',str(BASE/'final-optimization/candidates/dynamic-20261214/config/hospital_v2_dynamic_50j_rxfloor.json'),
        '--binary',str(binary),'--output',str(result),'--seed','97301','--duration','60',
        '--interval','.05','--control-interval','.5','--channels','3','--propagation','reflected',
        '--sampling-profile','priority-adaptive','--charger','off','--initial-battery-j','50',
        '--server-arp-prefill','--controller','mahdrl','--checkpoint',str(BASE/'best.pt'),
        '--event-trace','--tpc','on','--watchdog-ticks','3','--mahdrl-rate-allocation','on',
        '--mahdrl-ap-activation','on','--mahdrl-association','parity',
        '--ris-policy','geometry-live-minimax'])
    data = json.loads(result.read_text())
    patients = {row['patient_id']:row for row in data['per_patient']}
    # Before correction these two patients stop forever after 21 samples at
    # the t=4s roam. Test progress of the retained queue, not a relaxed AoI goal.
    assert patients[107]['generated'] > 50
    assert patients[109]['generated'] > 50
