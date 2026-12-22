from pathlib import Path
import json,csv,collections,numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
root=Path(__file__).resolve().parent;rows=[];patients=[]
for seed in [97301,97302,97303,97412]:
 before=root.parent/f'matched-plain-{seed}.json' if seed!=97412 else root/'plain-97412.json'
 after=root/f'fixed-baseline-{seed}.json' if seed!=97412 else root/'fixed2-97412.json'
 for phase,file in [('before',before),('after',after)]:
  d=json.loads(file.read_text());icu=[r for r in d['per_patient'] if r['ward']==11];delays=[];last={};reversals=0
  for f in d['packet_event_csv']:
   for e in csv.DictReader(Path(f).open()):
    if e['event']!='received':continue
    pid=int(e['patient_id']);seq=int(e['sequence']);delays.append(float(e['server_receive_s'])-float(e['generation_s']))
    if seq<last.get(pid,-1):reversals+=1
    last[pid]=seq
  rows.append(dict(seed=seed,phase=phase,hospital_generated=d['generated'],hospital_received=d['received'],icu_generated=sum(r['generated'] for r in icu),icu_received=sum(r['received'] for r in icu),icu_peak_s=max(r['peak_aoi_s'] for r in icu),affected108_peak_s=next(r['peak_aoi_s'] for r in icu if r['patient_id']==108),weighted_aoi_s=d['priority_weighted_aoi_s'],worst_mean_s=max(r['mean_aoi_s'] for r in d['per_patient']),data_retries=sum(r['retries'] for r in d['per_patient']),mac_final_failures=d['mac_final_failures'],server_sequence_reversals=reversals,delay_mean_s=float(np.mean(delays)),delay_p99_s=float(np.quantile(delays,.99)),delay_max_s=max(delays),handovers=d['ap_changes'],deadlines=d['deadline_validation']))
  patients.extend(dict(seed=seed,phase=phase,**{k:v for k,v in r.items() if k!='energy_totals_j'}) for r in d['per_patient'])
  assert min(delays)>=0 and len(d['per_patient'])==110
with (root/'matched-metrics.json').open('x') as f:json.dump(rows,f,indent=2)
with (root/'matched-per-patient.csv').open('x',newline='') as f:
 w=csv.DictWriter(f,fieldnames=patients[0]);w.writeheader();w.writerows(patients)
# Prove instrumentation did not change the fixed simulation either.
a=json.loads((root/'fixed2-97412.json').read_text());b=json.loads((root/'fixed-ba-97412.json').read_text());keys=['generated','received','per_patient','energy','ap_changes','deadline_validation']
checks={k:a[k]==b[k] for k in keys};assert all(checks.values())
(root/'fixed-trace-identity.json').write_text(json.dumps(checks,indent=2))
fig,ax=plt.subplots(figsize=(6,4));x=np.arange(4)
for phase,offset in [('before',-.18),('after',.18)]:
 ax.bar(x+offset,[r['icu_peak_s'] for r in rows if r['phase']==phase],width=.35,label=phase)
ax.axhline(.5,color='red',linestyle='--',label='500 ms target');ax.set(xticks=x,xticklabels=['97301','97302','97303','97412 (.25 s)'],ylabel='Maximum ICU AoI (s)');ax.legend();fig.tight_layout();fig.savefig(root/'ba-cleanup-matched.png',dpi=300)
print(json.dumps([{k:v for k,v in r.items() if k!='deadlines'} for r in rows],indent=2))
