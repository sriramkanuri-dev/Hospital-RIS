#!/usr/bin/env python3
"""Regenerate the preserved 500-update training plots as 300-DPI PNG + CSV."""
import csv,json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"outputs/guided-experiments-500"
OUT=BASE/"graphs"
ARMS=("control","guided","freshness","curriculum")
plt.rcParams.update({"figure.dpi":300,"savefig.dpi":300,"font.size":9,
                     "axes.spines.top":False,"axes.spines.right":False,
                     "axes.grid":True,"grid.alpha":.22})

def save_line(name,title,ylabel,key):
    fig,ax=plt.subplots(figsize=(7.4,4.2)); rows=[]
    for arm in ARMS:
        p=BASE/arm/"metrics.jsonl"
        if not p.exists():continue
        series=[json.loads(x) for x in p.read_text().splitlines() if x.strip()]
        pts=[(r.get("update",i+1),r[key]) for i,r in enumerate(series) if r.get(key) is not None]
        if pts:
            ax.plot([x for x,_ in pts],[y for _,y in pts],lw=1.25,label=arm)
            rows.extend((arm,x,y) for x,y in pts)
    if not rows:plt.close(fig);return
    ax.set_xlabel("PPO update");ax.set_ylabel(ylabel);ax.set_title(title);ax.legend(frameon=False,ncol=2)
    fig.tight_layout();fig.savefig(OUT/f"{name}.png",dpi=300,bbox_inches="tight");plt.close(fig)
    with (OUT/f"{name}.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(("arm","update","value"));w.writerows(rows)

def save_eval(name,title,ylabel,key,scale=1.):
    groups=[]
    for arm in ARMS:
        p=BASE/arm/"evaluation.json"
        if not p.exists():continue
        for r in json.loads(p.read_text()):
            if key in r and r[key] is not None:groups.append((arm,r.get("seed"),float(r[key])*scale))
    if not groups:return
    labels=list(dict.fromkeys(x[0] for x in groups)); vals=[[x[2] for x in groups if x[0]==label] for label in labels]
    means=[np.mean(v) for v in vals];errs=[np.std(v,ddof=1) if len(v)>1 else 0 for v in vals]
    fig,ax=plt.subplots(figsize=(7.4,4.2));bars=ax.bar(range(len(labels)),means,yerr=errs,capsize=4,color=["#176B87","#50A3A2","#D9822B","#805AD5"][:len(labels)])
    ax.set_xticks(range(len(labels)),labels);ax.set_ylabel(ylabel);ax.set_title(title);ax.bar_label(bars,fmt="%.3g",padding=3);fig.tight_layout()
    fig.savefig(OUT/f"{name}.png",dpi=300,bbox_inches="tight");plt.close(fig)
    with (OUT/f"{name}.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(("arm","seed","value"));w.writerows((a,s,v) for a,s,v in groups)

def rectenna(name,title,ylabel,key,scale=1.):
    p=ROOT/"outputs/final-research/icu-research/rectenna-validation/rectenna-curve.csv"
    with p.open(newline="") as f: rows=list(csv.DictReader(f))
    x=np.array([float(r["input_dbm"]) for r in rows]);y=np.array([float(r[key])*scale for r in rows])
    fig,ax=plt.subplots(figsize=(7.4,4.2));ax.plot(x,y,marker="o",ms=2.5,lw=1.4,color="#176B87")
    ax.set_xlabel("Rectenna RF input (dBm)");ax.set_ylabel(ylabel);ax.set_title(title);ax.grid(True,which="both",alpha=.22)
    fig.tight_layout();fig.savefig(OUT/f"{name}.png",dpi=300,bbox_inches="tight");plt.close(fig)
    with (OUT/f"{name}.csv").open("w",newline="") as f:
        w=csv.writer(f);w.writerow(("input_dbm",key));w.writerows((a,b) for a,b in zip(x,y))

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    for name,title,label,key in [
      ("train_episode_reward","Training reward","Reward (per episode)","episode_reward"),
      ("train_weighted_aoi_s","Training priority-weighted AoI","AoI (s)","weighted_aoi_s"),
      ("train_evaluation_aoi_s","Greedy evaluation AoI during training","AoI (s)","evaluation_aoi_s"),
      ("train_pdr","Training packet delivery","PDR","pdr"),
      ("train_deadline_violations","Training deadline violations","Fraction","deadline_violations"),
      ("train_mean_harvested_j","Training harvested energy","Harvested energy (J/update)","mean_harvested_j"),
      ("train_battery_depletion_rate","Training battery depletion","Fraction of sensors","battery_depletion_rate"),
      ("train_battery_percent","Training battery state of charge","Battery (%)","battery_percent"),
      ("train_charging_w","Training charging power","Power (W)","charging_w"),
      ("train_energy_outage_fraction","Training energy outage fraction","Fraction","energy_outage_fraction"),
      ("train_steps_per_second","Training throughput","Updates/s","steps_per_second"),
      ("train_peak_rss_mib","Training peak memory","RSS (MiB)","peak_rss_mib"),
      ("train_critical_aoi","Critical-patient AoI during training","AoI (s)","critical_aoi_s"),
      ("train_moderate_aoi","Moderate-patient AoI during training","AoI (s)","moderate_aoi_s"),
      ("train_normal_aoi","Normal-patient AoI during training","AoI (s)","normal_aoi_s")]:save_line(name,title,label,key)
    for name,title,label,key,scale in [
      ("eval_weighted_time_average_aoi_s","Held-out priority-weighted AoI","AoI (s)","weighted_time_average_aoi_s",1),
      ("eval_final_cohort_pdr","Held-out patient packet delivery","PDR (%)","final_cohort_pdr",100),
      ("eval_deadline_violation_fraction","Held-out deadline violations","Fraction","deadline_violation_fraction",1),
      ("eval_mean_stored_j","Held-out average stored battery energy","Energy (J)","mean_stored_j",1),
      ("eval_mean_net_battery_j","Held-out net battery energy","Energy (J)","mean_net_battery_j",1),
      ("eval_mean_per_patient_goodput_bps","Held-out per-patient goodput","Goodput (bit/s)","mean_per_patient_goodput_bps",1),
      ("eval_aoi_p95_s","Held-out 95th percentile AoI","AoI (s)","aoi_p95_s",1)]:save_eval(name,title,label,key,scale)
    rectenna("rectenna_output_v","Rectenna simulated DC output voltage","Output voltage (V)","output_v")
    rectenna("rectenna_efficiency_available","Rectenna simulated conversion efficiency","Efficiency (%)","efficiency_available",100)
    rectenna("rectenna_dc_w","Rectenna simulated DC output power","DC power (W)","dc_w")
    print("Regenerated training and rectenna graphs as 300-DPI PNG with plotted-data CSVs")

if __name__=="__main__":main()
