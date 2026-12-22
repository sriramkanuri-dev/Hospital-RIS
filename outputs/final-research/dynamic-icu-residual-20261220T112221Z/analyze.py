from pathlib import Path
import csv,json
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
OUT=Path(__file__).resolve().parent
summary=[];peaks=[];windows=[];timeline=[]
for seed in (97301,97302,97303):
 r=json.loads((OUT/f'before-{seed}.json').read_text())
 trace=json.loads((OUT/f'trace-{seed}.json').read_text())
 diag=json.loads((OUT/f'diagnostic-{seed}.json').read_text())
 for repeated in (trace,diag):
  assert all(r[key]==repeated[key] for key in ('generated','received','per_patient','ap_changes','energy','deadline_validation')), (seed,'diagnostic changes physics')
 raw=[json.loads(l) for l in (OUT/f'diagnostic-{seed}.raw-icu.jsonl').read_text().splitlines()]
 events=[]
 for path in r['packet_event_csv']:
  with Path(path).open(newline='') as f:events.extend(e for e in csv.DictReader(f) if 101<=int(e['patient_id'])<=110)
 with (OUT/f'icu-packets-{seed}.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=events[0]);w.writeheader();w.writerows(events)
 icu=[p for p in r['per_patient'] if p['ward']==11]
 deadlines=r['deadline_validation']['by_patient']
 summary.append(dict(seed=seed,icu_peak_s=max(p['peak_aoi_s'] for p in icu),icu_mean_s=float(np.mean([p['mean_aoi_s'] for p in icu])),
  icu_generated=sum(p['generated'] for p in icu),icu_received=sum(p['received'] for p in icu),
  icu_deadline_matured=sum(deadlines[str(p['patient_id'])]['matured'] for p in icu),
  icu_deadline_violations=sum(deadlines[str(p['patient_id'])]['violations'] for p in icu),
  hospital_generated=r['generated'],hospital_received=r['received'],
  hospital_discretionary_handovers=r['ap_changes']['discretionary'],hospital_forced_handovers=r['ap_changes']['forced'],
  icu_handovers=sum(p['handover_confirmations'] for p in icu),icu_mac_retries=sum(p['retries'] for p in icu),
  icu_mac_final_failures=sum(p['mac_final_failed'] for p in icu)))
 for patient in icu:
  pid=patient['patient_id'];received=sorted([e for e in events if int(e['patient_id'])==pid and e['event']=='received'],key=lambda e:float(e['server_receive_s']))
  latest=1.;peak=0.;peak_event=None;generation=1.
  for e in received:
   rx=float(e['server_receive_s']);gen=float(e['generation_s'])
   if rx-latest>peak:peak=rx-latest;peak_event=e;generation=latest
   latest=max(latest,gen)
  assert 61.25-latest<=peak+1e-7
  assert abs(peak-patient['peak_aoi_s'])<1e-7
  rx=float(peak_event['server_receive_s']);gen=float(peak_event['generation_s']);seq=int(peak_event['sequence'])
  own=[row for row in raw if row['patient_id']==pid]
  associations=sorted({row['last_association_time_s'] for row in own if gen<row['last_association_time_s']<=rx})
  assoc=associations[-1] if associations else None
  disassociations=sorted({row['last_deassociation_time_s'] for row in own if gen<row['last_deassociation_time_s']<= (assoc or rx)})
  deassoc=disassociations[-1] if disassociations else None
  peakrow=dict(seed=seed,patient_id=pid,peak_s=peak,previous_latest_generation_absolute_s=generation,
   received_sequence=seq,sample_generation_absolute_s=gen,server_receive_absolute_s=rx,
   queued_packet_delay_s=rx-gen,cadence_component_s=gen-generation,
   local_scan_start_absolute_s=deassoc,association_absolute_s=assoc,
   wait_before_scan_s=deassoc-gen if deassoc else None,
   scan_to_association_s=assoc-deassoc if assoc and deassoc else None,
   post_association_delivery_s=rx-assoc if assoc else None)
  peaks.append(peakrow)
  for row in own:
   timeline.append(dict(seed=seed,**row))
  for row in raw:
   if generation-.5<=row['time_s']<=rx+.5:
    windows.append(dict(peak_patient=pid,seed=seed,**row))
def write(name,rows):
 fields=list(dict.fromkeys(k for row in rows for k in row))
 with (OUT/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
write('seed-results.csv',summary);write('icu-patient-peaks.csv',peaks)
# Preserve nested structures without stringifying their meanings.
(OUT/'icu-all-patient-timelines.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in timeline))
(OUT/'all-ward-peak-windows.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in windows))
(OUT/'seed-results.json').write_text(json.dumps(summary,indent=2))
worst=[max([p for p in peaks if p['seed']==seed],key=lambda p:p['peak_s']) for seed in (97301,97302,97303)]
(OUT/'worst-peak-events.json').write_text(json.dumps(worst,indent=2))
fig,axes=plt.subplots(3,1,figsize=(10,8),layout='constrained')
for ax,p in zip(axes,worst):
 own=[r for r in timeline if r['seed']==p['seed'] and r['patient_id']==p['patient_id'] and p['previous_latest_generation_absolute_s']-1<=r['time_s']<=p['server_receive_absolute_s']+1]
 ax.plot([r['time_s']-1 for r in own],[r['age_s'] for r in own],'o-',ms=3,label='Server AoI (controller ticks)')
 ax.axhline(.5,color='black',linestyle='--',lw=.8,label='500 ms target')
 for key,label,color in [('sample_generation_absolute_s','Retained sample','#55a868'),('local_scan_start_absolute_s','Local scan starts','#c44e52'),('association_absolute_s','Association','#8172b3'),('server_receive_absolute_s','Server receives','#2878b5')]:
  if p[key] is not None:ax.axvline(p[key]-1,color=color,lw=1,label=label)
 ax.set_title(f"Seed {p['seed']}, patient {p['patient_id']}; event peak {p['peak_s']:.6f} s")
 ax.set_xlabel('Seconds since workload start');ax.set_ylabel('AoI (s)')
axes[0].legend(frameon=False,ncol=3,fontsize=8)
fig.savefig(OUT/'residual-peak-timelines.png',dpi=300)
print(json.dumps(worst,indent=2))
