"""Later control requests cannot extend an already waiting ward transaction."""
import json
import os
from pathlib import Path
import pytest
from hospital_ns3 import persistent_hospital

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/'outputs/guided-experiments-10000/icu-110-candidate'


def test_waiting_roam_batch_does_not_admit_later_requests(tmp_path, monkeypatch):
    binary=Path(os.environ.get('HOSPITAL_COHORT_BINARY',str(ROOT/'NS-3 Simulation/build/hospital-ns3')))
    if not binary.is_file(): pytest.skip('build ns-3 first')
    out=Path(os.environ.get('HOSPITAL_COHORT_ARTIFACT_DIR',str(tmp_path)))
    out.mkdir(parents=True,exist_ok=True)
    captured=[]
    original=persistent_hospital.HospitalController.tick
    def capture(self, states):
        for state in states.values():
            rows={int(r['station']):r for r in state['per_patient'] if r['ward']==11}
            if rows: captured.append((state['time_s'],json.loads(json.dumps(rows))))
        return original(self,states)
    monkeypatch.setattr(persistent_hospital.HospitalController,'tick',capture)
    persistent_hospital.main([
        '--config',str(BASE/'final-optimization/candidates/dynamic-20261214/config/hospital_v2_dynamic_50j_rxfloor.json'),
        '--binary',str(binary),'--output',str(out/'cohort.json'),'--seed','97301','--duration','20',
        '--interval','.05','--control-interval','.5','--channels','3','--propagation','reflected',
        '--sampling-profile','priority-adaptive','--charger','off','--initial-battery-j','50',
        '--server-arp-prefill','--controller','mahdrl','--checkpoint',str(BASE/'best.pt'),
        '--tpc','on','--watchdog-ticks','3','--mahdrl-rate-allocation','on',
        '--mahdrl-ap-activation','on','--mahdrl-association','parity','--ris-policy','geometry-live-minimax'])
    (out/'raw-cohorts.json').write_text(json.dumps(captured,indent=2))
    checked=0
    for (_,previous),(now,current) in zip(captured,captured[1:]):
        for station,old in previous.items():
            new=current.get(station)
            if (new and old['roam_pending'] and new['roam_pending'] and
                old['handover_request_time_s']==new['handover_request_time_s']):
                assert set(new['ward_roam_members']) <= set(old['ward_roam_members']), now
                checked+=1
    assert checked > 0
