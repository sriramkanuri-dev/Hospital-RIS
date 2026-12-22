from pathlib import Path
import json,csv,collections,numpy as np,hashlib
root=Path(__file__).resolve().parent
summary=[];patients=[]
for seed in [97301,97302,97303]:
 a=json.loads((root/f'repro-trace-{seed}.json').read_text());b=json.loads((root/f'matched-plain-{seed}.json').read_text())
 fields=['generated','received','per_patient','ap_changes','energy','deadline_validation']
 assert all(a[k]==b[k] for k in fields), seed
 for x,y in zip(a['packet_event_csv'],b['packet_event_csv']):assert Path(x).read_bytes()==Path(y).read_bytes()
 delays=[];out_of_order=0;last={};badtime=0
 for path in b['packet_event_csv']:
  with Path(path).open() as f:
   for e in csv.DictReader(f):
    if e['event']!='received':continue
    pid=int(e['patient_id']);s=int(e['sequence']);delay=float(e['server_receive_s'])-float(e['generation_s']);delays.append(delay)
    badtime += delay < 0
    if pid in last and s<last[pid]:out_of_order+=1
    last[pid]=s
 icu=[x for x in b['per_patient'] if x['ward']==11]
 summary.append(dict(seed=seed,observation_duration_s=60,observation_only_identity=True,hospital_generated=b['generated'],hospital_received=b['received'],icu_generated=sum(x['generated'] for x in icu),icu_received=sum(x['received'] for x in icu),weighted_aoi_s=b['priority_weighted_aoi_s'],worst_patient_mean_aoi_s=max(x['mean_aoi_s'] for x in b['per_patient']),icu_peak_s=max(x['peak_aoi_s'] for x in icu),retries=sum(x['retries'] for x in b['per_patient']),mac_final_failures=b['mac_final_failures'],delay_mean_s=float(np.mean(delays)),delay_p99_s=float(np.quantile(delays,.99)),delay_max_s=max(delays),server_sequence_reversals=out_of_order,negative_delays=badtime,ap_changes=b['ap_changes'],deadlines=b['deadline_validation']))
 patients.extend(dict(seed=seed,**{k:v for k,v in r.items() if k!='energy_totals_j'}) for r in b['per_patient'])
 assert badtime==0
with (root/'matched-metrics.json').open('x') as f:json.dump(summary,f,indent=2)
with (root/'matched-per-patient.csv').open('x',newline='') as f:
 w=csv.DictWriter(f,fieldnames=patients[0]);w.writeheader();w.writerows(patients)
print(json.dumps(summary,indent=2))
