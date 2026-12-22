from pathlib import Path
import sys,json,collections,math,copy
import numpy as np
sys.path[:0]=['NS-3 Simulation/src','.']
from wardrl.hospital.learning import reward
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
OUT=Path(__file__).resolve().parent
before=json.loads((OUT/'audit-before-v2-97301/policy-observations.json').read_text());after=json.loads((OUT/'audit-after-97301/policy-observations.json').read_text())
assert len(before)==len(after)==330
feature_changes=set();ward_changes=set()
for b,a in zip(before,after):
 assert (b['ward'],b['time_s'])==(a['ward'],a['time_s'])
 for i in np.where(np.any(np.abs(np.array(b['features'])-np.array(a['features']))>1e-8,axis=0))[0]:feature_changes.add(int(i))
 for i in np.where(np.abs(np.array(b['ward_features'])-np.array(a['ward_features']))>1e-8)[0]:ward_changes.add(int(i))
assert not any(r['mismatch'] for r in after)
a=json.loads((OUT/'audit-before-v2-97301/result.json').read_text());b=json.loads((OUT/'audit-after-97301/result.json').read_text());identity={k:a[k]==b[k] for k in ['per_patient','generated','received','ap_changes','energy','deadline_validation']};assert all(identity.values())
reward_rows=json.loads((OUT/'audit-reward-97302/reward-audit.json').read_text());assert reward_rows
x=reward_rows[-1];base=copy.deepcopy(x['current']);counter=copy.deepcopy(base)
for row in base['patients']:
 if row['ward']==11:row['peak_aoi_s']=.4
for row in counter['patients']:
 if row['ward']==11:row['peak_aoi_s']=.9
v1=reward(base,x['previous']);v2=reward(counter,x['previous']);assert v1==v2
sensitivity=json.loads((OUT/'policy-sensitivity-v2.json').read_text())
summary=dict(observation_rows=len(after),before_mismatches=sum(r['mismatch'] for r in before),after_mismatches=0,changed_patient_feature_indices=sorted(feature_changes),changed_ward_feature_indices=sorted(ward_changes),physical_results_identical=identity,chosen_code_counts_before=dict(collections.Counter(r['chosen_code'] for r in before)),chosen_code_counts_after=dict(collections.Counter(r['chosen_code'] for r in after)),mean_combined_entropy=float(np.mean([r['combined_entropy'] for r in after])),reward_kernel_comparisons=len(reward_rows),max_reward_difference=max(abs(r['expected']-r['actual']) for r in reward_rows),synthetic_peak_objective_witness=dict(label='Synthetic schema witness, not a simulator performance result',icu_peak_a_s=.4,icu_peak_b_s=.9,reward_a=v1,reward_b=v2,all_other_fields_equal=True),sensitivity={k:dict(weights_unchanged=v['weights_and_file_unchanged'],geometry_prior=v['geometry_prior'],compatible_actions=v['compatible_actions'],chosen_codes=sorted({x['chosen_code'] for x in v['samples']}),all_gradients_finite=all(all(g is None or math.isfinite(g) for g in x['input_gradient_norms']) for x in v['samples']),max_phase_context_gradient=max(abs(x['phase_context_gradient'] or 0.) for x in v['samples'])) for k,v in sensitivity.items()})
with (OUT/'diagnostic-summary-v2.json').open('x') as f:json.dump(summary,f,indent=2)
# Gate is unchanged, and these bars deliberately show its failures.
gate=json.loads((OUT/'gate/gate.json').read_text());labels=['heuristic',*gate['candidates']];peaks=[gate['heuristic']['max_icu_peak_aoi_ms']]+[v['worst_seed_max_icu_aoi_ms'] for v in gate['candidates'].values()]
fig,axes=plt.subplots(1,2,figsize=(10,4));axes[0].bar(['before','after'],[summary['before_mismatches'],0]);axes[0].set(ylabel='Wrong applied-phase observations',title='Matched observation regression');axes[1].bar(labels,peaks);axes[1].axhline(500,color='red',linestyle='--',label='Unchanged 500 ms target');axes[1].set(ylabel='Worst development ICU peak (ms)');axes[1].tick_params(axis='x',rotation=30);axes[1].legend();fig.tight_layout();fig.savefig(OUT/'observation-fix-and-unchanged-gate-v2.png',dpi=300)
print(json.dumps(summary,indent=2))
