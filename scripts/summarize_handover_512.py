#!/usr/bin/env python3
"""Summarize matched 512-RIS held-out AP-association evidence and plot it."""
import argparse, csv, json, math
from pathlib import Path
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"outputs/final-research/optimization-20261211"
OUT=BASE/"icu-handover-512-heldout"
FIG=ROOT/"outputs/final-research/figures"

def wilson(k,n):
    if not n:return [None,None]
    z=1.959963984540054;p=k/n;d=1+z*z/n
    c=(p+z*z/(2*n))/d;h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
    return [max(0,c-h),min(1,c+h)]

def load(folder,pattern):
    return [json.loads(p.read_text()) for p in sorted(folder.glob(pattern))]

def metric(name,rows,source):
    k=sum(x[source]["delivered"] for x in rows);n=sum(x[source]["offered"] for x in rows)
    return {"controller":name,"seeds":[x["seed"] for x in rows],"duration_s_per_seed":600,
      "icu_packets_delivered":k,"icu_packets_offered":n,"icu_pdr":k/n if n else None,
      "icu_pdr_wilson95":wilson(k,n),
      "hospital_pdr":sum(x["hospital"]["delivered"] for x in rows)/sum(x["hospital"]["offered"] for x in rows),
      "weighted_aoi_mean_s":sum(x["hospital_weighted_time_average_aoi_s"] for x in rows)/len(rows),
      "icu_mean_aoi_s":sum(x["icu"]["mean_time_average_aoi_s"] for x in rows)/len(rows),
      "worst_patient_mean_aoi_s":sum(x["hospital"]["worst_patient_mean_aoi_s"] for x in rows)/len(rows),
      "max_icu_instantaneous_peak_s":max(x["icu"]["max_instantaneous_peak_aoi_s"] for x in rows),
      "deadline_violation_fraction":sum(x["icu"]["deadline_violation_fraction"] for x in rows)/len(rows),
      "mean_hospital_handovers":sum(x["hospital"]["handovers"] for x in rows)/len(rows)}

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--folder",type=Path,default=OUT);ap.add_argument("--stem",default="handover")
    ap.add_argument("--hysteresis-db",type=float,default=5.);ap.add_argument("--residence-s",type=float,default=2.)
    args=ap.parse_args();folder=args.folder if args.folder.is_absolute() else ROOT/args.folder
    hysteresis=load(folder,"selected-balanced-50ms-heldout-seed*.json")
    sinr=load(BASE/"icu-long-sinr-512","selected-sinr-50ms-heldout-seed*.json")
    if len(hysteresis)!=3 or len(sinr)!=3: raise SystemExit("Expected three held-out runs for both matched arms")
    a=metric(f"balanced_hysteresis_{args.hysteresis_db:g}dB_residence_{args.residence_s:g}s",hysteresis,"icu")
    b=metric("sinr_reference",sinr,"icu")
    if a["seeds"]!=b["seeds"]:raise SystemExit("Seed mismatch")
    a["handover_reduction_vs_sinr_fraction"]=1-a["mean_hospital_handovers"]/b["mean_hospital_handovers"]
    doc={"protocol":{"topology":"110 beds, 10 ICU patients, 512 RIS elements","heldout_seeds":a["seeds"],
      "duration_s_per_seed":600,"same_config_workload_and_seeds":True,"evidence":"Python event-model simulation"},
      "results":[b,a]}
    (folder/"matched-summary.json").write_text(json.dumps(doc,indent=2)+"\n")
    fields=["controller","seeds","duration_s_per_seed","icu_packets_delivered","icu_packets_offered","icu_pdr","icu_pdr_wilson95","hospital_pdr","weighted_aoi_mean_s","icu_mean_aoi_s","worst_patient_mean_aoi_s","max_icu_instantaneous_peak_s","deadline_violation_fraction","mean_hospital_handovers","handover_reduction_vs_sinr_fraction"]
    with (folder/"matched-summary.csv").open("w",newline="") as f:
      w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(doc["results"])
    FIG.mkdir(parents=True,exist_ok=True)
    plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False})
    fig,ax=plt.subplots(figsize=(8.2,4.7));names=["SINR association","5 dB hysteresis\n+ 2 s residence"]
    vals=[100*b["icu_pdr"],100*a["icu_pdr"]];ci=[b["icu_pdr_wilson95"],a["icu_pdr_wilson95"]]
    ax.bar([0,1],vals,color=["#D9822B","#176B87"],width=.6)
    ax.errorbar([0,1],vals,yerr=[[x-100*v[0] for v,x in zip(ci,vals)],[100*v[1]-x for v,x in zip(ci,vals)]],fmt="none",ecolor="#222",capsize=4)
    ax.axhline(99.99,color="#246B45",ls="--",label="99.99% ICU target")
    ax.set_ylim(99.97,100.002);ax.set_ylabel("ICU packet delivery (%)");ax.set_xticks([0,1],names)
    ax.set_title("Held-out ICU reliability (3 × 600 s; pooled packet Wilson 95% CI)")
    ax.legend(frameon=False,loc="lower right")
    fig.tight_layout()
    fig.savefig(FIG/f"icu-reliability-{args.stem}-512.png",dpi=300,bbox_inches="tight")
    plt.close(fig)
    fig,ax=plt.subplots(figsize=(8.2,4.5));x=[0,1]
    hand=[b["mean_hospital_handovers"],a["mean_hospital_handovers"]]
    ax.bar(x,hand,color=["#D9822B","#176B87"],width=.6)
    ax.set_ylabel("Mean AP handovers per 600 s run")
    ax.set_xticks(x,names);ax.set_title("Handover reduction with AoI and delivery checks")
    ax2=ax.twinx();ax2.plot(x,[1000*b["weighted_aoi_mean_s"],1000*a["weighted_aoi_mean_s"]],"o-",color="#4E9A72",label="Weighted AoI")
    ax2.plot(x,[1000*b["max_icu_instantaneous_peak_s"],1000*a["max_icu_instantaneous_peak_s"]],"s--",color="#A23B3B",label="Maximum ICU peak")
    ax2.set_ylabel("AoI (ms)");ax2.legend(frameon=False,loc="upper right")
    fig.tight_layout()
    fig.savefig(FIG/f"handover-aoi-reliability-{args.stem}-512.png",dpi=300,bbox_inches="tight")
    plt.close(fig)
    print(json.dumps(doc["results"],indent=2))

if __name__=="__main__":main()
