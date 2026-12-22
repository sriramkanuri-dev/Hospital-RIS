#!/usr/bin/env python3
"""Create explicitly interim plots from the active persistent run trace."""
import csv, json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
trace=ROOT/"ns3-validation"/"mahdrl-six-hour-outage-seed95101.ticks.jsonl"
rows=[json.loads(line) for line in trace.open()]
if not rows: raise SystemExit("six-hour trace has no completed ticks")
out=ROOT/"ns3-validation"/"six-hour-interim-timeseries.csv"
keys=["time_s","battery_mean_j","battery_min_j","energy_spent_total_j","energy_unserved_total_j","pdr","weighted_aoi_s","enabled_sensors","rss_mib","ns3_rss_mib"]
with out.open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=keys); w.writeheader(); w.writerows({k:r.get(k) for k in keys} for r in rows)
fig,ax=plt.subplots(figsize=(8.2,4.5))
t=[r["time_s"]/3600 for r in rows]
ax.plot(t,[r["battery_mean_j"] for r in rows],label="Mean remaining sensor battery",lw=1.6)
ax.plot(t,[r["battery_min_j"] for r in rows],label="Minimum among 110 sensors",lw=1.3)
ax.set(xlabel="Simulated outage time (hours)",ylabel="Battery energy (J)",title=f"Integrated ns-3 battery run — INTERIM at {rows[-1]['time_s']/3600:.2f} h of 6 h")
ax.grid(alpha=.25); ax.legend(frameon=False)
fig.tight_layout(); fig.savefig(ROOT/"graphs"/"six-hour-battery-interim.png",dpi=300,bbox_inches="tight"); plt.close(fig)
print(json.dumps({"status":"INTERIM; not a completed six-hour validation","simulated_s":rows[-1]["time_s"],"duration_s_required":21600,"elapsed_fraction":rows[-1]["time_s"]/21600,"enabled_sensors":rows[-1]["enabled_sensors"],"battery_min_j":rows[-1]["battery_min_j"],"battery_mean_j":rows[-1]["battery_mean_j"],"pdr":rows[-1]["pdr"],"csv":str(out)},indent=2))
