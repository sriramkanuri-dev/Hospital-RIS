"""Ready STAs may scan before the ward's shared RIS can safely retune."""
import json
import os
from pathlib import Path
import pytest
from hospital_ns3 import persistent_hospital

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/'outputs/guided-experiments-10000/icu-110-candidate'


def test_released_station_does_not_wait_for_unreleased_peers(tmp_path,monkeypatch):
    binary=Path(os.environ.get('HOSPITAL_ROAM_RELEASE_BINARY',str(ROOT/'NS-3 Simulation/build/hospital-ns3')))
    if not binary.is_file(): pytest.skip('build ns-3 first')
    out=Path(os.environ.get('HOSPITAL_ROAM_RELEASE_ARTIFACT_DIR',str(tmp_path)))
    out.mkdir(parents=True,exist_ok=True)
    captured=[]
    original=persistent_hospital.HospitalController.tick
    def capture(self,states):
        for state in states.values():
            rows={int(r['station']):r for r in state['per_patient'] if r['ward']==11}
            if rows:captured.append((state['time_s'],json.loads(json.dumps(rows))))
        return original(self,states)
    monkeypatch.setattr(persistent_hospital.HospitalController,'tick',capture)
    persistent_hospital.main([
        '--config',str(BASE/'final-optimization/candidates/dynamic-20261214/config/hospital_v2_dynamic_50j_rxfloor.json'),
        '--binary',str(binary),'--output',str(out/'release.json'),'--seed','97301','--duration','20',
        '--interval','.05','--control-interval','.5','--channels','3','--propagation','reflected',
        '--sampling-profile','priority-adaptive','--charger','off','--initial-battery-j','50',
        '--server-arp-prefill','--controller','mahdrl','--checkpoint',str(BASE/'best.pt'),
        '--tpc','on','--watchdog-ticks','3','--mahdrl-rate-allocation','on',
        '--mahdrl-ap-activation','on','--mahdrl-association','parity','--ris-policy','geometry-live-minimax'])
    (out/'raw-release.json').write_text(json.dumps(captured,indent=2))
    checked=0
    for now,rows in captured:
        for row in rows.values():
            # Completion polling precedes the exported controller state.
            assert not (row['roam_pending'] and (row['roam_ack'] or row['roam_old_ap_holds']==0)),now
            checked+=row['handover_requests']
    assert checked>0
