"""Actual seed-97412 receiver stall after incomplete Block Ack setup."""
import csv,json,os,subprocess,sys
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[2]


def test_abandoned_ba_setup_does_not_leave_receiver_waiting_for_64_frames(tmp_path):
    binary=Path(os.environ.get('HOSPITAL_BA_BINARY',str(ROOT/'NS-3 Simulation/build/hospital-ns3')))
    artifact=Path(os.environ.get('HOSPITAL_BA_ARTIFACT_DIR',str(tmp_path)));artifact.mkdir(parents=True,exist_ok=True)
    out=artifact/'result.json';assert not out.exists()
    args=['--config',str(ROOT/'outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/dynamic-20261214/config/hospital_v2_dynamic_50j_rxfloor.json'),
        '--output',str(out),'--binary',str(binary),'--duration','10','--interval','.05','--control-interval','.25',
        '--sampling-profile','priority-adaptive','--charger','off','--initial-battery-j','50','--server-arp-prefill',
        '--seed','97412','--controller','mahdrl','--event-trace','--channels','3','--propagation','reflected','--tpc','on',
        '--watchdog-ticks','3','--checkpoint',str(ROOT/'outputs/guided-experiments-10000/icu-110-candidate/best.pt'),
        '--mahdrl-rate-allocation','on','--mahdrl-ap-activation','on','--mahdrl-association','parity','--ris-policy','geometry-live-minimax']
    code="import torch;torch.set_num_threads(1);from hospital_ns3.persistent_hospital import main;main()"
    command=[sys.executable,'-c',code,*args]
    (artifact/'command.json').write_text(json.dumps(command,indent=2))
    env=dict(os.environ,PYTHONPATH=str(ROOT/'NS-3 Simulation/src')+':'+str(ROOT))
    done=subprocess.run(command,cwd=ROOT,env=env,capture_output=True,text=True,timeout=90)
    (artifact/'run.log').write_text(done.stdout+done.stderr);assert done.returncode==0
    result=json.loads(out.read_text());events=[r for f in result['packet_event_csv'] for r in csv.DictReader(Path(f).open())]
    affected=[r for r in events if r['patient_id']=='108' and r['event']=='received' and 5.<=float(r['generation_s'])<=6.]
    assert affected
    delays=[float(r['server_receive_s'])-float(r['generation_s']) for r in affected]
    (artifact/'affected.json').write_text(json.dumps(dict(events=affected,delays_s=delays),indent=2))
    assert max(delays)<1.,'incomplete BA leaves server waiting for a 64-frame receiver window'
    # Original timestamps, unique application delivery, and server causality.
    keys=[(r['patient_id'],r['sequence']) for r in events if r['event']=='received']
    assert len(keys)==len(set(keys))
    assert all(float(r['server_receive_s'])>=float(r['generation_s']) for r in events if r['event']=='received')
