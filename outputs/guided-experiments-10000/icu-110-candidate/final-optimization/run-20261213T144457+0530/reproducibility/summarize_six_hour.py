#!/usr/bin/env python3
"""Extract preserved six-hour outage evidence; does not rerun the simulation."""
import csv, json, statistics
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[6]
RUN=Path(__file__).resolve().parents[1]
source=ROOT/"outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T130053+0530/ns3-validation"
result=json.loads((source/"mahdrl-six-hour-outage-seed95101.json").read_text())
trace=source/"mahdrl-six-hour-outage-seed95101.ticks.jsonl"
patient=result["per_patient"]
depletion=[float(p["first_below_cold_start_s"]) for p in patient if p.get("first_below_cold_start_s") is not None]
summary={"evidence_class":"persistent ns-3 packet simulation plus modeled battery ledger",
 "source_result":str(source/"mahdrl-six-hour-outage-seed95101.json"),"source_tick_trace":str(trace),
 "configuration":"selected 110-bed topology; fixed 50 ms offered interval; 32 J initial per sensor; charger off; reflected-only; receiver-aware TPC; generator/UPS assumed for infrastructure",
 "duration_s":result["duration_s"],"generated":result["generated"],"received":result["received"],
 "pdr_generated_denominator":result["pdr"],"weighted_aoi_s":result["priority_weighted_aoi_s"],
 "max_instantaneous_aoi_s":result["maximum_peak_aoi_s"],"operational_sensors_final":0,
 "battery_initial_total_j":result["energy"]["battery_initial_total_j"],
 "battery_final_total_j":result["energy"]["battery_final_total_j"],
 "energy_spent_j":result["energy"]["spent_j"],"energy_unserved_j":result["energy"]["unserved_j"],
 "energy_leakage_j":result["energy"]["leakage_j"],"energy_stored_j":result["energy"]["stored_j"],
 "energy_residual_j":result["energy"]["residual_j"],"sensors_below_cold_start":len(depletion),
 "time_to_below_cold_start_s":{"minimum":min(depletion),"mean":statistics.mean(depletion),"maximum":max(depletion)},
 "cold_start_hours":{"minimum":min(depletion)/3600,"mean":statistics.mean(depletion)/3600,"maximum":max(depletion)/3600},
 "limitations":"This is the historical fixed-50-ms stress workload, not the selected adaptive sampling workload. PDR excludes packets that sensors stopped generating after battery depletion. All 110 sensors finished with zero energy; this fails six-hour backup. RF harvesting was disabled for the outage scenario."}
(RUN/"energy-validation/six-hour-integrated-outage-summary.json").write_text(json.dumps(summary,indent=2)+"\n")
with (RUN/"energy-validation/six-hour-per-patient-summary.csv").open("w",newline="") as f:
 fields=["patient_id","ward","priority","generated","received","pdr","mean_aoi_s","peak_aoi_s","first_below_cold_start_s","battery_final_j","energy_spent_j","energy_unserved_j","radio_data_j","sampling_j","radio_overhead_j","floor_j"]
 w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
 for p in patient:
  q=p["energy_totals_j"]; w.writerow({"patient_id":p["patient_id"],"ward":p["ward"],"priority":p["priority"],"generated":p["generated"],"received":p["received"],"pdr":p["pdr"],"mean_aoi_s":p["mean_aoi_s"],"peak_aoi_s":p["peak_aoi_s"],"first_below_cold_start_s":p["first_below_cold_start_s"],"battery_final_j":p["battery_final_j"],"energy_spent_j":q["spent_j"],"energy_unserved_j":q["unserved_j"],"radio_data_j":q["radio_data_j"],"sampling_j":q["sampling_j"],"radio_overhead_j":q["radio_overhead_j"],"floor_j":q["floor_j"]})
times=[]; means=[]; mins=[]; enabled=[]
with trace.open() as f:
 for line in f:
  d=json.loads(line); times.append(d["time_s"]); means.append(d["battery_mean_j"]);mins.append(d["battery_min_j"]);enabled.append(d["enabled_sensors"])
with (RUN/"energy-validation/six-hour-battery-timeseries.csv").open("w",newline="") as f:
 w=csv.writer(f);w.writerow(["sim_time_s","mean_battery_j","minimum_battery_j","enabled_sensors"]);w.writerows(zip(times,means,mins,enabled))
fig,ax=plt.subplots(figsize=(9,4.7),constrained_layout=True)
ax.plot(times,means,label="Mean battery",linewidth=1.1,color="#246a73")
ax.plot(times,mins,label="Minimum battery",linewidth=1.1,color="#ad343e")
ax.axhline(.01,color="black",linestyle="--",linewidth=1,label="0.01 J cold-start threshold")
ax.set(xlabel="Simulation time (s)",ylabel="Stored battery energy (J)",title="Completed 6 h ns-3 fixed-50-ms outage: modeled sensor battery depletion")
ax.grid(alpha=.25);ax.legend();fig.savefig(RUN/"graphs/six-hour-battery-outage-failure.png",dpi=300);plt.close(fig)
print(json.dumps(summary,indent=2))
