from pathlib import Path
import json,csv,collections,hashlib,sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
root=Path(__file__).resolve().parent
summary=[];patients=[];diagnostics=[]
for phase in ['before','after']:
 for seed,pid in [(212430714,23),(920305748,12)]:
  folder=root/f'{phase}-{seed}'
  d=json.loads((folder/'result.json').read_text())
  old=Path('outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/icu-reliability-20261220T060629Z/held')/f'geo-stable-{seed}.json'
  historic=json.loads(old.read_text())
  identity=all(d[k]==historic[k] for k in ['per_patient','generated','received','priority_weighted_aoi_s']) if phase=='before' else None
  icu=[r for r in d['per_patient'] if r['ward']==11]
  r=next(r for r in d['per_patient'] if r['patient_id']==pid)
  summary.append(dict(phase=phase,seed=seed,affected_patient=pid,affected_generated=r['generated'],affected_received=r['received'],worst_patient_mean_s=max(x['mean_aoi_s'] for x in d['per_patient']),worst_patient_peak_s=max(x['peak_aoi_s'] for x in d['per_patient']),hospital_generated=d['generated'],hospital_received=d['received'],icu_generated=sum(x['generated'] for x in icu),icu_received=sum(x['received'] for x in icu),icu_peak_s=max(x['peak_aoi_s'] for x in icu),weighted_aoi_s=d['priority_weighted_aoi_s'],mac_final_failures=d['mac_final_failures'],association_repairs=d.get('association_consistency_repairs',0),wall_s=d['wall_s'],ledger_residual_j=d['energy']['residual_j'],historical_per_patient_identity=identity,deadlines=d.get('deadline_validation')))
  for row in d['per_patient']:
   patients.append(dict(phase=phase,seed=seed,**{k:v for k,v in row.items() if k!='energy_totals_j'}))
  traces=[]
  with (folder/'patients.jsonl').open() as f:
   for line in f:
    row=json.loads(line)
    if row['patient_id']==pid:traces.append(row)
  events=[]
  for fname in d['packet_event_csv']:
   with Path(fname).open() as f:
    events.extend(x for x in csv.DictReader(f) if int(x['patient_id'])==pid)
  with (root/f'{phase}-{seed}-affected-packet-events.csv').open('x',newline='') as f:
   w=csv.DictWriter(f,fieldnames=events[0]);w.writeheader();w.writerows(events)
  (root/f'{phase}-{seed}-affected-patient-trace.json').write_text(json.dumps(traces,indent=2))
  diagnostics.append(dict(phase=phase,seed=seed,patient_id=pid,packet_event_counts=dict(collections.Counter(x['event'] for x in events)),ap_absent_ticks=sum(x['ap_has_station']==0 for x in traces),trace_ticks=len(traces),cap_drops=traces[-1]['packet_cap_drops_total'],queue_drops=traces[-1]['queue_dropped_total'],queue_expired=traces[-1]['queue_expired_total'],initial_trace=traces[:4],first_receive_event=next((x for x in events if x['event']=='received'),None)))
(root/'summary.json').write_text(json.dumps(summary,indent=2));(root/'diagnostics.json').write_text(json.dumps(diagnostics,indent=2))
for fname,rows in [('summary.csv', [{k:v for k,v in x.items() if k!='deadlines'} for x in summary]),('per-patient.csv',patients)]:
 with (root/fname).open('x',newline='') as f:
  w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
fig,ax=plt.subplots(figsize=(7,4))
for i,seed in enumerate([212430714,920305748]):
 for phase,style in [('before','--'),('after','-')]:
  rows=json.loads((root/f'{phase}-{seed}-affected-patient-trace.json').read_text())
  ax.plot([x['time_s'] for x in rows],[x['aoi_s'] for x in rows],style,label=f'{seed} {phase}',alpha=.8)
ax.set(xlabel='Simulation time (s)',ylabel='Affected patient server AoI (s)',title='Matched 600 s starvation recovery (ns-3)');ax.legend();fig.tight_layout();fig.savefig(root/'patient-starvation-recovery.png',dpi=300);plt.close(fig)
print(json.dumps(summary,indent=2))
assert all(x['historical_per_patient_identity'] for x in summary if x['phase']=='before')
assert all(x['received']>0 and x['mean_aoi_s']<.45 for x in patients if x['phase']=='after')
assert all(x['priority']==x['base_priority'] for x in patients)
print('PASS: reproduced both historical failures exactly; all 220 repaired patient cases receive packets and meet worst-mean target; exogenous priorities preserved')
