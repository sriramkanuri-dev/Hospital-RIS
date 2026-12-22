#!/usr/bin/env python3
"""Plot measured development-seed ICU handover/tail diagnostic arms."""
import csv, json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"outputs/final-research/optimization-20261211"
FIG=ROOT/"outputs/final-research/figures"
plt.rcParams.update({"font.size":9,"axes.spines.top":False,"axes.spines.right":False,"axes.grid":True,"grid.alpha":.25})

def main():
    study=json.loads((OUT/"icu-critical-handover-dev3/summary.json").read_text())
    ref=json.loads((OUT/"icu-critical-handover-reference/summary.json").read_text())["runs"]
    rows=[]
    for x in study["summary"]:
        rows.append({"arm":x["arm"],"seeds":"2311;2312","duration_s_per_seed":120,
          "max_icu_peak_s":x["max_icu_peak_s"],"icu_mean_aoi_s":x["icu_mean_aoi_s"],
          "weighted_aoi_s":x["hospital_weighted_aoi_mean_s"],"hospital_pdr":x["hospital_pdr"],
          "icu_pdr":x["icu_pdr"],"mean_total_handovers":x["mean_total_handovers"],
          "mean_icu_handovers":x["mean_icu_handovers"],"deadline_violation":x["deadline_violation_mean"]})
    rows.append({"arm":"sinr-unrestricted-reference","seeds":"2311;2312","duration_s_per_seed":120,
      "max_icu_peak_s":max(r["icu"]["max_instantaneous_peak_aoi_s"] for r in ref),
      "icu_mean_aoi_s":float(np.mean([r["icu"]["mean_time_average_aoi_s"] for r in ref])),
      "weighted_aoi_s":float(np.mean([r["hospital_weighted_time_average_aoi_s"] for r in ref])),
      "hospital_pdr":sum(r["hospital"]["delivered"] for r in ref)/sum(r["hospital"]["offered"] for r in ref),
      "icu_pdr":sum(r["icu"]["delivered"] for r in ref)/sum(r["icu"]["offered"] for r in ref),
      "mean_total_handovers":float(np.mean([r["hospital"]["handovers"] for r in ref])),
      "mean_icu_handovers":float(np.mean([r["icu"]["handovers"] for r in ref])),
      "deadline_violation":float(np.mean([r["icu"]["deadline_violation_fraction"] for r in ref]))})
    FIG.mkdir(parents=True,exist_ok=True); data=OUT/"icu-critical-handover-development.csv"
    with data.open("w",newline="") as f:
      w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    labels=[r["arm"] for r in rows];x=np.arange(len(rows));fig,ax=plt.subplots(1,2,figsize=(11,4.2),constrained_layout=True)
    ax[0].bar(x,[r["max_icu_peak_s"]*1000 for r in rows],color=["#59636e" if "sinr" in r["arm"] else "#167d8d" if "hys1" in r["arm"] else "#4676a9" for r in rows])
    ax[0].axhline(500,color="#ae3b27",ls="--",label="500 ms objective");ax[0].set_ylabel("Maximum ICU instantaneous AoI (ms)");ax[0].legend(frameon=False)
    ax[1].bar(x,[r["mean_total_handovers"] for r in rows],color=["#59636e" if "sinr" in r["arm"] else "#167d8d" if "hys1" in r["arm"] else "#4676a9" for r in rows])
    ax[1].set_ylabel("Mean hospital handovers per 120 s")
    for a in ax:a.set_xticks(x,labels,rotation=35,ha="right")
    fig.suptitle("Development diagnostic only · matched seeds 2311–2312 · 120 s per run")
    fig.savefig(FIG/"icu-handover-tail-development.png",dpi=300,bbox_inches="tight");plt.close(fig)
    print(f"wrote {FIG/'icu-handover-tail-development.png'} and {data}")

if __name__=="__main__":main()
