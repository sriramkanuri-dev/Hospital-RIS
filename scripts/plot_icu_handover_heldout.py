#!/usr/bin/env python3
"""Matched held-out graph for selected, SINR, and ICU-tail configurations."""
import csv,json,statistics
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"outputs/final-research/optimization-20261211"
FIG=ROOT/"outputs/final-research/figures"

def load(pattern,folder):return [json.loads(p.read_text()) for p in sorted(folder.glob(pattern))]
def main():
 selected=load("selected-balanced-50ms-heldout-seed*.json",BASE/"icu-handover3-512-heldout")
 legacy_sinr=load("selected-sinr-50ms-heldout-seed*.json",BASE/"icu-long-sinr-512")
 sinr=load("selected-sinr-50ms-heldout-seed*.json",BASE/"icu-sinr-selected-controls-heldout")
 tail=load("selected-balanced-50ms-heldout-seed*.json",BASE/"icu-tail-hys1-heldout")
 if not (len(selected)==len(legacy_sinr)==len(sinr)==len(tail)==3):raise SystemExit("Expected 3 held-out runs per arm")
 seeds=lambda rows:[r["seed"] for r in rows]
 if not (seeds(selected)==seeds(legacy_sinr)==seeds(sinr)==seeds(tail)):raise SystemExit("Held-out seed mismatch")
 rows=[]
 for label,data in (("Legacy SINR 1.5 dB / 1 s",legacy_sinr),("Selected balanced 3 dB / 2 s",selected),
                    ("SINR with selected 3 dB / 2 s",sinr),("ICU override 1 dB / 0.25 s",tail)):
  hosp=[r["hospital"] for r in data];icu=[r["icu"] for r in data]
  rows.append({"controller":label,"seeds":";".join(map(str,seeds(data))),"duration_s_per_seed":600,
   "weighted_aoi_mean_s":statistics.mean(r["hospital_weighted_time_average_aoi_s"] for r in data),
   "icu_mean_aoi_s":statistics.mean(r["mean_time_average_aoi_s"] for r in icu),
   "worst_patient_mean_aoi_s":statistics.mean(r["worst_patient_mean_aoi_s"] for r in hosp),
   "maximum_icu_instantaneous_aoi_s":max(r["max_instantaneous_peak_aoi_s"] for r in icu),
   "hospital_pdr":sum(r["delivered"] for r in hosp)/sum(r["offered"] for r in hosp),
   "icu_pdr":sum(r["delivered"] for r in icu)/sum(r["offered"] for r in icu),
   "hospital_handovers_mean":statistics.mean(r["handovers"] for r in hosp),
   "icu_handovers_mean":statistics.mean(r["handovers"] for r in icu),
   "deadline_violations":statistics.mean(r["deadline_violation_fraction"] for r in icu)})
 reference=next(r["hospital_handovers_mean"] for r in rows if r["controller"]=="SINR with selected 3 dB / 2 s")
 for r in rows:r["handover_reduction_vs_sinr"] = 1-r["hospital_handovers_mean"]/reference
 output=BASE/"icu-handover-tail-heldout";output.mkdir(parents=True,exist_ok=True)
 with (output/"comparison.csv").open("w",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 (output/"comparison.json").write_text(json.dumps({"protocol":{"matched_seeds":seeds(selected),"duration_s_per_seed":600,"topology":"110 beds, 11 shared passive RIS, 11 dedicated RF chargers, 23 APs","evidence":"Python event model"},"results":rows},indent=2)+"\n")
 FIG.mkdir(parents=True,exist_ok=True);x=np.arange(len(rows));fig,ax=plt.subplots(1,2,figsize=(11,4.2),constrained_layout=True)
 labels=[r["controller"] for r in rows];colors=["#bd7935","#176b87","#59636e","#8c568d"]
 ax[0].bar(x,[1000*r["maximum_icu_instantaneous_aoi_s"] for r in rows],color=colors)
 ax[0].axhline(500,color="#a62f2f",ls="--",label="500 ms target");ax[0].set_ylabel("Maximum ICU AoI (ms)");ax[0].legend(frameon=False)
 ax[1].bar(x,[r["hospital_handovers_mean"] for r in rows],color=colors)
 ax[1].axhline(.5*reference,color="#a62f2f",ls="--",label="50% reduction threshold");ax[1].set_ylabel("Mean hospital AP handovers / 600 s");ax[1].legend(frameon=False)
 for a in ax:a.set_xticks(x,labels,rotation=21,ha="right")
 fig.suptitle("Matched held-out comparison · seeds 2303–2305 · 600 s each")
 fig.savefig(FIG/"icu-handover-tail-heldout.png",dpi=300,bbox_inches="tight");plt.close(fig)
 print(output/"comparison.json",FIG/"icu-handover-tail-heldout.png")
if __name__=="__main__":main()
