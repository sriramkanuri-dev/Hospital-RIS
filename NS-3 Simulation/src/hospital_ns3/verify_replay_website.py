"""Read-only API check for actual recorded ns-3 packet telemetry in both sites."""
import json,os,time
from urllib.request import urlopen
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
# SMOKE_OUT selects the evidence folder; default keeps the historical results/ location.
OUT=Path(os.environ.get('SMOKE_OUT') or ROOT/'results')
def get(url):
 with urlopen(url,timeout=5) as r:return r.read()
checks={}
for port in (8501,8502):
 page=get(f'http://127.0.0.1:{port}/').decode();checks[f'{port}_page']=len(page)>100
state=json.loads(get('http://127.0.0.1:8501/api/state'))
for _ in range(40):
 packet=state.get('packet_replay',{})
 if packet.get('received',0)>0:break
 time.sleep(.2);state=json.loads(get('http://127.0.0.1:8501/api/state'))
checks['packet_event_source']=state.get('packet_replay',{}).get('source')=='recorded ns-3 event CSV'
checks['actual_receptions_replayed']=state.get('packet_replay',{}).get('received',0)>0
checks['event_metadata']=any(e.get('evidence')=='recorded ns-3 reception' for e in state.get('events',[]))
checks['separate_energy_source']='live Python model' in state.get('telemetry',{}).get('rf_energy_source','')
js=get('http://127.0.0.1:8502/assets/command.js').decode()
checks['dashboard_labels_packet_source']='state.packet_replay.source' in js and 'Python modeled SINR' in js
anim=get('http://127.0.0.1:8501/assets/animation.js').decode()
checks['animation_labels_replay']='ns-3 packet telemetry' in anim
out=OUT/'website-replay-smoke.json';out.write_text(json.dumps({'checks':checks,'observed_packet_replay':state.get('packet_replay')},indent=2)+'\n')
print(json.dumps(checks,indent=2))
if not all(checks.values()):raise SystemExit('recorded packet website integration failed')
