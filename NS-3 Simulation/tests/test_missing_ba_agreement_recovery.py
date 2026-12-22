"""Actual seed-99607 BAR loop with missing receiver agreement."""
import csv,json,os,subprocess,sys
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[2]


def test_missing_recipient_agreement_does_not_cause_endless_bar_loop(tmp_path):
    binary=Path(os.environ.get('HOSPITAL_BAR_BINARY',str(ROOT/'NS-3 Simulation/build/hospital-ns3')))
    artifact=Path(os.environ.get('HOSPITAL_BAR_ARTIFACT_DIR',str(tmp_path)));artifact.mkdir(parents=True,exist_ok=True)
    out=artifact/'result.json';assert not out.exists()
    args=['--config',str(ROOT/'outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/dynamic-20261214/config/hospital_v2_dynamic_50j_rxfloor.json'),
        '--output',str(out),'--binary',str(binary),'--duration','15','--interval','.05','--control-interval','.5',
        '--sampling-profile','priority-adaptive','--charger','off','--initial-battery-j','50','--server-arp-prefill',
        '--seed','99607','--controller','mahdrl','--event-trace','--channels','3','--propagation','reflected','--tpc','on',
        '--watchdog-ticks','3','--checkpoint',str(ROOT/'outputs/guided-experiments-10000/icu-110-candidate/best.pt'),
        '--mahdrl-rate-allocation','on','--mahdrl-ap-activation','on','--mahdrl-association','parity','--ris-policy','geometry-live-minimax']
    code="import torch;torch.set_num_threads(1);from hospital_ns3.persistent_hospital import main;main()"
    command=[sys.executable,'-c',code,*args]
    (artifact/'command.json').write_text(json.dumps(command,indent=2))
    env=dict(os.environ,PYTHONPATH=str(ROOT/'NS-3 Simulation/src')+':'+str(ROOT))
    done=subprocess.run(command,cwd=ROOT,env=env,capture_output=True,text=True,timeout=90)
    (artifact/'run.log').write_text(done.stdout+done.stderr);assert done.returncode==0
    result=json.loads(out.read_text());events=[r for f in result['packet_event_csv'] for r in csv.DictReader(Path(f).open())]
    patient=next(r for r in result['per_patient'] if r['patient_id']==43)
    (artifact/'affected.json').write_text(json.dumps(patient,indent=2))
    assert patient['mean_aoi_s']<.450,'data service trapped behind unanswered Block Ack Requests'
    assert result.get('missing_ba_delba_responses',0)>0,'real peer-state cleanup must execute'
    keys=[(r['patient_id'],r['sequence']) for r in events if r['event']=='received']
    assert len(keys)==len(set(keys))
    assert all(float(r['server_receive_s'])>=float(r['generation_s']) for r in events if r['event']=='received')
