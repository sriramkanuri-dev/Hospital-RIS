from pathlib import Path
import json,csv,numpy as np
from scipy.stats import beta
OUT=Path(__file__).resolve().parent;protocol=json.loads((OUT/'PROTOCOL.json').read_text());rows=[];patients=[]
for seed in protocol['final_reserved_seeds']:
 d=json.loads((OUT/'held-reference'/str(seed)/'result.json').read_text());assert d['duration_s']==600 and len(d['per_patient'])==110
 icu=[p for p in d['per_patient'] if p['ward']==11];n=sum(p['generated'] for p in icu);k=sum(p['received'] for p in icu)
 rows.append(dict(seed=seed,hospital_generated=d['generated'],hospital_received=d['received'],icu_generated=n,icu_received=k,icu_pdr=k/n,icu_cp95_lower=float(beta.ppf(.025,k,n-k+1)),icu_peak_ms=max(p['peak_aoi_s'] for p in icu)*1000,weighted_aoi_ms=d['priority_weighted_aoi_s']*1000,worst_patient_mean_ms=max(p['mean_aoi_s'] for p in d['per_patient'])*1000,starved=sum(p['received']==0 for p in d['per_patient']),deadline_counts=d['deadline_validation']['counts'],energy=d['energy'],wall_s=d['wall_s']))
 patients.extend(dict(seed=seed,**{k:v for k,v in p.items() if k!='energy_totals_j'}) for p in d['per_patient'])
 assert all(p['base_priority']==p['priority'] for p in d['per_patient'])
n=sum(r['icu_generated'] for r in rows);k=sum(r['icu_received'] for r in rows)
summary=dict(controller='unchanged heuristic reference only; no eligible learned candidate',seeds=protocol['final_reserved_seeds'],duration_s=600,icu_received=k,icu_generated=n,icu_pdr=k/n,icu_cp95_two_sided_lower=float(beta.ppf(.025,k,n-k+1)),max_icu_peak_ms=max(r['icu_peak_ms'] for r in rows),worst_patient_mean_ms=max(r['worst_patient_mean_ms'] for r in rows),weighted_aoi_ms=float(np.mean([r['weighted_aoi_ms'] for r in rows])),starved=sum(r['starved'] for r in rows),evidence_boundary='Static packet simulation, modeled energy; binomial CI ignores packet dependence; 3 seeds only; no MAHDRL qualification')
with (OUT/'held-reference-summary.json').open('x') as f:json.dump(dict(summary=summary,per_seed=rows),f,indent=2)
with (OUT/'held-reference-per-patient.csv').open('x',newline='') as f:
 w=csv.DictWriter(f,fieldnames=patients[0]);w.writeheader();w.writerows(patients)
print(json.dumps(summary,indent=2))
