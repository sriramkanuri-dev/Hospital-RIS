from pathlib import Path
import csv, json, math
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.stats import t
OUT=Path(__file__).resolve().parent
rows=[]; transition_rows=[]; icu_losses=[]
for scenario in ('static','dynamic'):
    seeds=(71001,71002,71003) if scenario=='static' else (97301,97302,97303)
    arms=('heuristic','learned','hybrid') if scenario=='static' else ('heuristic','hybrid','live-hybrid')
    for seed in seeds:
        for arm in arms:
            path=OUT/f'{scenario}-{arm}-{seed}.json'
            if scenario == 'dynamic' and seed == 97303 and arm != 'live-hybrid':
                path=OUT/f'dynamic-postfix-{arm}-{seed}.json'
            r=json.loads(path.read_text()); icu=[p for p in r['per_patient'] if p['ward']==11]
            transitions={}
            for change in r['ap_change_log']:
                transitions.setdefault(change['patient_id'],[]).append(float(change['time_s'])+1.)
            generated={}; received={}
            for event_path in r['packet_event_csv']:
                with Path(event_path).open(newline='') as f:
                    for event in csv.DictReader(f):
                        pid=int(event['patient_id']); key=(pid,int(event['sequence']))
                        if event['event']=='generated': generated[key]=float(event['generation_s'])
                        if event['event']=='received': received[key]=float(event['server_receive_s'])
            window_keys=[key for key,gen in generated.items() if any(abs(gen-at)<=.5 for at in transitions.get(key[0],[]))]
            window_lost=sum(key not in received for key in window_keys)
            transition_rows.append(dict(scenario=scenario,arm=arm,seed=seed,confirmed_tick_transitions=len(r['ap_change_log']),
                generated_in_transition_windows=len(window_keys),undelivered_in_transition_windows=window_lost,
                note='union of +/-0.5s windows around first tick observing confirmed association; not an exact L2 interruption measurement'))
            icu_ids={p['patient_id'] for p in icu}
            for key,gen in generated.items():
                if key[0] in icu_ids and key not in received:
                    icu_losses.append(dict(scenario=scenario,arm=arm,seed=seed,patient_id=key[0],sequence=key[1],generation_s=gen))
            changes=r['ap_changes']
            rows.append(dict(scenario=scenario,arm=arm,seed=seed,generated=r['generated'],received=r['received'],
                icu_generated=sum(p['generated'] for p in icu),icu_received=sum(p['received'] for p in icu),
                icu_peak_ms=max(p['peak_aoi_s'] for p in icu)*1000,
                weighted_aoi_ms=r['priority_weighted_aoi_s']*1000,
                worst_patient_mean_ms=max(p['mean_aoi_s'] for p in r['per_patient'])*1000,
                deadline_matured=r['deadline_validation']['counts']['matured_packets'],
                deadline_violations=r['deadline_validation']['counts']['deadline_violations'],
                forced_handovers=changes['forced'],discretionary_handovers=changes['discretionary'],
                mac_final_failures=r['mac_final_failures'],spent_j=r['energy']['spent_j'],
                ledger_residual_j=r['energy']['residual_j'],transition_generated=len(window_keys),transition_lost=window_lost))
def write_csv(name,data):
    if not data:
        (OUT/name).write_text('No events\n'); return
    with (OUT/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=data[0]);w.writeheader();w.writerows(data)
write_csv('per-seed-results.csv',rows);write_csv('transition-window-counts.csv',transition_rows);write_csv('icu-undelivered-sequences.csv',icu_losses)
summary=[]
for scenario in ('static','dynamic'):
    for arm in sorted({r['arm'] for r in rows if r['scenario']==scenario}):
        subset=[r for r in rows if r['scenario']==scenario and r['arm']==arm]
        item=dict(scenario=scenario,arm=arm,seeds=[r['seed'] for r in subset])
        for key in ('icu_peak_ms','weighted_aoi_ms','mac_final_failures','spent_j','forced_handovers','discretionary_handovers'):
            values=np.array([r[key] for r in subset]); mean=float(values.mean());half=float(t.ppf(.975,len(values)-1)*values.std(ddof=1)/math.sqrt(len(values)))
            item[key]={'mean':mean,'seed_mean_t95':[mean-half,mean+half],'worst_seed':float(values.max())}
        for prefix in ('','icu_'):
            n=sum(r[prefix+'generated'] for r in subset);k=sum(r[prefix+'received'] for r in subset);z=1.959963984540054; ph=k/n
            lower=(ph+z*z/(2*n)-z*math.sqrt(ph*(1-ph)/n+z*z/(4*n*n)))/(1+z*z/n)
            item[prefix+'delivery']={'received':k,'generated':n,'pdr':ph,'packet_wilson_lower95':lower}
        summary.append(item)
(OUT/'study-statistics.json').write_text(json.dumps(summary,indent=2))
plt.rcParams.update({'font.size':10})
fig,axes=plt.subplots(1,3,figsize=(12,4),layout='constrained')
for ax,key,label in zip(axes,('icu_peak_ms','mac_final_failures','spent_j'),('Maximum ICU AoI (ms)','MAC final failures','Modeled sensor energy (J)')):
    arms=['heuristic','learned','hybrid']; groups=[[r[key] for r in rows if r['scenario']=='static' and r['arm']==arm] for arm in arms]
    ax.bar(arms,[np.mean(g) for g in groups],color=['#2878b5','#c44e52','#55a868'])
    for i,g in enumerate(groups): ax.scatter([i]*len(g),g,color='black',s=12,zorder=3)
    ax.set_ylabel(label);ax.spines[['top','right']].set_visible(False)
axes[0].axhline(500,color='black',linestyle='--',linewidth=1)
fig.suptitle('Static development seeds 71001–71003; 110 beds, 60 s per run')
fig.savefig(OUT/'static-controller-comparison.png',dpi=300);plt.close(fig)
fig,axes=plt.subplots(1,3,figsize=(12,4),layout='constrained')
for arm,color in [('heuristic','#2878b5'),('hybrid','#55a868'),('live-hybrid','#8172b3')]:
    subset=[r for r in rows if r['scenario']=='dynamic' and r['arm']==arm]
    for ax,key,label in zip(axes,('discretionary_handovers','icu_peak_ms','transition_lost'),('Discretionary handovers','Maximum ICU AoI (ms)','Undelivered packets in transition windows')):
        ax.plot([r['seed'] for r in subset],[r[key] for r in subset],'o-',label=arm,color=color)
        ax.set_ylabel(label);ax.set_xlabel('Development seed');ax.ticklabel_format(axis='x',style='plain',useOffset=False)
        ax.set_xticks([97301,97302,97303])
axes[0].legend(frameon=False);fig.savefig(OUT/'dynamic-handover-comparison.png',dpi=300);plt.close(fig)
print(json.dumps(summary,indent=2))
