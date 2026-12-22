import csv,json,math,statistics
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
run=Path(__file__).resolve().parents[1]; out=run/'controller-comparisons'
seeds=(98831,98832,98833); arms=('heuristic','frozen-best')
rows=[]; patient_rows=[]; miss_rows=[]; aoi_rows=[]
def fmean(v): return statistics.fmean(v) if v else float('nan')
for seed in seeds:
  for arm in arms:
    base=out/f'{arm}-s{seed}'
    result=json.loads(base.with_suffix('.json').read_text())
    per={int(p['patient_id']):p for p in result['per_patient']}
    ICU={pid:p for pid,p in per.items() if p['ward']==11}
    deadline=result['deadline_validation']['counts']
    ap=result.get('ap_changes',{})
    # stream event pairs by patient and application sequence
    generated={};received={}
    for file in result.get('packet_event_csv',[]):
      with Path(file).open(newline='') as fh:
        for event in csv.DictReader(fh):
          key=(int(event['patient_id']),int(event['sequence']))
          if event['event']=='generated': generated.setdefault(key,float(event['generation_s']))
          elif event['event']=='received': received[key]=min(received.get(key,float('inf')),float(event['server_receive_s']))
    missing=set(generated)-set(received)
    missing_by_pid={}
    for pid,seq in missing: missing_by_pid.setdefault(pid,[]).append(seq)
    for pid,p in ICU.items():
      patient_rows.append({'seed':seed,'arm':arm,'patient_id':pid,'priority':p['priority'],
        'generated':p['generated'],'received':p['received'],'lost':p['generated']-p['received'],
        'pdr':p['pdr'],'mean_aoi_ms':1000*p['mean_aoi_s'],'peak_aoi_ms':1000*p['peak_aoi_s'],
        'mac_final_failed':p['mac_final_failed'],'retries':p['retries'],'queue_expired':p['queue_expired'],
        'queue_dropped':p['queue_dropped'],'arp_dropped':p.get('arp_dropped'),
        'ip_dropped':p.get('ip_dropped'),'assoc_events':p['assoc_events'],
        'deassoc_events':p['deassoc_events'],'battery_final_j':p['battery_final_j'],
        'energy_spent_j':p['energy_totals_j']['spent_j']})
      for seq in sorted(missing_by_pid.get(pid,[])):
        reason=('arp/ip drop counter nonzero' if (p.get('arp_dropped') or 0)+(p.get('ip_dropped') or 0)>0
                else 'queue drop/expiry counter nonzero' if (p['queue_dropped']+p['queue_expired'])>0
                else 'station MAC final-failure counter nonzero; sequence-level MAC mapping unavailable'
                     if p['mac_final_failed']>0 else
                     'no unique drop-layer attribution in exported counters')
        miss_rows.append({'seed':seed,'arm':arm,'patient_id':pid,'priority':p['priority'],
          'sequence':seq,'generation_s':generated[(pid,seq)],'eventual_server_receive':False,
          'mac_final_failures_station_total':p['mac_final_failed'],'mac_retries_station_total':p['retries'],
          'queue_expired_station_total':p['queue_expired'],'queue_dropped_station_total':p['queue_dropped'],
          'arp_dropped_station_total':p.get('arp_dropped'),'ip_dropped_station_total':p.get('ip_dropped'),
          'association_events_station_total':p['assoc_events'],'loss_attribution':reason})
    for line in base.with_suffix('.patients.jsonl').open():
      tick=json.loads(line)
      if tick['ward']==11:
        aoi_rows.append({k:tick.get(k) for k in ('time_s','patient_id','priority','aoi_s','latest_generation_s',
          'ap_id','ap_available','requested_ap_id','handover_confirmations','mac_final_failed_total',
          'mac_retries_total','queue_packets','queue_dropped_total','queue_expired_total',
          'arp_dropped_total','ip_dropped_total','mean_sinr_linear_tick','tx_power_dbm','ris_code',
          'sampling_interval_s','battery_j') } | {'seed':seed,'arm':arm})
    icu_gen=sum(p['generated'] for p in ICU.values()); icu_rx=sum(p['received'] for p in ICU.values())
    total_energy=[p['energy_totals_j']['spent_j']/60*1000 for p in per.values()]
    rows.append({'seed':seed,'arm':arm,'weighted_aoi_ms':1000*result['priority_weighted_aoi_s'],
      'icu_mean_aoi_ms':1000*fmean([p['mean_aoi_s'] for p in ICU.values()]),
      'icu_max_instant_aoi_ms':1000*max(p['peak_aoi_s'] for p in ICU.values()),
      'worst_patient_mean_aoi_ms':1000*max(p['mean_aoi_s'] for p in per.values()),
      'hospital_pdr':result['pdr'],'icu_generated':icu_gen,'icu_received':icu_rx,'icu_pdr':icu_rx/max(1,icu_gen),
      'deadline_matured':deadline.get('matured_packets'),'deadline_violations':deadline.get('deadline_violations'),
      'deadline_violation_rate':deadline.get('violation_rate'),'startup_handover_changes':ap.get('startup',0),
      'forced_failover_changes':ap.get('forced',0),'discretionary_handovers':ap.get('discretionary',0),
      'max_sensor_power_mw':max(total_energy),'mean_sensor_power_mw':fmean(total_energy),
      'min_battery_j':result['energy']['battery_final_min_j'],'energy_residual_j':result['energy']['residual_j'],
      'mac_final_failures':result['mac_final_failures'],'mac_failed_attempts':result['mac_failed_attempts_all_frames'],
      'dynamic_ap_failures':len((result.get('dynamic_scenario') or {}).get('ap_failure_events',[])),
      'wall_s':result['wall_s'],'simulated_s_per_wall_s':result['simulated_s_per_wall_s']})
for name, data in [('matched-diagnostic.csv',rows),('icu-patient-summary.csv',patient_rows),
                   ('missing-icu-packets.csv',miss_rows),('icu-continuous-traces.csv',aoi_rows)]:
  path=run/'patient-diagnostics'/name if name.startswith(('icu-','missing')) else run/'controller-comparisons'/name
  path.parent.mkdir(parents=True,exist_ok=True)
  if data:
    with path.open('w',newline='') as fh:
      w=csv.DictWriter(fh,fieldnames=list(data[0].keys()));w.writeheader();w.writerows(data)
summary={'protocol':'Three paired development seeds, matched dynamic 110-bed configuration. Descriptive diagnostic only; not held-out inference or superiority evidence.',
        'seeds':list(seeds),'metric_summary':{},'paired_differences_mahdrl_minus_heuristic':{},
        'handover_reduction':None,'runs':rows}
for metric in ('weighted_aoi_ms','icu_mean_aoi_ms','icu_max_instant_aoi_ms','worst_patient_mean_aoi_ms',
               'hospital_pdr','icu_pdr','deadline_violation_rate','max_sensor_power_mw','mean_sensor_power_mw',
               'discretionary_handovers'):
  summary['metric_summary'][metric]={}
  for arm in arms:
    v=[r[metric] for r in rows if r['arm']==arm]
    summary['metric_summary'][metric][arm]={'mean':fmean(v),'sd':statistics.stdev(v) if len(v)>1 else None,
      'min':min(v),'max':max(v)}
  a={r['seed']:r[metric] for r in rows if r['arm']=='heuristic'}
  b={r['seed']:r[metric] for r in rows if r['arm']=='frozen-best'}
  dif=[b[s]-a[s] for s in seeds]
  summary['paired_differences_mahdrl_minus_heuristic'][metric]={'per_seed':dif,'mean':fmean(dif)}
h=sum(r['discretionary_handovers'] for r in rows if r['arm']=='heuristic')
m=sum(r['discretionary_handovers'] for r in rows if r['arm']=='frozen-best')
summary['handover_reduction']={'heuristic_discretionary_total':h,'mahdrl_discretionary_total':m,
  'reduction_fraction':1-m/h if h else None,'baseline_nonzero':h>0,
  'interpretation':'Counts are confirmed discretionary AP changes from the matched dynamic scenario; startup and forced changes reported separately.'}
summary['statistical_note']='n=3 development seeds only. No confirmatory p-values or superiority claims. Seeds are not reused for tuning beyond this diagnostic; any later final evaluation requires new held-out seeds.'
(run/'statistics/matched-diagnostic-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
with (run/'statistics/matched-diagnostic-summary.csv').open('w',newline='') as fh:
  w=csv.DictWriter(fh,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
# Publication-style descriptive panels, data are the matched run outputs above.
plt.rcParams.update({'font.size':9,'axes.spines.top':False,'axes.spines.right':False})
labels=['Heuristic','Frozen MAHDRL']; colors=['#3973ac','#bf5b35']
metrics=[('weighted_aoi_ms','Priority-weighted AoI (ms)',1),
         ('hospital_pdr','Hospital PDR (%)',100),
         ('icu_pdr','ICU PDR (%)',100),
         ('icu_max_instant_aoi_ms','Maximum instantaneous ICU AoI (ms)',1),
         ('deadline_violation_rate','Packet deadline violations (%)',100),
         ('discretionary_handovers','Confirmed discretionary AP changes (count)',1)]
fig,axs=plt.subplots(2,3,figsize=(11,6.4),layout='constrained')
for ax,(key,title,mult) in zip(axs.flat,metrics):
  for i,arm in enumerate(arms):
    vals=[r[key]*mult for r in rows if r['arm']==arm]
    ax.scatter([i]*len(vals),vals,color=colors[i],s=28,zorder=3,alpha=.9)
    mean=fmean(vals); ax.plot([i-.15,i+.15],[mean,mean],color=colors[i],lw=2)
  ax.set_xticks([0,1],labels);ax.set_title(title);ax.grid(axis='y',alpha=.2)
  if key.endswith('pdr'):ax.axhline(99 if key=='hospital_pdr' else 99.99,color='#555',ls='--',lw=1,label='Target')
  elif key=='weighted_aoi_ms':ax.axhline(400,color='#555',ls='--',lw=1,label='Target')
  elif key=='icu_max_instant_aoi_ms':ax.axhline(500,color='#555',ls='--',lw=1,label='Target')
  elif key=='deadline_violation_rate':ax.axhline(1,color='#555',ls='--',lw=1,label='Target')
  if ax.get_legend_handles_labels()[0]:ax.legend(frameon=False,fontsize=8)
fig.suptitle('Matched dynamic 110-bed diagnostic (3 development seeds; mean bars and per-seed points)')
fig.savefig(run/'graphs/matched-controller-diagnostic.png',dpi=300,bbox_inches='tight')
print(json.dumps({'rows':len(rows),'ICU_missing_packets':len(miss_rows),'handover_reduction':summary['handover_reduction'],
 'statistics':str(run/'statistics/matched-diagnostic-summary.json'),
 'patient_diagnostics':str(run/'patient-diagnostics/missing-icu-packets.csv')},indent=2))
