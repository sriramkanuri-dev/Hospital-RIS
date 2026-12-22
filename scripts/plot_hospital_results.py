#!/usr/bin/env python3
"""Plot measured hospital RIS experiments. No training or checkpoint modification.
Run from the PROJECT root. Requires matplotlib and numpy.
--preview uses only historical values printed in the supplied development record.
"""
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import mean
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ARMS = {'control':'Original PPO', 'guided':'Geometry-guided',
        'freshness':'Guided + freshness/depletion', 'curriculum':'Guided + curriculum'}
BASE = {'geometry':'Geometry heuristic','aoi':'AoI heuristic','round_robin':'Round robin'}
TRAIN = [
 ('episode_reward','Training reward','Reward',1),
 ('weighted_aoi_s','Training weighted AoI','AoI (s)',1),
 ('evaluation_aoi_s','Fixed-seed validation AoI','AoI (s)',1),
 ('pdr','Training packet delivery ratio','PDR (%)',100),
 ('deadline_violations','Training deadline violations','Violations (%)',100),
 ('mean_harvested_j','Battery-stored harvested energy','Energy (J / patient / interval)',1),
 ('battery_depletion_rate','Negative battery balance fraction','Patient intervals (%)',100),
 ('battery_percent','Battery state of charge','Battery charge (%)',1),
 ('charging_w','RF charging transmit power','Mean ward power (W)',1),
 ('energy_outage_fraction','Energy outage fraction','Outage (%)',100),
 ('steps_per_second','Training speed','Environment steps/s',1),
 ('peak_rss_mib','Training process peak memory','Peak RSS (MiB)',1),
]
EVAL = [
 ('weighted_time_average_aoi_s','Held-out weighted AoI','AoI (s)',1),
 ('final_cohort_pdr','Held-out packet delivery','PDR (%)',100),
 ('deadline_violation_fraction','Held-out deadline violations','Violations (%)',100),
 ('mean_stored_j','Held-out battery-stored harvested energy','Energy (J / patient / interval)',1),
 ('mean_net_battery_j','Held-out net battery balance','Net energy (J / patient / interval)',1),
 ('mean_per_patient_goodput_bps','Held-out per-patient goodput','Goodput (kbps)',.001),
 ('aoi_p95_s','Held-out 95th percentile AoI','AoI (s)',1),
]

def numeric(v):
    return isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v)

def json_read(path):
    if not path.is_file(): return None
    try: return json.loads(path.read_text())
    except (OSError, ValueError) as e:
        print(f'Skip {path}: {e}'); return None

def history(path):
    records={}
    if path.is_file():
        for line in path.read_text().splitlines():
            try: row=json.loads(line)
            except ValueError: continue # incomplete trailing line or malformed entry
            if numeric(row.get('update')): records[row['update']]=row
    return [records[k] for k in sorted(records)]

class Plotter:
    def __init__(self,out):
        self.out=out; self.out.mkdir(parents=True,exist_ok=True); self.files=[]
        plt.rcParams.update({'font.size':11,'axes.spines.top':False,'axes.spines.right':False,
                             'figure.dpi':300,'savefig.dpi':300,'axes.titleweight':'bold'})
    def save(self,fig,name,caption=None):
        if caption: fig.text(.02,.015,caption,fontsize=8,wrap=True)
        fig.tight_layout(rect=(0,.06 if caption else 0,1,1))
        p=self.out/f'{name}.png'; fig.savefig(p,dpi=300,bbox_inches='tight'); self.files.append(p.name)
        plt.close(fig)
        print('Wrote',name)
    def line(self,series,name,title,ylabel,caption='',smooth=1):
        series=[(label,x,y) for label,x,y in series if len(y)]
        if not series: return
        fig,ax=plt.subplots(figsize=(8.5,4.8))
        for label,x,y in series:
            if smooth>1 and len(y)>=smooth:
                raw=ax.plot(x,y,alpha=.18,lw=.8)[0]
                trend=np.convolve(y,np.ones(smooth)/smooth,mode='valid')
                ax.plot(x[smooth-1:],trend,label=label,color=raw.get_color(),lw=1.8)
            else: ax.plot(x,y,label=label,marker='o' if len(y)<15 else None,lw=1.5)
        ax.set(xlabel='PPO update / episode',ylabel=ylabel,title=title)
        ax.grid(alpha=.2); ax.legend(fontsize=9); self.save(fig,name,caption)
    def bars(self,series,name,title,ylabel,caption='',log=False):
        # Each series is (label, list of measured values). Dots show individual seeds.
        series=[(label,np.asarray(y,dtype=float)) for label,y in series if len(y)]
        if not series: return
        fig,ax=plt.subplots(figsize=(8.8,max(3.4,.65*len(series)+1.6)))
        for i,(label,ys) in enumerate(series):
            val=float(np.mean(ys))
            if log and val<=0: continue
            if log: ax.scatter(val,i,s=65,zorder=3)
            else: ax.barh(i,val,height=.6,alpha=.7)
            if len(ys)>1:
                ax.scatter(ys,[i]*len(ys),s=25,marker='D',zorder=4,alpha=.9)
            ax.annotate(f'{val:.4g}',(val,i),xytext=(5 if val>=0 else -5,0),
                        textcoords='offset points',ha='left' if val>=0 else 'right',va='center',fontsize=9)
        ax.set_yticks(range(len(series)),[s[0] for s in series]); ax.invert_yaxis()
        ax.set(xlabel=ylabel,title=title); ax.margins(x=.22)
        if log: ax.set_xscale('log')
        else: ax.axvline(0,lw=.7,color='0.5')
        ax.grid(axis='x',alpha=.2); self.save(fig,name,caption)
    def rectenna(self,rows,prefix,caption):
        for key,label,factor in [('output_v','Output DC voltage (V)',1),('efficiency_available','RF-to-DC efficiency (%)',100),('dc_w','DC power (W)',1)]:
            pairs=sorted((float(r['input_dbm']),float(r[key])*factor) for r in rows if key in r)
            if not pairs: continue
            fig,ax=plt.subplots(figsize=(8,4.5)); x,y=zip(*pairs)
            ax.scatter(x,y,s=32); ax.set(xlabel='Available RF input power (dBm)',ylabel=label,title='5.8 GHz ngspice: '+label)
            if all(v>0 for v in y): ax.set_yscale('log')
            ax.grid(alpha=.2,which='both'); self.save(fig,prefix+key,caption)


def preview(p):
    # Source: supplied development record, held-out 100-update report, seeds 801–803.
    labels=['Pure MAHDRL (update 100)','Geometry heuristic','Hybrid MAHDRL (update 100)']
    for name,title,unit,values in [
        ('pdr','Historical packet delivery','PDR (%)',[3.99,65.17,78.86]),
        ('aoi','Historical weighted AoI','AoI (s)',[10.517,2.565,1.106]),
        ('deadlines','Historical deadline violations','Violations (%)',[71.92,15.13,4.04])]:
        p.bars([(l,[v]) for l,v in zip(labels,values)],'historical_'+name,title,unit,
               'Reported means, seeds 801–803; not the new 500-update experiment.')
    p.bars([('Battery-stored energy',[8.887918979161238e-16]),('Consumed energy',[0.0005230802083333333]),('Leakage',[2.5e-7])],
           'historical_energy','RF energy feasibility diagnostic','Energy (J / patient / 0.25 s)',
           '100-bed simulation, seed 911, 96 intervals; logarithmic scale.',log=True)
    for name,title,unit,values in [('pdr','ns-3 packet delivery','PDR (%)',[30,84.5]),('aoi','ns-3 server mean AoI','AoI (s)',[.800,.163])]:
        p.bars([(l,[v]) for l,v in zip(['Fixed RIS code','Geometry-selected RIS'],values)],'historical_ns3_'+name,title,unit,
               'Reported 10-bed scenario, seed 801, identical geometry, traffic and power; not a learned-policy comparison.')
    # Only seven ngspice rows printed in the record. Plot points, not an interpolated full sweep.
    vals=[(-95,1.26543e-10,1.6013130849e-23,5.063796595314581e-11),(-90,3.4166e-10,1.167315556e-22,1.1673155559999997e-10),(-85,9.7638e-10,9.533179044e-22,3.014655912122655e-10),(-80,2.90256e-9,8.4248545536e-21,8.424854553599999e-10),(0,.292455,8.5529927025e-5,.085529927025),(5,.616443,.000380001972249,.120167174766),(10,1.21404,.0014738931216,.14738931216)]
    rows=[dict(zip(('input_dbm','output_v','dc_w','efficiency_available'),v)) for v in vals]
    p.rectenna(rows,'historical_rectenna_','Seven reported calibration points only; full calibration CSV not supplied. Circuit simulation, not hardware measurements.')


def experiment(p,root,run,smooth):
    hs={label:history(run/arm/'metrics.jsonl') for arm,label in ARMS.items()}
    protocol=json_read(run/'protocol.json') or {}
    target=protocol.get('updates','unknown')
    counts=', '.join(f'{a}: {len(hs[l])}/{target}' for a,l in ARMS.items())
    print('Available updates:',counts)
    for key,title,ylabel,factor in TRAIN:
        series=[]
        for label,rows in hs.items():
            pts=[(r['update'],r[key]*factor) for r in rows if numeric(r.get(key))]
            series.append((label,*map(list,zip(*pts))) if pts else (label,[],[]))
        note=f'Training logs; trailing mean of {smooth} updates when available. Curriculum load varies during training.'
        if key=='episode_reward': note+=' Reward definitions differ; absolute values are not directly comparable.'
        if key=='evaluation_aoi_s': note='Fixed validation seed; nominal load. Not independent held-out evidence. '+note
        p.line(series,'train_'+key,title,ylabel,note,smooth)
    for priority in ('critical','moderate','normal'):
        series=[]
        for label,rows in hs.items():
            key=priority+'_aoi_s'; pts=[(r['update'],r[key]) for r in rows if numeric(r.get(key))]
            if pts: series.append((label,*map(list,zip(*pts))))
        p.line(series,'train_'+priority+'_aoi',priority.capitalize()+' patient AoI','Sampled AoI (s)',
               'Training observations; curriculum load varies.',smooth)
    # Read held-out per-seed rows, not training measurements. Partial runs are labeled.
    groups={}
    for arm,label in ARMS.items():
        rows=json_read(run/arm/'evaluation.json')
        if isinstance(rows,list): groups[label]=[r for r in rows if r.get('policy')=='mahdrl']
    baseline=json_read(run/'baselines.json')
    if isinstance(baseline,list):
        for key,label in BASE.items(): groups[label]=[r for r in baseline if r.get('policy')==key]
    expected=set(protocol.get('evaluation_seeds',[])); complete=True
    for arm,label in ARMS.items():
        rows=groups.get(label,[]); seeds={r.get('seed') for r in rows}
        if not rows or (expected and seeds!=expected) or (isinstance(target,int) and (not hs[label] or hs[label][-1]['update']!=target)): complete=False
    caption=('Complete four-arm evaluation' if complete else 'Partial evaluation; missing arms omitted')+'. Means and individual seed diamonds; seeds '+str(sorted(expected))+'. Best validation checkpoint per trained arm.'
    for key,title,ylabel,factor in EVAL:
        series=[(label,[r[key]*factor for r in rows if numeric(r.get(key))]) for label,rows in groups.items()]
        p.bars(series,'eval_'+key,title,ylabel,caption,log=(key=='mean_stored_j' and all(v>0 for _,ys in series for v in ys)))
    table=root/'wardrl/hospital/data/rectenna-5p8ghz.csv'
    if table.is_file():
        with table.open(newline='') as f: p.rectenna(list(csv.DictReader(f)),'rectenna_','Full available calibration CSV. ngspice simulation, not hardware measurements.')
    else: print('Calibration CSV missing:',table)
    if not any(hs.values()) and not groups: print('No experiment logs found; verify --project and --run.')
    print('Evaluation complete:',complete)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project',type=Path,default=Path.cwd())
    ap.add_argument('--run',type=Path,default=Path('outputs/guided-experiments-500'))
    ap.add_argument('--output',type=Path)
    ap.add_argument('--smooth',type=int,default=10,help='Trailing mean window; use 1 for raw curves')
    ap.add_argument('--preview',action='store_true',help='Plot historical reported results only')
    args=ap.parse_args(); root=args.project.resolve(); run=root/args.run
    if args.smooth<1: ap.error('--smooth must be at least 1')
    out=args.output or (root/'outputs/historical-graphs' if args.preview else run/'graphs')
    p=Plotter(out)
    if args.preview: preview(p)
    else: experiment(p,root,run,args.smooth)
    (out/'manifest.txt').write_text('\n'.join(p.files)+'\n')
    print(f'{len(p.files)//2} graphs written to {out.resolve()}')

if __name__=='__main__': main()
