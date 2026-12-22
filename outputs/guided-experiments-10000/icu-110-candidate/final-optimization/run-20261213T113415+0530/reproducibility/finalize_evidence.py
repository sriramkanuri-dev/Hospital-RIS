#!/usr/bin/env python3
"""Create final measured summaries/figures and preservation comparison."""
from __future__ import annotations
import csv, hashlib, json, math
from pathlib import Path
import statistics
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
PROJECT = Path(__file__).resolve().parents[6]
POST = ROOT / "statistics/post-watchdog-development.json"
post = json.loads(POST.read_text())
rows = post["results"]

def val(r, key):
    return r["deadline"]["violation_rate"] if key == "deadline_rate" else r[key]

cols = ["seed", "controller", "generated", "received", "hospital_pdr", "weighted_aoi_s",
        "icu_pdr", "icu_mean_aoi_s", "icu_max_peak_aoi_s", "deadline_rate",
        "confirmed_handovers", "watchdog_reassociations", "arp_drops"]
with (ROOT / "statistics/post-watchdog-development.csv").open("w", newline="") as f:
    w=csv.DictWriter(f, fieldnames=cols); w.writeheader()
    for r in rows: w.writerow({k:(r["deadline"]["violation_rate"] if k=="deadline_rate" else r[k]) for k in cols})

# Matched seed comparisons only; no inferential claim from n=2.
matched=[]
for seed in sorted(set(r["seed"] for r in rows)):
    pair={r["controller"]:r for r in rows if r["seed"]==seed}
    if set(pair)=={"mahdrl","heuristic"}:
        matched.append({"seed":seed, **{f"{k}_mahdrl":pair["mahdrl"][k] for k in ("hospital_pdr","weighted_aoi_s","icu_pdr","icu_mean_aoi_s","icu_max_peak_aoi_s","confirmed_handovers")},
                        **{f"{k}_heuristic":pair["heuristic"][k] for k in ("hospital_pdr","weighted_aoi_s","icu_pdr","icu_mean_aoi_s","icu_max_peak_aoi_s","confirmed_handovers")}})
(ROOT/"statistics/matched-post-watchdog-seeds.json").write_text(json.dumps({"matched_pairs":matched,"interpretation":"Only seeds 94901 and 94902 have both controllers in this post-correction run. Descriptive matched evidence only; n=2 is not sufficient for inferential superiority claims.","source":str(POST)},indent=2)+"\n")

plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False})
metrics=[("hospital_pdr","Hospital PDR (%)",100),("icu_pdr","ICU PDR (%)",100),
         ("weighted_aoi_s","Priority-weighted AoI (ms)",1000),("icu_mean_aoi_s","ICU mean AoI (ms)",1000),
         ("icu_max_peak_aoi_s","Maximum ICU peak AoI (ms)",1000),("deadline_rate","Matured-packet deadline violations (%)",100)]
fig,axes=plt.subplots(2,3,figsize=(12,7.2)); colors={"mahdrl":"#315a9a","heuristic":"#d27a2c"}
for ax,(key,label,mul) in zip(axes.flat,metrics):
    for j,ctrl in enumerate(("mahdrl","heuristic")):
        rr=[r for r in rows if r["controller"]==ctrl]
        ax.scatter([j]*len(rr),[val(r,key)*mul for r in rr],s=42,color=colors[ctrl],label=ctrl.upper() if key==metrics[0][0] else None,zorder=3)
        if rr: ax.hlines(statistics.mean(val(r,key)*mul for r in rr),j-.18,j+.18,color=colors[ctrl],linewidth=2)
    ax.set_xticks([0,1],["MAHDRL","Heuristic"]); ax.set_ylabel(label); ax.grid(axis="y",alpha=.25)
axes[0,0].legend(frameon=False)
fig.suptitle("Post-correction persistent ns-3.44 development runs (60 s, 110 sensors)",fontweight="bold")
fig.text(.5,.01,"Points are individual seeds; horizontal marks are arithmetic means. Development evidence only; not held-out confirmation.",ha="center",fontsize=8)
fig.tight_layout(rect=(0,.04,1,.95)); fig.savefig(ROOT/"graphs/post-watchdog-matched-development.png",dpi=300,bbox_inches="tight"); plt.close(fig)

# Preservation audit of original snapshot targets.
snap=json.loads((ROOT/"preservation-audit/before-optimization.json").read_text())
items=[]
for ent in snap["files"]:
    p=Path(ent["path"])
    if p.is_file():
        h=hashlib.sha256(p.read_bytes()).hexdigest(); status="unchanged" if h==ent["sha256"] else "changed"
    else: h=None; status="missing"
    items.append({"path":ent["path"],"before_sha256":ent["sha256"],"after_sha256":h,"status":status})
report={"run_id":snap["run_id"],"snapshotted_files":len(items),"unchanged":sum(x["status"]=="unchanged" for x in items),"changed":sum(x["status"]=="changed" for x in items),"missing":sum(x["status"]=="missing" for x in items),"files":items}
(ROOT/"preservation-audit/after-optimization.json").write_text(json.dumps(report,indent=2)+"\n")

print(json.dumps({"root":str(ROOT),"run_count":len(rows),"matched_pairs":len(matched),"preservation":{k:report[k] for k in ("snapshotted_files","unchanged","changed","missing")},"graph":str(ROOT/"graphs/post-watchdog-matched-development.png")},indent=2))
