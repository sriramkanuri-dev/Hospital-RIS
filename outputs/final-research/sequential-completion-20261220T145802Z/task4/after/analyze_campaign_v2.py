from pathlib import Path
import json,csv,collections,bisect,re,math
import numpy as np
from scipy.stats import beta,wilcoxon
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
OUT=Path(__file__).resolve().parent;protocol=json.loads((OUT/'PROTOCOL.json').read_text());metrics=[];patients=[];interruptions=[];identity=[]
for seed in protocol['seeds']:
 pair={}
 for arm in protocol['arms']:
  folder=OUT/'cases'/f'{arm}-{seed}';d=json.loads((folder/'result.json').read_text());pair[arm]=d
  bypid={r['patient_id']:r for r in d['per_patient']};icu=[r for r in d['per_patient'] if r['ward']==11]
  assert len(bypid)==110
  end=d['deadline_validation']['observation_end_s'];gens={};rx={};station_maps={};receives=collections.defaultdict(list)
  for file in d['packet_event_csv']:
   k=re.search(r'channel(\d+)\.csv',file)[1];mapping={}
   for r in csv.DictReader(Path(file).open()):
    pid=int(r['patient_id']);mapping[int(r['station'])]=pid;key=(pid,int(r['sequence']))
    if r['event']=='generated':gens[key]=float(r['generation_s'])
    if r['event']=='received':rx[key]=float(r['server_receive_s']);receives[pid].append(float(r['server_receive_s']))
   station_maps[k]=mapping
  assert len(gens)==d['generated'] and len(rx)==d['received']
  priorities={pid:[(1.,r['base_priority'])] for pid,r in bypid.items()}
  # State at a barrier applies to the following interval. At an exact timestamp
  # tie, retain both possible generation-event orderings as a conservative bound.
  for line in Path(d['patient_trace']).open():
   r=json.loads(line);pid=r['patient_id'];q=priorities[pid]
   if q[-1][1]!=r['priority']:q.append((r['time_s']+1.,r['priority']))
  deadlines={'normal':8.,'moderate':4.,'critical':2.};mlo=mhi=vlo=vhi=ambiguous=0
  for key,g in gens.items():
   changes=priorities[key[0]];ts=[x[0] for x in changes];i=bisect.bisect_right(ts,g+1e-9)-1;options={changes[max(0,i)][1]}
   if i>0 and abs(ts[i]-g)<1e-8:options.add(changes[i-1][1])
   maturity=[g+deadlines[p]<=end+1e-9 for p in options]
   violations=[g+deadlines[p]<=end+1e-9 and (key not in rx or rx[key]>g+deadlines[p]+1e-9) for p in options]
   mlo+=all(maturity);mhi+=any(maturity);vlo+=all(violations);vhi+=any(violations);ambiguous+=len(set(maturity))>1 or len(set(violations))>1
  # Exact ns-3 association state changes, with same-AP repairs kept separate.
  life=[]
  for k,mapping in station_maps.items():
   for r in csv.DictReader((folder/'lifecycle'/f'lifecycle-packet-events-{k}.csv').open()):
    if r['event'] in ['assoc','deassoc']:
     life.append(dict(t=float(r['time_s']),patient_id=mapping[int(r['station'])],event=r['event'],detail=r['detail']))
  life.sort(key=lambda r:r['t']);previous={};down={};windows=[]
  for r in life:
   pid=r['patient_id']
   if r['event']=='deassoc':down.setdefault(pid,(r['t'],previous.get(pid)))
   else:
    if pid in down:
     start,old=down.pop(pid);target=r['detail'];kind='same_ap_reassociation' if old==target else 'unclassified_change'
     if old!=target:
      matching=[x for x in d['ap_change_log'] if x['patient_id']==pid and -.01<=x['time_s']-(r['t']-1.)<=.51]
      if matching:kind=min(matching,key=lambda x:abs(x['time_s']-(r['t']-1.)))['kind']
      elif r['t']-1.<2.:kind='startup'
     windows.append(dict(seed=seed,arm=arm,patient_id=pid,start_s=start,end_s=r['t'],interruption_s=r['t']-start,kind=kind,from_bssid=old,to_bssid=target))
    previous[pid]=r['detail']
  for pid,(start,old) in down.items():windows.append(dict(seed=seed,arm=arm,patient_id=pid,start_s=start,end_s=end,interruption_s=end-start,kind='open_at_cutoff',from_bssid=old,to_bssid=None))
  transition=set()
  grouped=collections.defaultdict(list)
  for key,g in gens.items():grouped[key[0]].append((g,key))
  for w in windows:
   pid=w['patient_id'];rr=sorted(receives[pid]);before=[t for t in rr if t<=w['start_s']];after=[t for t in rr if t>=w['end_s']]
   w['server_delivery_gap_s']=after[0]-before[-1] if before and after else None
   offered=[key for g,key in grouped[pid] if w['start_s']<=g<=w['end_s']];transition.update(offered)
   w['generated_during_interrupt']=len(offered);w['undelivered_at_cutoff']=sum(k not in rx for k in offered)
  interruptions.extend(windows)
  n=sum(r['generated'] for r in icu);k=sum(r['received'] for r in icu);pdr=np.array([r['pdr'] for r in bypid.values()]);ints=[w['interruption_s'] for w in windows if w['kind']!='open_at_cutoff']
  row=dict(seed=seed,arm=arm,hospital_generated=d['generated'],hospital_received=d['received'],hospital_pdr=d['pdr'],icu_generated=n,icu_received=k,icu_pdr=k/n,icu_cp95_lower=float(beta.ppf(.025,k,n-k+1)) if k else 0.,weighted_aoi_ms=d['priority_weighted_aoi_s']*1e3,icu_mean_aoi_ms=float(np.mean([r['mean_aoi_s'] for r in icu]))*1e3,icu_max_aoi_ms=max(r['peak_aoi_s'] for r in icu)*1e3,worst_patient_mean_ms=max(r['mean_aoi_s'] for r in bypid.values())*1e3,starved=sum(r['received']==0 for r in bypid.values()),pdr_jain=float(pdr.sum()**2/(len(pdr)*sum(pdr**2))),startup=d['ap_changes']['startup'],discretionary=d['ap_changes']['discretionary'],forced=d['ap_changes']['forced'],deadline_matured_lower=mlo,deadline_matured_upper=mhi,deadline_violations_lower=vlo,deadline_violations_upper=vhi,deadline_rate_upper=vhi/max(1,mlo),deadline_boundary_ambiguous=ambiguous,transition_generated=len(transition),transition_undelivered_at_cutoff=sum(k not in rx for k in transition),l2_interruptions=len(windows),l2_interruption_max_s=max(ints,default=0.),l2_interruption_p95_s=float(np.quantile(ints,.95)) if ints else 0.,l2_open_at_cutoff=sum(w['kind']=='open_at_cutoff' for w in windows),same_ap_reassociations=sum(w['kind']=='same_ap_reassociation' for w in windows),mac_final_failures=d['mac_final_failures'],retries=sum(r['retries'] for r in bypid.values()),missing_ba_delba_responses=d.get('missing_ba_delba_responses',0),orphaned_mpdu_releases=d.get('orphaned_mpdu_releases',0),energy_spent_j=d['energy']['spent_j'],ledger_residual_j=d['energy']['residual_j'])
  metrics.append(row);patients.extend(dict(seed=seed,arm=arm,**{k:v for k,v in r.items() if k!='energy_totals_j'}) for r in bypid.values())
 assert pair['heuristic']['dynamic_scenario']==pair['hybrid']['dynamic_scenario'],seed
 assert all(a['base_priority']==b['base_priority'] for a,b in zip(pair['heuristic']['per_patient'],pair['hybrid']['per_patient']))
 identity.append(dict(seed=seed,exogenous_events_identical=True,base_priorities_identical=True))
summary={}
for arm in protocol['arms']:
 rows=[r for r in metrics if r['arm']==arm];k=sum(r['icu_received'] for r in rows);n=sum(r['icu_generated'] for r in rows)
 summary[arm]=dict(seeds=len(rows),icu_received=k,icu_generated=n,icu_pdr=k/n,icu_cp95_lower=float(beta.ppf(.025,k,n-k+1)),discretionary=sum(r['discretionary'] for r in rows),startup=sum(r['startup'] for r in rows),forced=sum(r['forced'] for r in rows),weighted_aoi_ms=float(np.mean([r['weighted_aoi_ms'] for r in rows])),icu_mean_aoi_ms=float(np.mean([r['icu_mean_aoi_ms'] for r in rows])),max_icu_aoi_ms=max(r['icu_max_aoi_ms'] for r in rows),worst_patient_mean_ms=max(r['worst_patient_mean_ms'] for r in rows),starved_patient_cases=sum(r['starved'] for r in rows),max_deadline_rate_upper=max(r['deadline_rate_upper'] for r in rows),transition_generated=sum(r['transition_generated'] for r in rows),transition_undelivered=sum(r['transition_undelivered_at_cutoff'] for r in rows),max_l2_interruption_s=max(r['l2_interruption_max_s'] for r in rows))
a=summary['heuristic']['discretionary'];b=summary['hybrid']['discretionary'];assert a>0
summary['comparison']=dict(baseline_nonzero=True,discretionary_reduction=1-b/a,required_reduction=.5)
paired={};rng=np.random.default_rng(20261220)
for field in ['weighted_aoi_ms','icu_max_aoi_ms','icu_pdr','discretionary']:
 x=np.array([next(r[field] for r in metrics if r['seed']==seed and r['arm']=='heuristic') for seed in protocol['seeds']])
 y=np.array([next(r[field] for r in metrics if r['seed']==seed and r['arm']=='hybrid') for seed in protocol['seeds']])
 diff=y-x;boot=np.mean(diff[rng.integers(0,len(diff),(10000,len(diff)))],axis=1)
 paired[field]=dict(hybrid_minus_heuristic_mean=float(np.mean(diff)),paired_seed_bootstrap95=list(np.quantile(boot,[.025,.975])),wilcoxon_p=float(wilcoxon(y,x).pvalue) if np.any(diff) else 1.)
summary['paired_comparisons']=paired
summary['comparison']['handover_rule_met']=1-b/a>=.5 and paired['discretionary']['wilcoxon_p']<.05

for name,rows in [('per-seed.csv',metrics),('per-patient.csv',patients),('interruptions.csv',interruptions)]:
 with (OUT/name).open('x',newline='') as f:
  w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
for name,data in [('summary.json',summary),('per-seed.json',metrics),('matched-exogenous-identity.json',identity)]:
 with (OUT/name).open('x') as f:json.dump(data,f,indent=2)
fig,axes=plt.subplots(1,2,figsize=(9,4))
for arm,marker in [('heuristic','o'),('hybrid','x')]:
 rows=[r for r in metrics if r['arm']==arm];axes[0].scatter([r['discretionary'] for r in rows],[r['icu_max_aoi_ms'] for r in rows],label=arm,marker=marker);axes[1].scatter([r['weighted_aoi_ms'] for r in rows],[r['icu_pdr']*100 for r in rows],label=arm,marker=marker)
axes[0].axhline(500,color='red',linestyle='--');axes[0].set(xlabel='Discretionary handovers',ylabel='Maximum ICU AoI (ms)');axes[1].set(xlabel='Weighted AoI (ms)',ylabel='ICU PDR (%)');axes[0].legend();axes[1].legend();fig.tight_layout();fig.savefig(OUT/'dynamic-joint-endpoints.png',dpi=300)
print(json.dumps(summary,indent=2))
