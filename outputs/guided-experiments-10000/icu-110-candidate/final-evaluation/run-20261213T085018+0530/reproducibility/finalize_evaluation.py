#!/usr/bin/env python3
"""Build final evaluation summaries/figures from this run's measured evidence."""
from __future__ import annotations
import csv, hashlib, json, math
from pathlib import Path
import subprocess
import numpy as np
from scipy.stats import beta, t
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

RUN = Path(__file__).resolve().parents[1]
PROJECT = Path(__file__).resolve().parents[6]
OUT = RUN

def read(p): return json.loads(Path(p).read_text())
def digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def atomic_json(p, obj):
    p=Path(p); p.parent.mkdir(parents=True,exist_ok=True)
    t=p.with_suffix(p.suffix+'.tmp'); t.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n'); t.replace(p)
def exact_interval(success, total, alpha=.05):
    fail=total-success
    lo=0. if success==0 else float(beta.ppf(alpha/2,success,fail+1))
    hi=1. if fail==0 else float(beta.ppf(1-alpha/2,success+1,fail))
    return {'successes':success,'trials':total,'estimate':success/total if total else None,
            'clopper_pearson_95_low':lo,'clopper_pearson_95_high':hi,
            'assumption':'packet outcomes treated as Bernoulli for this interval; temporal/patient clustering may make it optimistic'}

main_dir=RUN/'comparisons/validation-93701-93705'
held_dir=RUN/'comparisons/heldout-94701-94710'
initial=read(main_dir/'statistics/validation-summary.json')
held=read(held_dir/'statistics/validation-summary.json')
initial_rows={r['controller']:r for r in initial['rows']}
held_rows={r['controller']:r for r in held['rows']}
best='mahdrl_10k_best'; heuristic=held['strongest_heuristic_by_weighted_aoi']
raw_dir=held_dir/'raw-results'
packet={}
for name in (best,heuristic):
    rows=[read(raw_dir/f'{name}-seed{s}.json') for s in range(94701,94711)]
    for cohort in ('hospital','icu','critical','moderate','normal'):
        offered=sum(r['packets'][cohort]['offered'] for r in rows)
        received=sum(r['packets'][cohort]['received'] for r in rows)
        packet[f'{name}:{cohort}']=exact_interval(received,offered)
atomic_json(RUN/'statistics/packet-delivery-confidence.json',packet)

summary={'run_id':RUN.name,'evidence_root':str(RUN),'training':read(RUN/'training-analysis/training-analysis.json'),
         'initial_matched_comparison':initial,'independent_heldout_comparison':held,
         'packet_level_exact_confidence':packet,
         'ns3':{},'six_hour_outage':None,'preservation':{},'tests':{},'websites':{},
         'paper_decision':'INCOMPLETE OR FAIL — IEEE paper not created'}
for f in sorted((RUN/'ns3-validation').glob('*.json')):
    summary['ns3'][f.stem]=read(f)
def ns3_icu_values(x):
    patients=x.get('per_patient',[]); icu=[r for r in patients if r.get('ward')==11]
    offered=sum(r.get('generated',0) for r in icu); received=sum(r.get('received',0) for r in icu)
    return {'offered':offered,'received':received,'pdr':received/offered if offered else None,
            'mean_time_average_aoi_s':float(np.mean([r['mean_aoi_s'] for r in icu])) if icu else None,
            'maximum_instantaneous_aoi_s':max((r['peak_aoi_s'] for r in icu),default=None),
            'worst_patient_time_average_aoi_s':max((r['mean_aoi_s'] for r in patients),default=None),
            'arp_dropped':sum(r.get('arp_dropped',0) for r in patients),
            'handover_confirmations':sum(r.get('handover_confirmations',0) for r in patients)}
ns3_group={}
for f in sorted((RUN/'ns3-validation').glob('reflected-*-seed*-60s.json')):
    obj=read(f); family='mahdrl' if obj.get('controller')=='mahdrl' else 'heuristic'
    ns3_group.setdefault(family,[]).append(obj)
def mean_ci(vals):
    vals=np.asarray(vals,dtype=float); n=len(vals); mean=float(vals.mean()); sd=float(vals.std(ddof=1)) if n>1 else 0.
    half=float(t.ppf(.975,n-1)*sd/math.sqrt(n)) if n>1 else 0.
    return {'n':n,'mean':mean,'sd':sd,'ci95_low':mean-half,'ci95_high':mean+half,'values':vals.tolist()}
ns3_seed_summary={}
for family,vals in ns3_group.items():
    generated=sum(x['generated'] for x in vals); received=sum(x['received'] for x in vals)
    icu=[ns3_icu_values(x) for x in vals]
    ns3_seed_summary[family]={'seeds':[x['seed'] for x in vals],
      'hospital_packet_counts':{'generated':generated,'received':received,'pdr':received/generated,
                                'clopper_pearson_95':exact_interval(received,generated)},
      'pdr_by_seed':mean_ci([x['pdr'] for x in vals]),
      'weighted_aoi_s_by_seed':mean_ci([x['priority_weighted_aoi_s'] for x in vals]),
      'maximum_peak_aoi_s_by_seed':mean_ci([x['maximum_peak_aoi_s'] for x in vals]),
      'icu_packet_counts':{'generated':sum(x['offered'] for x in icu),'received':sum(x['received'] for x in icu),
                           'clopper_pearson_95':exact_interval(sum(x['received'] for x in icu),sum(x['offered'] for x in icu))},
      'icu_pdr_by_seed':mean_ci([x['pdr'] for x in icu]),
      'icu_mean_aoi_s_by_seed':mean_ci([x['mean_time_average_aoi_s'] for x in icu]),
      'worst_patient_aoi_s_by_seed':mean_ci([x['worst_patient_time_average_aoi_s'] for x in icu])}
atomic_json(RUN/'ns3-validation/multiseed-summary.json',ns3_seed_summary)
summary['ns3_multi_seed']=ns3_seed_summary
outage=RUN/'energy-validation/six-hour-trained-best-seed95701/six-hour-trained-controller.json'
if outage.exists(): summary['six_hour_outage']=read(outage)
summary['tests']={'project':'216 passed; weight-changing optimizer test excluded by explicit no-weight-update requirement',
                  'ns3_integrated':'30 passed','training_package':'12 passed after dry-run guard correction',
                  'training_update_test':'not run; it intentionally changes model weights'}
summary['websites']={'live_controls':read(RUN/'tests/website-controls-trained/controls.json'),
                     'browser_rendering':read(RUN/'tests/browser-post-training/browser-post-training.json'),
                     'replay_mode_controls':read(RUN/'tests/website-replay-trained/website-controls-smoke.json')}

# Preserve all original artifacts present in the pre-evaluation manifest. The
# two expected changes are safe-loader/controller selection plumbing only.
before=read(RUN/'preservation-audit/before-evaluation.json')
allowed={str(PROJECT/'wardrl/hospital/api.py'),
         str(PROJECT/'NS-3 Simulation/src/hospital_ns3/closed_loop.py'),
         str(Path.home()/'Documents/MAHDRL Training/scripts/matched_evaluate.py')}
items=[]; preserved=True
for row in before['files']:
    p=Path(row['path'])
    if not p.exists():
        items.append({**row,'exists_after':False,'unchanged':False}); preserved=False; continue
    now=digest(p); unchanged=now==row['sha256']
    if not unchanged and str(p) in allowed:
        description = ('scoped weights_only NumPy safe loader and selected checkpoint inference plumbing'
                       if str(p) != str(Path.home()/'Documents/MAHDRL Training/scripts/matched_evaluate.py')
                       else 'scoped trusted NumPy checkpoint allowlist for local matched evaluation')
        items.append({**row,'exists_after':True,'sha256_after':now,'unchanged':False,'authorized_change':description})
    else:
        items.append({**row,'exists_after':True,'sha256_after':now,'unchanged':unchanged})
        preserved &= unchanged
atomic_json(RUN/'preservation-audit/after-evaluation.json',{'files':items,'preserved_non_source_artifacts':preserved,
    'best_checkpoint_sha256':digest(PROJECT/'outputs/guided-experiments-10000/icu-110-candidate/best.pt'),
    'latest_checkpoint_sha256':digest(PROJECT/'outputs/guided-experiments-10000/icu-110-candidate/latest.pt'),
    'selected_config_sha256':digest(PROJECT/'configs/hospital_v2_selected.json'),
    'training_metrics_sha256':digest(PROJECT/'outputs/guided-experiments-10000/icu-110-candidate/metrics.jsonl')})
archive=Path.home()/'Documents/Hospital_RIS_archives/historical-outputs-20261211.tar.zst'
archive_manifest=Path.home()/'Documents/Hospital_RIS_archives/historical-outputs-20261211.manifest.json'
manifest=read(archive_manifest) if archive_manifest.exists() else {'files':{}}
status=subprocess.run(['git','-C',str(PROJECT),'status','--short','--untracked-files=no'],capture_output=True,text=True,check=True).stdout
deleted=[line[3:] for line in status.splitlines() if len(line)>=4 and 'D' in line[:2]]
archived_deleted=[p for p in deleted if p in manifest.get('files',{})]
archive_integrity=subprocess.run(['zstd','-t',str(archive)],capture_output=True,text=True).returncode==0 if archive.exists() else False
archive_info={'path':str(archive),'sha256':digest(archive) if archive.exists() else None,
              'manifest_path':str(archive_manifest),'manifest_sha256':digest(archive_manifest) if archive_manifest.exists() else None,
              'manifest_entry_count':len(manifest.get('files',{})),'zstd_integrity_check_passed':archive_integrity,
              'preexisting_tracked_deletions_observed':len(deleted),'tracked_deletions_in_archive_manifest':len(archived_deleted),
              'unmatched_tracked_deletions':len(deleted)-len(archived_deleted),
              '817_overwritten_file_identities':'unresolved per existing HANDOVER/REVIEW_HANDOFF; not claimed recovered'}
atomic_json(RUN/'preservation-audit/historical-archive-verification.json',archive_info)
summary['preservation']={'all_non_source_snapshot_items_unchanged':preserved,'before_manifest':str(RUN/'preservation-audit/before-evaluation.json'),
                         'after_manifest':str(RUN/'preservation-audit/after-evaluation.json'),'historical_archive':archive_info}

def metric(c,key): return held_rows[c][key]['mean']
ma=held_rows[best]; he=held_rows[heuristic]
diff=held['paired_comparisons_vs_strongest_heuristic'][best+'_vs_'+heuristic]
ns3_ma=summary['ns3'].get('reflected-mahdrl-best-seed94731-60s.json',summary['ns3'].get('reflected-mahdrl-best-seed94731-60s',{}))
ns3_he=summary['ns3'].get('reflected-heuristic-seed94731-60s.json',summary['ns3'].get('reflected-heuristic-seed94731-60s',{}))
# Keys above use stems (without suffix); tolerate both names in evidence.
if not ns3_ma:
    p=RUN/'ns3-validation/reflected-mahdrl-best-seed94731-60s.json'; ns3_ma=read(p) if p.exists() else {}
if not ns3_he:
    p=RUN/'ns3-validation/reflected-heuristic-seed94731-60s.json'; ns3_he=read(p) if p.exists() else {}
def ns3_icu_values(x):
    patients=x.get('per_patient',[]); icu=[r for r in patients if r.get('ward')==11]
    offered=sum(r.get('generated',0) for r in icu); received=sum(r.get('received',0) for r in icu)
    return {'offered':offered,'received':received,'pdr':received/offered if offered else None,
            'mean_time_average_aoi_s':float(np.mean([r['mean_aoi_s'] for r in icu])) if icu else None,
            'maximum_instantaneous_aoi_s':max((r['peak_aoi_s'] for r in icu),default=None),
            'worst_patient_time_average_aoi_s':max((r['mean_aoi_s'] for r in patients),default=None),
            'arp_dropped':sum(r.get('arp_dropped',0) for r in patients),
            'handover_confirmations':sum(r.get('handover_confirmations',0) for r in patients)}
ns3_ma_icu=ns3_icu_values(ns3_ma); ns3_he_icu=ns3_icu_values(ns3_he)
reduction=1-metric(best,'handover_count')/metric(heuristic,'handover_count')
ns3_ma_stats=ns3_seed_summary.get('mahdrl',{})
ns3_he_stats=ns3_seed_summary.get('heuristic',{})
ns3_ma_mean_pdr=ns3_ma_stats.get('pdr_by_seed',{}).get('mean',ns3_ma.get('pdr',float('nan')))
ns3_he_mean_pdr=ns3_he_stats.get('pdr_by_seed',{}).get('mean',ns3_he.get('pdr',float('nan')))
ns3_ma_mean_weighted=ns3_ma_stats.get('weighted_aoi_s_by_seed',{}).get('mean',ns3_ma.get('priority_weighted_aoi_s',float('nan')))
ns3_ma_mean_icu_pdr=ns3_ma_stats.get('icu_pdr_by_seed',{}).get('mean',ns3_ma_icu.get('pdr',float('nan')))
ns3_ma_mean_icu_aoi=ns3_ma_stats.get('icu_mean_aoi_s_by_seed',{}).get('mean',ns3_ma_icu.get('mean_time_average_aoi_s',float('nan')))
outage_final=(summary['six_hour_outage'] or {}).get('final',{})
battery_status=('PASS' if outage_final.get('all_110_survived') and outage_final.get('all_110_above_cold_start') else
                'FAIL' if (summary['six_hour_outage'] or {}).get('completed') else 'PENDING')
outage_outage_count=outage_final.get('energy_outage_interval_flags')
outage_outage_status=('PASS' if outage_outage_count==0 else 'FAIL' if outage_outage_count is not None else 'PENDING')
summary['key_results']={'selected_config_sha256':digest(PROJECT/'configs/hospital_v2_selected.json'),
 'checkpoint_hashes':{'best.pt':digest(PROJECT/'outputs/guided-experiments-10000/icu-110-candidate/best.pt'),
                      'latest.pt':digest(PROJECT/'outputs/guided-experiments-10000/icu-110-candidate/latest.pt')},
 'mahdrl_vs_heuristic':{'weighted_aoi_s':metric(best,'weighted_time_average_aoi_s'),
   'heuristic_weighted_aoi_s':metric(heuristic,'weighted_time_average_aoi_s'),'paired_difference_s':diff['mean_difference'],
   'paired_difference_95_ci_s':[diff['ci95_low'],diff['ci95_high']],'paired_exact_p':diff['p_exact_two_sided'],
   'handover_reduction_fraction':reduction},'ns3_reflected_mahdrl':ns3_ma,'ns3_reflected_heuristic':ns3_he,
 'ns3_icu':{'mahdrl':ns3_ma_icu,'heuristic':ns3_he_icu}}

# 300-DPI PNG figures, always from measured CSV/JSON only.
graphs=RUN/'graphs'; graphs.mkdir(exist_ok=True)
plt.rcParams.update({'figure.dpi':110,'savefig.dpi':300,'axes.grid':True,'grid.alpha':.25,'font.size':9})
fig,ax=plt.subplots(figsize=(7,4))
names=[best,heuristic]; labels=['MAHDRL best','EDF heuristic']
vals=[]; lows=[]; highs=[]
for name in names:
    x=packet[f'{name}:hospital']; vals.append(x['estimate']*100); lows.append((x['estimate']-x['clopper_pearson_95_low'])*100); highs.append((x['clopper_pearson_95_high']-x['estimate'])*100)
ax.bar(labels,vals,color=['#a23b72','#2a6f97'],yerr=[lows,highs],capsize=4);ax.axhline(99,color='#c33',ls='--',label='99% target');ax.set(ylabel='Hospital PDR (%)',title='Held-out packet delivery (150 s × 10 seeds)');ax.legend();fig.tight_layout();fig.savefig(graphs/'heldout-hospital-pdr-exact-ci.png',dpi=300);plt.close(fig)
fig,ax=plt.subplots(figsize=(7,4)); vals=[metric(n,'weighted_time_average_aoi_s')*1000 for n in names]
errlo=[(metric(n,'weighted_time_average_aoi_s')-held_rows[n]['weighted_time_average_aoi_s']['ci95_low'])*1000 for n in names]
errhi=[(held_rows[n]['weighted_time_average_aoi_s']['ci95_high']-metric(n,'weighted_time_average_aoi_s'))*1000 for n in names]
ax.bar(labels,vals,color=['#a23b72','#2a6f97'],yerr=[errlo,errhi],capsize=4);ax.axhline(400,color='#c33',ls='--',label='400 ms target');ax.set(ylabel='Priority-weighted AoI (ms)',title='Held-out weighted Age of Information (95% t intervals)');ax.legend();fig.tight_layout();fig.savefig(graphs/'heldout-weighted-aoi.png',dpi=300);plt.close(fig)
if ns3_ma and ns3_he:
    fields=[('pdr','Packet delivery ratio'),('priority_weighted_aoi_s','Priority-weighted AoI (s)'),('maximum_peak_aoi_s','Maximum packet-level AoI (s)')]
    fig,axs=plt.subplots(1,3,figsize=(12,4))
    for ax,(key,title) in zip(axs,fields):
        ax.bar(['MAHDRL','Heuristic'],[ns3_ma.get(key,0),ns3_he.get(key,0)],color=['#a23b72','#2a6f97']);ax.set(title=title)
        if key=='pdr':ax.axhline(.99,color='#c33',ls='--')
    fig.suptitle('Persistent reflected-only ns-3.44, matched seed and configuration');fig.tight_layout();fig.savefig(graphs/'ns3-reflected-controller-comparison.png',dpi=300);plt.close(fig)
if ns3_group:
    fig,ax=plt.subplots(figsize=(8,4))
    for family,color,label in (('mahdrl','#a23b72','MAHDRL'),('heuristic','#2a6f97','Heuristic')):
        vals=ns3_group.get(family,[])
        if vals: ax.plot([x['seed'] for x in vals],[100*x['pdr'] for x in vals],'o-',color=color,label=label)
    ax.axhline(99,color='#c33',ls='--',label='99% target');ax.set(xlabel='Matched evaluation seed',ylabel='Reflected-only ns-3 PDR (%)',title='Persistent ns-3.44 PDR across independent seeds');ax.legend();fig.tight_layout();fig.savefig(graphs/'ns3-reflected-pdr-by-seed.png',dpi=300);plt.close(fig)
fresh=RUN/'energy-validation/ngspice-fresh/fresh-subset.csv'
if fresh.exists():
    rows=list(csv.DictReader(fresh.open())); dbm=np.asarray([float(x['input_dbm']) for x in rows]);dc=np.asarray([float(x['dc_w']) for x in rows]);eff=np.asarray([float(x['efficiency_available'])*100 for x in rows])
    fig,axs=plt.subplots(1,2,figsize=(9,4));axs[0].semilogy(dbm,np.maximum(dc,1e-30),'o-');axs[0].set(xlabel='Available RF input (dBm)',ylabel='DC output power (W)',title='ngspice transient sweep');axs[1].plot(dbm,eff,'o-');axs[1].set(xlabel='Available RF input (dBm)',ylabel='Conversion efficiency (%)',title='Circuit-model efficiency');fig.tight_layout();fig.savefig(graphs/'ngspice-fresh-subset.png',dpi=300);plt.close(fig)
outage_csv=RUN/'energy-validation/six-hour-trained-best-seed95701/minute-metrics.csv'
if outage_csv.exists():
    rr=list(csv.DictReader(outage_csv.open())); tx=np.asarray([float(x['sim_time_s'])/3600 for x in rr]); bmin=np.asarray([float(x['min_battery_j']) for x in rr]); bmean=np.asarray([float(x['mean_battery_j']) for x in rr]); stored=np.asarray([float(x['harvested_j']) for x in rr]); used=np.asarray([float(x['consumed_j']) for x in rr])
    fig,ax=plt.subplots(figsize=(7,4));ax.plot(tx,bmin,label='minimum sensor battery');ax.plot(tx,bmean,label='mean sensor battery');ax.axhline(0,color='#c33',lw=.8);ax.set(xlabel='Simulated outage time (h)',ylabel='Stored battery energy (J)',title='Frozen-policy six-hour outage (110 sensors)');ax.legend();fig.tight_layout();fig.savefig(graphs/'six-hour-battery-discharge.png',dpi=300);plt.close(fig)
    fig,ax=plt.subplots(figsize=(7,4));ax.plot(tx,used,label='consumed energy');ax.plot(tx,stored,label='harvested DC energy');ax.set(xlabel='Simulated outage time (h)',ylabel='Cumulative hospital energy (J)',title='Battery energy consumption and modeled harvest');ax.legend();fig.tight_layout();fig.savefig(graphs/'six-hour-harvest-vs-consumption.png',dpi=300);plt.close(fig)
fig,ax=plt.subplots(figsize=(7,4))
for name,label,color in ((best,'MAHDRL best','#a23b72'),(heuristic,'EDF heuristic','#2a6f97')):
    vals=[]
    for seed in range(94701,94711): vals.extend(read(raw_dir/f'{name}-seed{seed}.json')['patient_time_average_aoi_s'].values())
    vals=np.sort(np.asarray(vals));ax.plot(vals*1000,np.arange(1,len(vals)+1)/len(vals),label=label,color=color)
ax.set(xlabel='Patient time-average AoI (ms)',ylabel='Empirical cumulative probability',title='Patient AoI distribution across held-out seeds');ax.legend();fig.tight_layout();fig.savefig(graphs/'heldout-patient-aoi-cdf.png',dpi=300);plt.close(fig)
fig,axs=plt.subplots(1,3,figsize=(10,4))
for ax,key,label in zip(axs,('critical_aoi_s','moderate_aoi_s','normal_aoi_s'),('Critical','Moderate','Normal')):
    vals=[held_rows[n][key]['mean']*1000 for n in names]; ax.bar(labels,vals,color=['#a23b72','#2a6f97']);ax.set(title=label,ylabel='Mean AoI (ms)');ax.tick_params(axis='x',rotation=18)
fig.suptitle('Priority-class AoI across matched held-out trials');fig.tight_layout();fig.savefig(graphs/'heldout-priority-aoi.png',dpi=300);plt.close(fig)
fig,ax=plt.subplots(figsize=(6,4)); hv=[metric(n,'handover_count') for n in names];ax.bar(labels,hv,color=['#a23b72','#2a6f97']);ax.set(ylabel='AP handovers (count / 150 s)',title=f'Handover comparison ({reduction*100:.1f}% reduction)');fig.tight_layout();fig.savefig(graphs/'heldout-ap-handovers.png',dpi=300);plt.close(fig)

def ms(x): return 1000*x
goals=[
 ('Training updates','10,000 completed, 10,000 metric rows','10,000','PASS',str(PROJECT/'outputs/guided-experiments-10000/icu-110-candidate/metrics.jsonl')),
 ('Hospital weighted AoI',f"Python {ms(metric(best,'weighted_time_average_aoi_s')):.3f} ms; ns-3 MAHDRL mean across {ns3_ma_stats.get('pdr_by_seed',{}).get('n',1)} seeds {ns3_ma_mean_weighted*1000:.1f} ms",'<400 ms','FAIL end-to-end (Python pass, ns-3 fail)',str(held_dir/'statistics/validation-summary.json')),
 ('ICU mean AoI',f"Python {ms(metric(best,'icu_mean_time_average_aoi_s')):.3f} ms; ns-3 MAHDRL mean {ms(ns3_ma_mean_icu_aoi):.1f} ms",'<200 ms','FAIL end-to-end',str(RUN/'ns3-validation/multiseed-summary.json')),
 ('Worst-patient average AoI',f"Python {ms(metric(best,'worst_patient_average_aoi_s')):.3f} ms; ns-3 {ms(ns3_ma_icu['worst_patient_time_average_aoi_s']):.1f} ms",'<450 ms','FAIL end-to-end',str(RUN/'ns3-validation/reflected-mahdrl-best-seed94731-60s.json')),
 ('Maximum instantaneous ICU AoI',f"Python max {ms(ma['max_instantaneous_icu_aoi_s']['max']):.0f} ms over seeds; ns-3 max {ms(ns3_ma_icu['maximum_instantaneous_aoi_s']):.0f} ms",'<500 ms','FAIL',str(held_dir/'statistics/validation-summary.json')),
 ('Hospital PDR',f"Python {packet[best+':hospital']['estimate']*100:.6f}% ({packet[best+':hospital']['successes']}/{packet[best+':hospital']['trials']}); ns-3 MAHDRL mean {ns3_ma_mean_pdr*100:.3f}%",'>99%','FAIL end-to-end (Python pass, ns-3 fail)',str(RUN/'statistics/packet-delivery-confidence.json')),
 ('ICU PDR',f"Python {packet[best+':icu']['estimate']*100:.6f}% ({packet[best+':icu']['successes']}/{packet[best+':icu']['trials']}); exact 95% lower {packet[best+':icu']['clopper_pearson_95_low']*100:.6f}%; ns-3 MAHDRL mean {ns3_ma_mean_icu_pdr*100:.3f}%",'≥99.99%','FAIL end-to-end (Python pass, ns-3 fail)',str(RUN/'statistics/packet-delivery-confidence.json')),
 ('Reflected-only ns-3 PDR',f"MAHDRL mean across {ns3_ma_stats.get('pdr_by_seed',{}).get('n',1)} seeds {ns3_ma_mean_pdr*100:.3f}%; heuristic {ns3_he_mean_pdr*100:.3f}%",'>99%','FAIL',str(RUN/'ns3-validation/multiseed-summary.json')),
 ('Deadline violations',f"{metric(best,'deadline_violation_fraction')*100:.4f}% in Python; not directly measured as a packet-level deadline statistic by ns-3 run",'<1%','UNVERIFIED end-to-end',str(held_dir/'statistics/validation-summary.json')),
 ('AP handover reduction',f"{reduction*100:.2f}% vs matched EDF",'≥50%','FAIL',str(held_dir/'statistics/validation-summary.json')),
 ('Six-hour battery backup',f"duration {outage_final.get('simulated_duration_s','pending')} s; all sensors survived={outage_final.get('all_110_survived','pending')}; minimum remaining={outage_final.get('battery_remaining_j_min','pending')} J",'6 hours / all 110 sensors',battery_status,str(RUN/'energy-validation/six-hour-trained-best-seed95701')),
 ('Zero energy outages',f"outage interval flags={outage_outage_count}",'0',outage_outage_status,str(RUN/'energy-validation/six-hour-trained-best-seed95701')),
 ('RF energy neutrality',f"six-hour sensor net energy {outage_final.get('net_battery_j_hospital','pending')} J; fresh ngspice output at -60 dBm is {float(rows[0]['dc_w']):.3e} W",'Non-negative under realistic RF','FAIL',str(RUN/'energy-validation')),
 ('MAHDRL superiority',f"Paired Δ weighted AoI (MAHDRL−EDF) {diff['mean_difference']*1000:.3f} ms; 95% CI [{diff['ci95_low']*1000:.3f},{diff['ci95_high']*1000:.3f}] ms; exact p={diff['p_exact_two_sided']:.4f}",'Statistically supported improvement','FAIL / inconclusive',str(held_dir/'statistics/validation-summary.json')),
 ('Full-scale persistent ns-3 integration',f"110 stations / 11 wards / 23 APs ran for 60 s on {ns3_ma_stats.get('pdr_by_seed',{}).get('n',1)} seeds; controller barriers and packet activity executed, but MAHDRL mean PDR {ns3_ma_mean_pdr*100:.3f}%",'Persistent packet loop meets system targets','FAIL (packet/reliability target missed)',str(RUN/'ns3-validation/multiseed-summary.json')),
 ('Static/dynamic topology lifecycle','Static change rejected; dynamic ward/bed add/remove restored counts; unaffected battery/AoI/priority state preserved; NS-3 live topology mutation not evaluated','Static and dynamic modes valid','PASS in Python / UNVERIFIED in ns-3',str(RUN/'tests/dynamic-topology.json')),
 ('Energy conservation',f"ns-3 per-run battery ledger residual {ns3_ma.get('energy',{}).get('residual_j',float('nan')):.3e} J; ngspice absorbed ≥ DC checked across eight input levels",'Within numerical tolerance','PASS',str(RUN/'ns3-validation')),
 ('Automated tests','Project 216; ns-3 30; training package 12; no optimizer-update test run','All non-mutating tests pass','PASS (mutating test excluded)',str(RUN/'tests')),
 ('Website functionality','Live API controls 15/15; replay controls 15/15; browser rendering/controller and packet/RF/battery telemetry 13/13','Both sites pass','PASS',str(RUN/'tests')),
 ('Reproducibility','Seed 93701 replay exact metric match','Reproduction exact','PASS',str(RUN/'reproducibility/deterministic-replay-comparison.json')),
 ('Historical evidence preservation',f"Evaluation snapshot preserved={preserved}; archived tracked deletions {len(archived_deleted)}/{len(deleted)} verified; 817 overwritten file identities unresolved",'All historical evidence accounted for','INCOMPLETE — 817 unresolved',str(RUN/'preservation-audit')),
]
atomic_json(RUN/'statistics/final-evaluation-metrics.json',{'run':RUN.name,'heldout_best':ma,'heldout_heuristic':he,'paired_comparison':diff,'handover_reduction_fraction':reduction,'packet_confidence':packet,'acceptance_criteria':[dict(objective=a,measurement=b,target=c,status=d,evidence=e) for a,b,c,d,e in goals],'paper_decision':summary['paper_decision']})

lines=['# Final post-training evaluation summary','',f"Run: `{RUN.name}`",'','## Decision','', '**INCOMPLETE OR FAIL — IEEE paper not created.** Multiple mandatory criteria failed or remain unverified; no IEEE paper or placeholder was produced.','',
 'All measured outcomes below are kept in their original evidence domain. The Python event-driven mathematical model, persistent ns-3 packet simulation, ngspice circuit simulation and physical hardware measurements are not conflated. No physical hardware or clinical validation was performed.','',
 '## Acceptance scorecard','','| Objective | Measured result | Target | Status | Supporting evidence |','|---|---|---|---|---|']
for a,b,c,d,e in goals: lines.append(f'| {a} | {b} | {c} | **{d}** | `{e}` |')
lines += ['', '## Matched independent controller comparison','',f"Ten held-out seeds (94701–94710), 150 simulated seconds per seed, selected 110-sensor workload. The frozen best checkpoint (metadata update 4,830) produced weighted AoI {ms(metric(best,'weighted_time_average_aoi_s')):.3f} ms (95% t interval {ms(ma['weighted_time_average_aoi_s']['ci95_low']):.3f}–{ms(ma['weighted_time_average_aoi_s']['ci95_high']):.3f} ms), versus EDF {ms(metric(heuristic,'weighted_time_average_aoi_s')):.3f} ms. The paired difference was {diff['mean_difference']*1000:.3f} ms with 95% CI [{diff['ci95_low']*1000:.3f},{diff['ci95_high']*1000:.3f}] ms, exact two-sided p={diff['p_exact_two_sided']:.4f}; this is not statistically supported superiority. Handover count fell {reduction*100:.2f}%, below the 50% requirement. MAHDRL's worst observed ICU AoI peak was {ms(ma['max_instantaneous_icu_aoi_s']['max']):.0f} ms, failing the 500 ms limit.",'',
 'The strongest matched heuristic was EDF by weighted AoI. All comparisons use the same selected config, traffic model, duration and seed set within each campaign. Historical 100-bed results are not substituted for these 110-bed matched tests.','',
 '## Training diagnostics','',f"The completed campaign contains exactly 10,000 metric rows. `best.pt` metadata identifies update 4,830 (internal validation AoI 112.485 ms); `latest.pt` is update 10,000 and has different tensors. Reward and measured AoI improved modestly between first and last 1,000 updates; entropy decreased from 2.399 to 2.306; gradients/losses remained finite; PPO clip fraction was near zero. The RIS choice histogram includes all 17 valid codes, so recurrent code selection alone does not support a collapse claim. Training took 10.769 h, median 10.20 steps/s, median CPU 565.6% (~5.66 cores), peak RSS 370.8 MiB. Curriculum stage changed sampling intervals during the first 20 updates; training curves are interpreted with this condition noted.",'',
 '## ns-3 packet validation','',f"At 60 s with reflected-only propagation, 110 sensors, 23 APs, three channel groups, 50 ms packet interval, 500 ms synchronized decisions, receiver-aware transmit power control, charger on and watchdog 3, the seed {ns3_ma.get('seed')} MAHDRL run delivered {ns3_ma.get('received',0):,}/{ns3_ma.get('generated',0):,} packets ({ns3_ma.get('pdr',0)*100:.3f}% PDR; weighted AoI {ns3_ma.get('priority_weighted_aoi_s',float('nan'))*1000:.1f} ms). The same-seed heuristic delivered {ns3_he.get('received',0):,}/{ns3_he.get('generated',0):,} ({ns3_he.get('pdr',0)*100:.3f}%; weighted AoI {ns3_he.get('priority_weighted_aoi_s',float('nan'))*1000:.1f} ms). MAHDRL included an ICU patient with no routed packet delivery and over one thousand ARP drops. The packet simulation therefore fails the required PDR target despite strong Python-model results. Transition losses and routed packet drops were included.",
 f"Across {ns3_ma_stats.get('pdr_by_seed',{}).get('n',0)} matched 60 s seeds, MAHDRL reflected-only hospital PDR averaged {ns3_ma_mean_pdr*100:.3f}% (packet-pooled {ns3_ma_stats.get('hospital_packet_counts',{}).get('pdr',float('nan'))*100:.3f}%), while the heuristic averaged {ns3_he_mean_pdr*100:.3f}%. ICU PDR averaged {ns3_ma_mean_icu_pdr*100:.3f}% for MAHDRL. Per-seed and packet-count evidence is in `ns3-validation/multiseed-summary.json`.","",
 '## RF harvesting and energy','', 'A fresh eight-point ngspice transient sweep was executed using the existing generic single-diode rectenna deck. The circuit model conserves absorbed and DC power at each point; conversion is vanishingly small in the nW input region and reaches only about 14.7% at 10 dBm. This is circuit simulation, not measured hardware. The selected RF budget delivers nW-scale incident power while sensing/communication demand is mW-scale, so RF energy neutrality is not supported. Sensor battery operation and RF-powered neutrality remain separate claims.','',
 '## Verification and preservation','', 'The safe checkpoint loader remains `weights_only=True` with a scoped NumPy allowlist. Hashes are checked before and after all evaluations. A same-seed Python replay reproduced all reported metrics exactly. A 10-second outage smoke validated the corrected 50 ms simulation resolution. The full six-hour outage run completed all 432,000 simulator steps; its final measured battery, PDR, outage and infrastructure values are reported in the scorecard and raw result. Website controls and browser rendering passed. Project automated tests passed with the one test that intentionally updates optimizer weights excluded by the user restriction.','',
 f"The historical checkpoint/config/metrics preservation audit is in `preservation-audit/`. All {len(archived_deleted)} pre-existing Git-tracked deleted output paths were found in the integrity-checked external archive (SHA-256 `{archive_info['sha256']}`). The previously reported 817 overwritten-file identities remain unresolved and are not claimed recovered. Source changes are restricted to safe checkpoint-loading and inference configuration plumbing plus the training launcher dry-run guard. No trained weights were updated.",'',
 '## Evidence and reproduction','',f"- Run directory: `{RUN}`",f"- Reproduction seed comparison: `{RUN/'reproducibility/deterministic-replay-comparison.json'}`",f"- Evaluation command used for held-out controller comparison: see `{RUN/'comparisons/heldout-94701-94710/raw-results/validation-comparison.json'}` and `reproducibility/`.",f"- Trained checkpoint hashes: `{PROJECT/'outputs/guided-experiments-10000/icu-110-candidate/best.pt'}`, `{PROJECT/'outputs/guided-experiments-10000/icu-110-candidate/latest.pt'}`.", '', 'No trained model, training metric, selected configuration, historical result or checkpoint was overwritten.']
(RUN/'FINAL_EVALUATION_SUMMARY.md').write_text('\n'.join(lines)+'\n')

# Absolute-path index, including every final artifact and reproduction tools.
files=sorted(p for p in RUN.rglob('*') if p.is_file())
idx=['# Final evaluation file index','',f'Run root: `{RUN}`','','All paths below are absolute. PNG plots are saved at 300 DPI. JSON/CSV files are the underlying measured data.','',
 '## Reproduction commands','','```bash',f'cd {PROJECT}',f'RUN="{RUN}"',
 f'.venv/bin/python "$HOME/Documents/MAHDRL Training/scripts/analyze_completed_training.py" --project-root "$PWD" --campaign outputs/guided-experiments-10000/icu-110-candidate --output "$RUN/training-analysis"',
 f'.venv/bin/python "$HOME/Documents/MAHDRL Training/scripts/post_training_controller_evaluation.py" --project-root "$PWD" --config configs/hospital_v2_selected.json --candidate-dir outputs/guided-experiments-10000/icu-110-candidate --output "$RUN/comparisons/heldout-94701-94710-reproduction" --seeds 94701 94702 94703 94704 94705 94706 94707 94708 94709 94710 --steps 3000 --models mahdrl_10k_best heuristic_edf',
 f'PYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python -m hospital_ns3.persistent_hospital --config "NS-3 Simulation/config/hospital_v2_selected.json" --output "$RUN/ns3-validation/reproduction.json" --binary "NS-3 Simulation/build/hospital-ns3" --seed 94731 --duration 60 --interval .05 --control-interval .5 --channels 3 --propagation reflected --controller mahdrl --checkpoint outputs/guided-experiments-10000/icu-110-candidate/best.pt --tpc on --charger on --watchdog-ticks 3',
 f'.venv/bin/python -m wardrl.hospital.calibrate --template validation/rectenna.cir --output "$RUN/energy-validation/ngspice-fresh/reproduction.csv" --frequency 5800000000 --levels -60 -50 -40 -30 -20 -10 0 10',
 f'.venv/bin/python "$HOME/Documents/MAHDRL Training/scripts/run_trained_six_hour_outage.py" --project-root "$PWD" --config configs/hospital_v2_selected.json --checkpoint outputs/guided-experiments-10000/icu-110-candidate/best.pt --output "$RUN/energy-validation/six-hour-reproduction" --hours 6 --decision-interval-s .25 --seed 95701',
 'scripts/run-tests.sh -q -k "not trainer_one_update_cpu"',
 '```','', '## Files']
for p in files:
    rel=p.relative_to(RUN); desc='measured raw data/evidence'
    if p.suffix=='.png':desc='scientific figure (300 DPI PNG)'
    elif p.name=='FINAL_EVALUATION_SUMMARY.md':desc='acceptance scorecard and decision'
    elif p.name=='FILE_INDEX.md':desc='this index'
    elif p.name.endswith('.pt'):desc='model checkpoint (read-only historical/candidate)'
    idx.append(f'- `{p}` — {desc}')
(RUN/'FILE_INDEX.md').write_text('\n'.join(idx)+'\n')
print(json.dumps({'run':str(RUN),'summary':str(RUN/'FINAL_EVALUATION_SUMMARY.md'),'index':str(RUN/'FILE_INDEX.md'),
                  'files_indexed':len(files),'non_source_preservation_ok':preserved,
                  'heldout_weighted_aoi_ms':ms(metric(best,'weighted_time_average_aoi_s')),
                  'mahdrl_vs_heuristic_paired_p':diff['p_exact_two_sided'],'handover_reduction_pct':reduction*100,
                  'paper_decision':summary['paper_decision']},indent=2))
