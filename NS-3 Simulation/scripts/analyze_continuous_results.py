#!/usr/bin/env python3
"""Summarize measured persistent ns-3 results and six-hour energy roll-forward."""
from pathlib import Path
import csv,json,math,statistics,sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent))
from wardrl.hospital.settings import HospitalSettings
OUT=ROOT/'results/continuous-improvements'; FIG=ROOT/'graphs/continuous-improvements'
DATA=OUT/'validated-v2'; DATA.mkdir(parents=True,exist_ok=True)
FIG.mkdir(parents=True,exist_ok=True)


def wilson(k,n,z=1.959963984540054):
    if not n:return (0.,1.)
    p=k/n; den=1+z*z/n; center=(p+z*z/(2*n))/den
    half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return max(0.,center-half),min(1.,center+half)


def family(pattern,label):
    rows=[]
    for path in sorted(DATA.glob(pattern)):
        if path.stem.endswith('-live'): continue
        d=json.loads(path.read_text());m=d['event_summary'];n=m['generated'];k=m['received']
        sim=HospitalSettings.load(d['config']).simulation(int(d['seed']))
        ward_of={bed.id:ward.id for ward in sim.topology.wards for bed in ward.beds}
        patients=m['per_station']
        def cohort(rows):
            return {'mean_aoi_ms':1000*statistics.mean(x['mean_aoi_s'] for x in rows),
                'pdr':sum(x['received'] for x in rows)/max(1,sum(x['generated'] for x in rows)),
                'worst_mean_aoi_ms':1000*max(x['mean_aoi_s'] for x in rows),
                'max_peak_ms':1000*max(x['peak_aoi_s'] for x in rows)}
        icu=cohort([p for p in patients if ward_of.get(int(p['station']))==11])
        general=cohort([p for p in patients if ward_of.get(int(p['station']))!=11])
        icu_rows=[p for p in patients if ward_of.get(int(p['station']))==11]
        icu_n=sum(p['generated'] for p in icu_rows);icu_k=sum(p['received'] for p in icu_rows)
        icu_lo,icu_hi=wilson(icu_k,icu_n)
        rows.append({'file':path.name,'seed':d['seed'],'label':label,'generated':n,'received':k,
            'pdr':m['pdr'],'weighted_aoi_ms':1000*m['priority_weighted_mean_aoi_s'],
            'mean_aoi_ms':1000*m['mean_server_aoi_s'],'max_aoi_ms':1000*m['maximum_instantaneous_aoi_s'],
            'worst_patient_mean_aoi_ms':1000*max(p['mean_aoi_s'] for p in patients),
            'icu_mean_aoi_ms':icu['mean_aoi_ms'],'icu_pdr':icu['pdr'],
            'icu_generated':icu_n,'icu_received':icu_k,'icu_pdr_wilson_95_low':icu_lo,'icu_pdr_wilson_95_high':icu_hi,
            'icu_worst_patient_mean_aoi_ms':icu['worst_mean_aoi_ms'],'icu_peak_aoi_max_ms':icu['max_peak_ms'],
            'general_mean_aoi_ms':general['mean_aoi_ms'],'general_pdr':general['pdr'],
            'general_worst_patient_mean_aoi_ms':general['worst_mean_aoi_ms'],
            'net_energy_j':d['energy_ledger']['net_energy_j'],'duration_s':d['duration_s'],
            'control_ticks':d.get('control_ticks',len(d.get('controller_trace',[])))})
    return rows

families=[('fixed17dbm-i250ms-seed881*.json','Fixed 17 dBm, 250 ms'),
 ('fixed16dbm-i250ms-seed881*.json','Fixed 16 dBm, 250 ms'),
 ('fixed16dbm-i260ms-seed881*.json','Fixed 16 dBm, 260 ms'),
 ('fixed17dbm-i290ms-seed881*.json','Fixed 17 dBm, 290 ms'),
 ('fixed17dbm-i310ms-seed881*.json','Fixed 17 dBm, 310 ms'),
 ('heuristic-seed881*.json','Adaptive heuristic')]
allrows=[r for pattern,label in families for r in family(pattern,label)]
summary=[]
for _,label in families:
    rows=[x for x in allrows if x['label']==label]
    if not rows:continue
    k=sum(x['received'] for x in rows);n=sum(x['generated'] for x in rows);lo,hi=wilson(k,n)
    summary.append({'controller_or_config':label,'independent_seeds':[x['seed'] for x in rows],
        'generated_packets':n,'received_packets':k,'pooled_pdr':k/n if n else 0,
        'pdr_wilson_95_low':lo,'pdr_wilson_95_high':hi,
        'seed_pdr_min':min(x['pdr'] for x in rows),'seed_pdr_max':max(x['pdr'] for x in rows),
        'weighted_aoi_ms_mean':statistics.mean(x['weighted_aoi_ms'] for x in rows),
        'weighted_aoi_ms_seed_min':min(x['weighted_aoi_ms'] for x in rows),
        'weighted_aoi_ms_seed_max':max(x['weighted_aoi_ms'] for x in rows),
        'worst_patient_average_aoi_ms_mean':statistics.mean(x['worst_patient_mean_aoi_ms'] for x in rows),
        'icu_mean_aoi_ms_mean':statistics.mean(x['icu_mean_aoi_ms'] for x in rows),
        'icu_pdr_min':min(x['icu_pdr'] for x in rows),
        'icu_packets_generated':sum(x['icu_generated'] for x in rows),
        'icu_packets_received':sum(x['icu_received'] for x in rows),
        'icu_pooled_pdr':sum(x['icu_received'] for x in rows)/max(1,sum(x['icu_generated'] for x in rows)),
        'icu_pooled_pdr_wilson_95_low':wilson(sum(x['icu_received'] for x in rows),sum(x['icu_generated'] for x in rows))[0],
        'icu_worst_patient_average_aoi_ms_max':max(x['icu_worst_patient_mean_aoi_ms'] for x in rows),
        'general_mean_aoi_ms_mean':statistics.mean(x['general_mean_aoi_ms'] for x in rows),
        'general_pdr_min':min(x['general_pdr'] for x in rows),
        'peak_aoi_ms_seed_max':max(x['max_aoi_ms'] for x in rows),
        'net_energy_j_mean':statistics.mean(x['net_energy_j'] for x in rows),
        'note':'Wilson interval treats packets as Bernoulli trials; seed range is shown separately because packets within a run may be correlated.'})
(DATA/'persistent-controller-comparison.json').write_text(json.dumps({'runs':allrows,'summary':summary},indent=2)+'\n')
with (DATA/'persistent-controller-comparison.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(allrows[0]));w.writeheader();w.writerows(allrows)

# Six-hour projection: extrapolate each measured 8.25-s per-patient energy ledger
# at its observed packet rate. This is not a 6-hour ns-3 packet execution.
battery_rows=[]; projections=[]
for path in sorted(DATA.glob('fixed17dbm-i310ms-seed881*.json')):
    if path.stem.endswith('-live'): continue
    d=json.loads(path.read_text());duration=float(d['energy_ledger']['duration_s']);seed=d['seed']
    for p in d['per_patient_energy']:
        spent=float(p['energy_spent_j']);harvest=float(p['energy_stored_j'])
        spent_w=spent/duration;harvest_w=harvest/duration;net_w=spent_w-harvest_w
        lifetime_h=(32./net_w/3600.) if net_w>0 else math.inf
        row={'seed':seed,'patient_id':p['patient_id'],'measured_duration_s':duration,
             'measured_energy_spent_j':spent,'measured_calibrated_dc_stored_j':harvest,
             'measured_net_energy_j':harvest-spent,'projected_spent_w':spent_w,
             'projected_harvest_w':harvest_w,'projected_net_drain_w':net_w,
             'projected_backup_h':lifetime_h,'battery_capacity_j':32.,
             'six_hour_remaining_j':32.-net_w*21600.}
        battery_rows.append(row)
    projections.append({'seed':seed,'generated':d['event_summary']['generated'],
        'received':d['event_summary']['received'],'pdr':d['event_summary']['pdr'],
        'aoi_weighted_ms':1000*d['event_summary']['priority_weighted_mean_aoi_s'],
        'six_hour_all_110_survive':all(x['six_hour_remaining_j']>=0 for x in battery_rows if x['seed']==seed),
        'minimum_backup_h_all_110':min(x['projected_backup_h'] for x in battery_rows if x['seed']==seed),
        'remaining_j_min_mean_max':[
           min(x['six_hour_remaining_j'] for x in battery_rows if x['seed']==seed),
           statistics.mean(x['six_hour_remaining_j'] for x in battery_rows if x['seed']==seed),
           max(x['six_hour_remaining_j'] for x in battery_rows if x['seed']==seed)]})
(DATA/'six-hour-battery-validation.json').write_text(json.dumps({
 'classification':'mathematical battery roll-forward calibrated to measured persistent ns-3 packet activity; not a six-hour ns-3 execution or hardware test',
 'workload':'selected 110-bed topology; 17 dBm sensor transmit power; 310 ms fixed cadence (alternative workload, distinct from the 250 ms matched reference); 3 channel groups',
 'capacity_j':32.,'target_duration_s':21600,'seed_projections':projections,
 'global_minimum_backup_h':min(x['projected_backup_h'] for x in battery_rows),
 'global_remaining_energy_j_min':min(x['six_hour_remaining_j'] for x in battery_rows),
 'global_remaining_energy_j_mean':statistics.mean(x['six_hour_remaining_j'] for x in battery_rows),
 'global_remaining_energy_j_max':max(x['six_hour_remaining_j'] for x in battery_rows),
 'all_110_survive_all_seeds':all(x['six_hour_all_110_survive'] for x in projections),
 'rf_energy_neutrality_achieved':False,
 'assumption':'Measured short-run per-patient costs and calibrated rectenna DC power are held stationary for 21,600 s; no environmental variation, battery derating, aging or thermal behavior is represented.'},indent=2)+'\n')
with (DATA/'six-hour-battery-validation.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(battery_rows[0]));w.writeheader();w.writerows(battery_rows)

# Graph 1: matched run summaries, with every per-seed datum visible.
fig,ax=plt.subplots(figsize=(12,5.4)); labels=[]; x=[]; colors=['#315a7d','#548c76','#c87536','#955d8a','#657a42','#be765b']; pos=0
for ci,(_,name) in enumerate(families):
    rs=[r for r in allrows if r['label']==name]
    if not rs:continue
    for r in rs:
        labels.append(f"{name}\nseed {r['seed']}");x.append(pos);ax.bar(pos,r['weighted_aoi_ms'],color=colors[ci],width=.72)
        ax.text(pos,r['weighted_aoi_ms']+4,f"{r['pdr']*100:.3f}%",ha='center',fontsize=8);pos+=1
    pos+=.5
ax.set_ylabel('Priority-weighted time-average AoI (ms)');ax.set_title('Persistent ns-3 runs: AoI per seed; bar labels show PDR')
ax.set_xticks(x,labels,rotation=30,ha='right',fontsize=8);ax.grid(axis='y',alpha=.25);fig.tight_layout()
fig.savefig(FIG/'persistent-controller-comparison.png',dpi=300);plt.close(fig)
# Graph 2: measured-model battery projection across six hours; worst/mean/best across 110 sensors and 3 seeds.
times=[0,1,2,3,4,5,6]; band=[];means=[];high=[]
for hours in times:
    vals=[max(0.,32.-r['projected_net_drain_w']*hours*3600.) for r in battery_rows]
    band.append(min(vals));means.append(statistics.mean(vals));high.append(max(vals))
fig,ax=plt.subplots(figsize=(8,5));ax.fill_between(times,band,high,color='#76a98d',alpha=.28,label='Min–max across patients/seeds')
ax.plot(times,means,color='#255f85',lw=2.5,label='Mean remaining battery energy')
ax.axhline(0,color='#9d3f35',ls='--',label='Depleted');ax.axvline(6,color='#555',ls=':',label='6 h target')
ax.set(xlabel='Outage duration (hours)',ylabel='Remaining stored energy (J; 32 J nominal battery)',title='Six-hour battery energy roll-forward from measured packet workload')
ax.grid(alpha=.25);ax.legend();fig.tight_layout();fig.savefig(FIG/'six-hour-battery-rollforward.png',dpi=300);plt.close(fig)
# Graph 3: per-patient PHY data-frame SINR from 16 dBm / 260 ms runs.
fig,ax=plt.subplots(figsize=(10,4.8));vals=[]; wards=[]
for path in sorted(DATA.glob('fixed17dbm-i310ms-seed881*.json')):
    if path.stem.endswith('-live'): continue
    d=json.loads(path.read_text())
    for channel in d['packet_metrics']['per_channel']:
        for row in channel.get('per_patient_sinr',[]):
            if row['mean_linear'] is not None and row['samples']:
                vals.append(10*math.log10(row['mean_linear']));wards.append(row['ward'])
ax.hist(vals,bins=28,color='#427e9f',alpha=.85);ax.set(xlabel='Mean associated-AP uplink data-frame SINR (dB)',ylabel='Patient-seed observations',title='Patient-specific ns-3 SINR; associated AP data frames only')
ax.grid(axis='y',alpha=.25);fig.tight_layout();fig.savefig(FIG/'patient-sinr-distribution.png',dpi=300);plt.close(fig)
focus=[r for r in allrows if r['label'] in {'Fixed 17 dBm, 250 ms','Fixed 17 dBm, 310 ms'}]
fig,axs=plt.subplots(1,2,figsize=(10,4.6))
for axis,field,title,ylabel,mult in [
    (axs[0],'icu_mean_aoi_ms','ICU mean time-average AoI','AoI (ms)',1.),
    (axs[1],'icu_pdr','ICU packet delivery ratio','PDR (%)',100.)]:
    cohort_field=field.replace('icu_','general_')
    for label,color in [('Fixed 17 dBm, 250 ms','#315a7d'),('Fixed 17 dBm, 310 ms','#be765b')]:
        rows=[r for r in focus if r['label']==label]
        axis.plot([r['seed'] for r in rows],[r[field]*mult for r in rows],marker='o',label=f'ICU, {label}',color=color)
        axis.plot([r['seed'] for r in rows],[r[cohort_field]*mult for r in rows],marker='s',linestyle='--',label=f'General, {label}',color=color,alpha=.65)
    axis.set_title(title);axis.set_xlabel('Independent seed');axis.set_ylabel(ylabel);axis.grid(alpha=.25);axis.legend(fontsize=8)
fig.tight_layout();fig.savefig(FIG/'icu-general-cohort-comparison.png',dpi=300);plt.close(fig)
manifest={'dpi':300,'format':'PNG only','sources':[str(x) for x in sorted(DATA.glob('fixed*seed*.json')) if not x.stem.endswith('-live')],
 'generated':['persistent-controller-comparison.png','six-hour-battery-rollforward.png','patient-sinr-distribution.png','icu-general-cohort-comparison.png']}
(FIG/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps({'summary':summary,'six_hour':json.loads((DATA/'six-hour-battery-validation.json').read_text()),
 'graphs':[str(FIG/x) for x in manifest['generated']]},indent=2))
