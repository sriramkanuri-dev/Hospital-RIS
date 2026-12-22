#!/usr/bin/env python3
"""Post-watchdog fix matched ns-3 seeds; frozen inference only."""
from __future__ import annotations
import json, subprocess
from pathlib import Path
PROJECT=Path(__file__).resolve().parents[6]
RUN=Path(__file__).resolve().parents[1]
SIM=PROJECT/'NS-3 Simulation'; OUT=RUN/'corrections/post-watchdog';OUT.mkdir(parents=True,exist_ok=True)
CONFIG=SIM/'config/hospital_v2_selected.json';BIN=SIM/'build/hospital-ns3'
CKPT=PROJECT/'outputs/guided-experiments-10000/icu-110-candidate/best.pt'
SEED_CONTROLLERS=[(94802,'heuristic'),(94901,'mahdrl'),(94901,'heuristic'),(94902,'mahdrl'),(94902,'heuristic')]
rows=[]
for seed,controller in SEED_CONTROLLERS:
 name=f'{controller}-seed{seed}-post-watchdog'
 output=OUT/f'{name}.json'
 cmd=[str(PROJECT/'.venv/bin/python'),'-m','hospital_ns3.persistent_hospital','--config',str(CONFIG),'--output',str(output),'--binary',str(BIN),'--seed',str(seed),'--duration','60','--interval','.05','--control-interval','.5','--channels','3','--propagation','reflected','--controller',controller,'--tpc','on','--charger','on','--watchdog-ticks','3','--event-trace']
 if controller=='mahdrl':cmd += ['--checkpoint',str(CKPT)]
 env={'PATH':str(PROJECT/'.venv/bin')+':/usr/bin:/bin','PYTHONPATH':str(SIM/'src')+':'+str(PROJECT)}
 proc=subprocess.run(cmd,cwd=PROJECT,env=env,capture_output=True,text=True,check=True)
 payload=json.loads(output.read_text());(OUT/f'{name}.stdout.json').write_text(proc.stdout);(OUT/f'{name}.stderr.txt').write_text(proc.stderr)
 patients=payload['per_patient'];icu=[x for x in patients if x['ward']==11]
 rows.append({'seed':seed,'controller':controller,'path':str(output),'generated':payload['generated'],'received':payload['received'],'hospital_pdr':payload['pdr'],'weighted_aoi_s':payload['priority_weighted_aoi_s'],'maximum_peak_aoi_s':payload['maximum_peak_aoi_s'],'icu_pdr':sum(x['received'] for x in icu)/sum(x['generated'] for x in icu),'icu_mean_aoi_s':sum(x['mean_aoi_s'] for x in icu)/len(icu),'icu_max_peak_aoi_s':max(x['peak_aoi_s'] for x in icu),'deadline':payload['deadline_validation']['counts'],'confirmed_handovers':sum(x.get('handover_confirmations',0) for x in patients),'watchdog_reassociations':payload['watchdog_reassociations'],'arp_drops':sum(x.get('arp_dropped',0) for x in patients),'worst_patients':[{'id':x['patient_id'],'ward':x['ward'],'priority':x['priority'],'pdr':x['pdr'],'aoi_s':x['mean_aoi_s'],'peak_aoi_s':x['peak_aoi_s'],'arp_drops':x.get('arp_dropped'),'retries':x['retries']} for x in sorted(patients,key=lambda x:-x['peak_aoi_s'])[:5]]})
(RUN/'statistics/post-watchdog-development.json').write_text(json.dumps({'conditions':{'seeds':[94802,94901,94902],'duration_s':60,'interval_s':.05,'control_interval_s':.5,'channels':3,'propagation':'reflected','topology':'110 sensors/11 wards/23 APs','checkpoints_unchanged':True},'results':rows},indent=2)+'\n')
print(RUN/'statistics/post-watchdog-development.json')
