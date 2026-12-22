#!/usr/bin/env python3
"""Publication-style 300-dpi PNGs from the current measured evidence only."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

P=Path.cwd(); RUN=P/"outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T130053+0530"
cmp=RUN/"controller-comparisons"; graphs=RUN/"graphs"; graphs.mkdir(exist_ok=True)
names=[("MAHDRL","mahdrl-seed95201-dynamic-arp.json"),
       ("MAHDRL + geometry RIS","mahdrl-geometry-ris-seed95201.json"),
       ("Heuristic","heuristic-seed95201-dynamic-arp.json")]
data=[]
for name,file in names:
    d=json.loads((cmp/file).read_text()); icu=[x for x in d["per_patient"] if x["ward"]==11]
    data.append({"name":name,"hospital_pdr_pct":100*d["pdr"],"weighted_aoi_ms":1000*d["priority_weighted_aoi_s"],
      "icu_pdr_pct":100*sum(x["received"] for x in icu)/sum(x["generated"] for x in icu),
      "icu_mean_aoi_ms":1000*sum(x["mean_aoi_s"] for x in icu)/len(icu),
      "icu_max_peak_ms":1000*max(x["peak_aoi_s"] for x in icu),
      "hospital_max_peak_ms":1000*d["maximum_peak_aoi_s"],
      "confirmed_handovers":sum(x.get("handover_confirmations",0) for x in d["per_patient"]),
      "icu_confirmed_handovers":sum(x.get("handover_confirmations",0) for x in icu),
      "ris_codes":d["final_ris_codes"],"result_file":str((cmp/file).resolve())})
(RUN/"statistics/seed95201-ris-ablation.json").write_text(json.dumps({"seed":95201,"duration_s":60,"development_only":True,"results":data},indent=2)+"\n")
metrics=[("hospital_pdr_pct","Hospital PDR (%)",True),("weighted_aoi_ms","Priority-weighted AoI (ms)",False),
         ("icu_pdr_pct","ICU PDR (%)",True),("icu_mean_aoi_ms","ICU mean AoI (ms)",False),
         ("icu_max_peak_ms","Maximum instantaneous ICU AoI (ms)",False)]
fig,axs=plt.subplots(1,5,figsize=(16,4.2))
colors=["#315a9a","#26866a","#d27a2c"]
for ax,(key,label,higher) in zip(axs,metrics):
    vals=[x[key] for x in data]
    ax.bar(range(3),vals,color=colors,width=.68)
    ax.set_xticks(range(3),["MAHDRL","MAHDRL +\ngeometry RIS","Heuristic"],rotation=15,ha="right")
    ax.set_ylabel(label);ax.grid(axis="y",alpha=.25);ax.set_axisbelow(True)
fig.suptitle("Matched 60-s persistent ns-3.44 development comparison (seed 95201)",fontweight="bold")
fig.text(.5,.01,"Same 110-bed topology, 20 Hz workload, channels, TPC and initialization. One seed; descriptive only.",ha="center",fontsize=8)
fig.tight_layout(rect=(0,.08,1,.91));fig.savefig(graphs/"seed95201-controller-ris-ablation.png",dpi=300,bbox_inches="tight");plt.close(fig)

ticks=RUN/"ns3-validation/mahdrl-six-hour-outage-seed95101.ticks.jsonl"
if ticks.exists() and ticks.stat().st_size:
    rows=[json.loads(s) for s in ticks.open() if s.strip()]
    fig,ax=plt.subplots(figsize=(8,4.6)); t=[r["time_s"]/3600 for r in rows]
    ax.plot(t,[r["battery_mean_j"] for r in rows],label="Mean battery energy",color="#315a9a")
    ax.plot(t,[r["battery_min_j"] for r in rows],label="Minimum patient battery",color="#ba4c4c")
    ax.set_xlabel("Simulated time (hours)");ax.set_ylabel("Battery energy (J)");ax.grid(alpha=.25);ax.legend(frameon=False)
    last=rows[-1]["time_s"]
    suffix="— IN PROGRESS" if last<21600 else ""
    ax.set_title(f"110-sensor ns-3-linked outage ledger{suffix}\n{last:.0f} of 21,600 simulated seconds")
    fig.tight_layout();fig.savefig(graphs/"six-hour-battery-progress.png",dpi=300,bbox_inches="tight");plt.close(fig)

print(json.dumps({"comparison_graph":str((graphs/"seed95201-controller-ris-ablation.png").resolve()),
                  "battery_graph":str((graphs/"six-hour-battery-progress.png").resolve()) if ticks.exists() else None,
                  "results":data},indent=2))
