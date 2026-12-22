from pathlib import Path
import json, csv, math, hashlib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
out=Path(__file__).resolve().parent
rows=[]
for arm in ("heuristic", "frozen-best"):
    r=json.loads((out/f"{arm}-71001.json").read_text())
    icu=[p for p in r["per_patient"] if p["ward"]==11]
    n=sum(p["generated"] for p in icu); k=sum(p["received"] for p in icu)
    z=1.959963984540054; ph=k/n
    lower=(ph+z*z/(2*n)-z*math.sqrt(ph*(1-ph)/n+z*z/(4*n*n)))/(1+z*z/n)
    rows.append(dict(controller=arm,seed=r["seed"],generated=r["generated"],received=r["received"],icu_generated=n,icu_received=k,icu_wilson_lower=lower,icu_peak_ms=max(p["peak_aoi_s"] for p in icu)*1000,weighted_aoi_ms=r["priority_weighted_aoi_s"]*1000,worst_patient_mean_ms=max(p["mean_aoi_s"] for p in r["per_patient"])*1000,mac_final=r["mac_final_failures"],spent_j=r["energy"]["spent_j"],ledger_residual_j=r["energy"]["residual_j"]))
(out/"matched-summary.json").write_text(json.dumps(rows,indent=2)+"\n")
with (out/"matched-summary.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
plt.rcParams.update({"font.size":11})
fig,axes=plt.subplots(1,2,figsize=(9,4),layout="constrained")
for ax,key,label in zip(axes,["icu_peak_ms","spent_j"],["Maximum ICU AoI (ms)","Modeled sensor energy (J)"]):
    ax.bar(["Heuristic","Frozen MAHDRL"],[r[key] for r in rows],color=["#2878b5","#c44e52"])
    ax.set_ylabel(label);ax.spines[["top","right"]].set_visible(False)
axes[0].axhline(500,color="black",linestyle="--",label="500 ms target");axes[0].legend(frameon=False)
fig.suptitle("Matched development seed 71001, 60 s, 110 beds, 50 J")
fig.savefig(out/"matched-controller-reproduction.png",dpi=300);plt.close(fig)
print(json.dumps(rows,indent=2))
