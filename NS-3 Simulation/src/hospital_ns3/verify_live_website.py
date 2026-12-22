"""Assert website API is exposing the current ns-3 closed-loop telemetry file."""
import json,os,time
from urllib.request import urlopen
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
# SMOKE_OUT selects the evidence folder; default keeps the historical results/ location.
OUT=Path(os.environ.get('SMOKE_OUT') or ROOT/'results')
def get(url):
 with urlopen(url,timeout=5) as r:return r.read()
checks={}
for port in (8501,8502):checks[f'{port}_page']=len(get(f'http://127.0.0.1:{port}/'))>100
state=json.loads(get('http://127.0.0.1:8502/api/state'))
for _ in range(20):
 p=state.get('packet_replay',{})
 if p.get('source')=='live ns-3 epoch events' and p.get('received',0)>0:break
 time.sleep(.2);state=json.loads(get('http://127.0.0.1:8502/api/state'))
checks['live_ns3_source']=state.get('packet_replay',{}).get('source')=='live ns-3 epoch events'
checks['actual_packet_counts']=state.get('packet_replay',{}).get('generated',0)>=state.get('packet_replay',{}).get('received',0)>0
checks['live_controller_label']='Live ns-3 epoch closed loop' in state.get('controller','')
checks['separate_energy_label']='ns-3 packet counts drive variable sensor costs' in state.get('telemetry',{}).get('rf_energy_source','')
(OUT/'website-live-smoke.json').write_text(json.dumps({'checks':checks,'packet_replay':state.get('packet_replay')},indent=2)+'\n')
print(json.dumps(checks,indent=2))
if not all(checks.values()):raise SystemExit('live telemetry website integration failed')
