from pathlib import Path
import json,sys,csv
root=Path(sys.argv[1]);tag=sys.argv[2]
rows=[]
for seed,pid in [(212430714,23),(920305748,12)]:
 d=json.loads((root/f'{tag}-{seed}/result.json').read_text())
 assert d['duration_s']==600 and len(d['per_patient'])==110
 for r in d['per_patient']:rows.append(dict(seed=seed,**r))
 target=next(r for r in d['per_patient'] if r['patient_id']==pid)
 print(seed,pid,'generated',target['generated'],'received',target['received'], 'worst_mean_s',max(r['mean_aoi_s'] for r in d['per_patient']), 'worst_peak_s',max(r['peak_aoi_s'] for r in d['per_patient']))
 assert all(r['received']>0 for r in d['per_patient']), 'starvation'
 assert max(r['mean_aoi_s'] for r in d['per_patient'])<.450, 'worst mean target'
 assert abs(d['energy']['residual_j'])<1e-6 and d['energy']['unserved_j']==0
assert rows
with (root/f'{tag}-per-patient.csv').open('x',newline='') as f:
 w=csv.DictWriter(f,fieldnames=[k for k in rows[0] if k!='energy_totals_j']);w.writeheader();w.writerows({k:v for k,v in r.items() if k!='energy_totals_j'} for r in rows)
