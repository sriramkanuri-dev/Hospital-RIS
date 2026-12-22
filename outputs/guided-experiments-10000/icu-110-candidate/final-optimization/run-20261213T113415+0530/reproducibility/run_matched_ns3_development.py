#!/usr/bin/env python3
"""Matched development-seed MAHDRL/heuristic persistent ns-3 evaluation."""
from __future__ import annotations
import json, subprocess, sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[6]
RUN = Path(__file__).resolve().parents[1]
SIM = PROJECT / 'NS-3 Simulation'
PYTHON = PROJECT / '.venv/bin/python'
CONFIG = SIM / 'config/hospital_v2_selected.json'
BINARY = SIM / 'build/hospital-ns3'
CHECKPOINT = PROJECT / 'outputs/guided-experiments-10000/icu-110-candidate/best.pt'
SEEDS = (94801, 94802, 94803)
results=[]
for seed in SEEDS:
    for controller in ('mahdrl','heuristic'):
        name=f'{controller}-seed{seed}-fixed-recovery'
        output=RUN/'ns3-validation'/f'{name}.json'
        cmd=[str(PYTHON),'-m','hospital_ns3.persistent_hospital','--config',str(CONFIG),
             '--output',str(output),'--binary',str(BINARY),'--seed',str(seed),'--duration','60',
             '--interval','.05','--control-interval','.5','--channels','3','--propagation','reflected',
             '--controller',controller,'--tpc','on','--charger','on','--watchdog-ticks','3','--event-trace']
        if controller=='mahdrl':cmd += ['--checkpoint',str(CHECKPOINT)]
        env={'PATH':str(PROJECT/'.venv/bin')+':/usr/bin:/bin',
             'PYTHONPATH':str(SIM/'src')+':'+str(PROJECT)}
        proc=subprocess.run(cmd,cwd=PROJECT,env=env,capture_output=True,text=True,check=True)
        payload=json.loads(output.read_text())
        (RUN/'ns3-validation'/f'{name}.stdout.json').write_text(proc.stdout)
        (RUN/'ns3-validation'/f'{name}.stderr.txt').write_text(proc.stderr)
        results.append({'controller':controller,'seed':seed,'output':str(output),
            'pdr':payload['pdr'],'weighted_aoi_s':payload['priority_weighted_aoi_s'],
            'mean_aoi_s':payload['mean_aoi_s'],'max_peak_aoi_s':payload['maximum_peak_aoi_s'],
            'deadline':payload['deadline_validation']['counts'],
            'confirmed_handovers':sum(x.get('handover_confirmations',0) for x in payload['per_patient']),
            'icu_pdr':sum(x['received'] for x in payload['per_patient'] if x['ward']==11)/
                      sum(x['generated'] for x in payload['per_patient'] if x['ward']==11),
            'icu_mean_aoi_s':sum(x['mean_aoi_s'] for x in payload['per_patient'] if x['ward']==11)/10,
            'icu_max_peak_aoi_s':max(x['peak_aoi_s'] for x in payload['per_patient'] if x['ward']==11),
            'lowest_patients':[{'patient_id':x['patient_id'],'ward':x['ward'],'priority':x['priority'],
              'pdr':x['pdr'],'mean_aoi_s':x['mean_aoi_s'],'peak_aoi_s':x['peak_aoi_s'],
              'arp_dropped':x.get('arp_dropped'),'handover_confirmations':x.get('handover_confirmations')}
              for x in sorted(payload['per_patient'],key=lambda x:(x['pdr'],-x['mean_aoi_s']))[:10]]})
out=RUN/'statistics'/'matched-development-seeds.json'
out.write_text(json.dumps({'seeds':SEEDS,'conditions':{'duration_s':60,'interval_s':.05,'control_interval_s':.5,
 'channels':3,'propagation':'reflected','tpc':'receiver-aware','charger':'on','watchdog_ticks':3,
 'topology':'110 sensors, 11 wards, 23 APs'},'results':results},indent=2)+'\n')
print(out)
