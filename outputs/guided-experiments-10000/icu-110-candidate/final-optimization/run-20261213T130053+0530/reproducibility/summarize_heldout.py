#!/usr/bin/env python3
"""Summarize the frozen, matched three-seed ns-3 controller comparison."""
import csv
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "controller-comparisons"
OUT = ROOT / "statistics"
ARMS = {"mahdrl": "mahdrl", "hybrid": "hybrid", "heuristic": "heuristic"}
SEEDS = (95301, 95302, 95303)

def load(arm, seed):
    return json.loads((INPUT / f"{arm}-seed{seed}-heldout.json").read_text())

def metrics(d):
    pp = d["per_patient"]
    icu = [p for p in pp if p["ward"] == 11]
    return {
        "hospital_pdr": d["received"] / d["generated"],
        "hospital_weighted_aoi_s": d["priority_weighted_aoi_s"],
        "icu_pdr": sum(p["received"] for p in icu) / sum(p["generated"] for p in icu),
        "icu_mean_aoi_s": statistics.mean(p["mean_aoi_s"] for p in icu),
        "icu_max_instantaneous_aoi_s": max(p["peak_aoi_s"] for p in icu),
        "worst_patient_average_aoi_s": max(p["mean_aoi_s"] for p in pp),
        "handover_confirmations": sum(p["handover_confirmations"] for p in pp),
        "deadline_violation_rate": d["deadline_validation"]["counts"]["violation_rate"],
        "deadline_violations": d["deadline_validation"]["counts"]["deadline_violations"],
        "generated": d["generated"], "received": d["received"],
        "maximum_peak_aoi_s": d["maximum_peak_aoi_s"],
        "mac_final_failures": d["mac_final_failures"],
        "energy_unserved_j": d["energy"]["unserved_j"],
        "ris_policy": d["ris_policy"], "wall_s": d["wall_s"],
    }

rows=[]
for arm in ARMS:
    for seed in SEEDS:
        d=load(arm,seed)
        rows.append({"arm":arm,"seed":seed,**metrics(d)})
with (OUT/"frozen-heldout-per-run.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

summary={"design":{"seeds":list(SEEDS),"arms":list(ARMS),"duration_s_per_run":60,
                    "matched":True,"purpose":"fresh held-out confirmation; descriptive with n=3",
                    "primary_metric":"hospital weighted time-average AoI",
                    "practical_difference_threshold_s":0.001,
                    "note":"The short run and three seed clusters do not support a strong tail-reliability claim."},
         "arms":{},"paired_comparisons":[]}
metrics_names=["hospital_pdr","hospital_weighted_aoi_s","icu_pdr","icu_mean_aoi_s",
               "icu_max_instantaneous_aoi_s","worst_patient_average_aoi_s",
               "handover_confirmations","deadline_violation_rate"]
for arm in ARMS:
    ar=[r for r in rows if r["arm"]==arm]
    summary["arms"][arm]={}
    for metric in metrics_names:
        vals=[r[metric] for r in ar]
        summary["arms"][arm][metric]={"mean":statistics.mean(vals),
          "sd_sample":statistics.stdev(vals),"min":min(vals),"max":max(vals),
          "values":vals}

# Paired t intervals/tests; explicitly descriptive at only three independent seeds.
try:
    from scipy import stats
    tcrit=float(stats.t.ppf(.975,2))
    for arm in ARMS:
        for metric in metrics_names:
            item=summary["arms"][arm][metric]
            se=item["sd_sample"]/(len(SEEDS)**.5)
            item["ci95_t_low"]=item["mean"]-tcrit*se
            item["ci95_t_high"]=item["mean"]+tcrit*se
    for comparator in ("heuristic","hybrid"):
        for metric in ("hospital_weighted_aoi_s","hospital_pdr","icu_pdr",
                       "icu_mean_aoi_s","icu_max_instantaneous_aoi_s"):
            ma=[next(r[metric] for r in rows if r["arm"]=="mahdrl" and r["seed"]==s) for s in SEEDS]
            co=[next(r[metric] for r in rows if r["arm"]==comparator and r["seed"]==s) for s in SEEDS]
            diff=[a-b for a,b in zip(ma,co)]
            mean=statistics.mean(diff); sd=statistics.stdev(diff)
            se=sd/(len(diff)**.5)
            tt=stats.ttest_rel(ma,co)
            dz=mean/sd if sd else None
            summary["paired_comparisons"].append({"a":"mahdrl","b":comparator,
              "metric":metric,"mean_difference_a_minus_b":mean,"sd_difference":sd,
              "ci95_t_low":mean-tcrit*se,"ci95_t_high":mean+tcrit*se,
              "paired_t_p_two_sided":float(tt.pvalue),"cohens_dz":dz,
              "n_seed_clusters":3,"interpretation":"exploratory; do not claim superiority from this sample"})
except Exception as e:
    summary["statistics_note"] = f"Paired inference unavailable: {e}"

# The matched heuristic has zero confirmed handovers in each run, so percentage
# reduction has denominator zero and is undefined, not a pass.
summary["handover_interpretation"]={"mahdrl_by_seed":{str(s):next(r["handover_confirmations"] for r in rows if r["arm"]=="mahdrl" and r["seed"]==s) for s in SEEDS},
 "heuristic_by_seed":{str(s):next(r["handover_confirmations"] for r in rows if r["arm"]=="heuristic" and r["seed"]==s) for s in SEEDS},
 "percent_reduction":"undefined when matched comparator has zero handovers"}
(OUT/"frozen-heldout-statistics.json").write_text(json.dumps(summary,indent=2)+"\n")
# Run-level dots retain the seed variation; bars show only these three-seed
# descriptive means.  The dashed line marks the strictest plotted target.
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from pathlib import Path as _Path
GRAPH = ROOT / "graphs" / "frozen-heldout-controller-comparison.png"
GRAPH.parent.mkdir(parents=True, exist_ok=True)
names=["MAHDRL", "MAHDRL + geometry RIS", "Heuristic"]
keys=["mahdrl", "hybrid", "heuristic"]
spec=[("hospital_weighted_aoi_s", "Weighted AoI (ms)", 400., 1000.),
      ("icu_pdr", "ICU packet delivery (%)", 99.99, 100.),
      ("icu_max_instantaneous_aoi_s", "Maximum ICU instantaneous AoI (ms)", 500., 1000.)]
fig,axes=plt.subplots(1,3,figsize=(13,4.2))
colors=["#4169a1", "#7b61a8", "#168c7a"]
for ax,(metric,label,target,mult) in zip(axes,spec):
    means=[summary["arms"][k][metric]["mean"]*mult for k in keys]
    ax.bar(range(3),means,color=colors,alpha=.78)
    for i,k in enumerate(keys):
        vals=[r[metric]*mult for r in rows if r["arm"]==k]
        ax.scatter([i]*len(vals),vals,color="#222222",s=25,zorder=3)
    ax.axhline(target,color="#bd3d3a",linestyle="--",linewidth=1,label=f"target {target:g}")
    ax.set_ylabel(label); ax.set_xticks(range(3),names,rotation=18,ha="right")
    ax.grid(axis="y",alpha=.22); ax.legend(frameon=False,fontsize=8)
fig.suptitle("Matched persistent ns-3 evaluation · 3 fresh seeds · 60 s/run")
fig.tight_layout(); fig.savefig(GRAPH,dpi=300,bbox_inches="tight"); plt.close(fig)
print(json.dumps({"n_runs":len(rows),"arms":summary["arms"],"handover":summary["handover_interpretation"]},indent=2))
