import csv,json,statistics
from pathlib import Path
run=Path(__file__).resolve().parents[1]
root=Path('/home/ideapad/Documents/CNNP/PROJECT')
out=run/'controller-comparisons'
seeds=(98831,98832,98833)
rows=[]
for seed in seeds:
    pair={}
    for arm in ('heuristic','frozen-best'):
        path=out/f'{arm}-s{seed}.json'
        result=json.loads(path.read_text())
        pair[arm]=result
        icu=[p for p in result['per_patient'] if p['priority']=='critical' and p['ward']==11]
        # ICU identification is by actual ward ID 11; priority remains Critical.
        dl=result.get('deadline_validation',{}).get('counts',{})
        rows.append({'seed':seed,'arm':arm,'weighted_aoi_ms':1000*result['priority_weighted_aoi_s'],
          'icu_mean_aoi_ms':1000*statistics.fmean(p['mean_aoi_s'] for p in icu),
          'icu_max_instant_aoi_ms':1000*max(p['peak_aoi_s'] for p in icu),
          'hospital_pdr':result['pdr'],
          'icu_generated':sum(p['generated'] for p in icu),
          'icu_received':sum(p['received'] for p in icu),
          'icu_pdr':sum(p['received'] for p in icu)/max(1,sum(p['generated'] for p in icu)),
          'deadline_matured':dl.get('matured_packets'),
          'deadline_violations':dl.get('deadline_violations'),
          'deadline_violation_rate':dl.get('violation_rate'),
          'confirmed_handover_count':sum(result.get('ap_changes',{}).values()),
          'dynamic_failure_events':(result.get('dynamic_scenario') or {}).get('ap_failure_events'),
          'energy_residual_j':result['energy']['residual_j'],
          'wall_s':result['wall_s'],'simulated_s_per_wall_s':result['simulated_s_per_wall_s']})
for suffix in ('json','csv'):
    p=run/'controller-comparisons'/f'matched-diagnostic.{suffix}'
    if suffix=='json':
        payload={'protocol':{'config':'dynamic-20261214 110-bed/ICU, 23 AP, 11 shared RIS, 50 J, charger off, 60 simulated seconds, priority-adaptive sampling, 3 reused channels, receiver-aware TPC, same seed pairs; development only','seeds':list(seeds),'controller_arms':['heuristic','frozen best.pt'],'checkpoint_sha256':__import__('hashlib').sha256((root/'outputs/guided-experiments-10000/icu-110-candidate/best.pt').read_bytes()).hexdigest(),'no_training':True},'runs':rows}
        p.write_text(json.dumps(payload,indent=2)+'\n')
    else:
        with p.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
print(json.dumps({'runs':len(rows),'summary_csv':str(run/'controller-comparisons/matched-diagnostic.csv')},indent=2))
