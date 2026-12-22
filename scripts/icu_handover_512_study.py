#!/usr/bin/env python3
"""Development sweep for handover/freshness trade-offs on the 512-RIS config."""
import argparse,csv,json,statistics
from dataclasses import replace
from pathlib import Path
from icu_event_driven_study import evaluate
from wardrl.hospital.presets import ADAPTIVE_CLOSED_LOOP,DEPLOYMENT
from wardrl.hospital.settings import HospitalSettings

CASES={
 "sinr-reference":{"association_mode":"sinr","handover_hysteresis_db":1.5,"min_residence_s":1.,"handover_penalty":.2},
 "balanced-current":{"association_mode":"balanced","handover_hysteresis_db":1.5,"min_residence_s":1.,"handover_penalty":.2},
 "balanced-hyst3-res2":{"association_mode":"balanced","handover_hysteresis_db":3.,"min_residence_s":2.,"handover_penalty":.2},
 "balanced-hyst5-res2":{"association_mode":"balanced","handover_hysteresis_db":5.,"min_residence_s":2.,"handover_penalty":.2},
 "balanced-aoi-reliability":{"association_mode":"balanced","handover_hysteresis_db":1.5,"min_residence_s":1.,"handover_penalty":.2},
}
POLICY={"balanced-aoi-reliability":"aoi_reliability"}

def main():
 p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True)
 p.add_argument("--seeds",type=int,nargs="+",default=(2311,2312));p.add_argument("--duration-s",type=float,default=120.)
 a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True);base=HospitalSettings.load("configs/hospital_v2_ris512_candidate.json")
 common={**DEPLOYMENT,**ADAPTIVE_CLOSED_LOOP,"interval_s":.05,"event_driven_packets":True,
   "initial_battery_j":base.network.battery_capacity_j,"patient_aoi_target_s":.45,
   "priority_change_probability":.002}
 rows=[];steps=round(a.duration_s/.05)
 for name,overrides in CASES.items():
  settings=HospitalSettings(base.topology,replace(base.network,**{**common,**overrides}),base.radio,base.infrastructure_power)
  for seed in a.seeds:
   path=a.output/f"{name}-seed{seed}.json"
   policy=POLICY.get(name,"fair")
   row=json.loads(path.read_text()) if path.exists() else evaluate(settings,policy,"event-driven",seed,steps)
   row.update(case=name,seed=seed,association_parameters=overrides)
   path.write_text(json.dumps(row,indent=2)+"\n");rows.append(row)
   row["scheduler_policy"]=policy;path.write_text(json.dumps(row,indent=2)+"\n")
   print(f"{name}/{policy} seed={seed} handovers={row['hospital']['handovers']} weighted={row['hospital_weighted_time_average_aoi_s']:.3f}s "
     f"worst={row['hospital']['worst_patient_mean_aoi_s']:.3f}s PDR={row['hospital']['pdr']*100:.4f}% peak={row['icu']['max_instantaneous_peak_aoi_s']:.3f}s",flush=True)
 baseline=statistics.mean(r["hospital"]["handovers"] for r in rows if r["case"]=="sinr-reference")
 summaries=[]
 for name in CASES:
  g=[r for r in rows if r["case"]==name];hs=statistics.mean(r["hospital"]["handovers"] for r in g)
  summaries.append({"case":name,"seeds":a.seeds,"duration_s":a.duration_s,
   "handovers_mean":hs,"handover_reduction_vs_sinr":1-hs/max(1,baseline),
   "weighted_aoi_mean_s":statistics.mean(r["hospital_weighted_time_average_aoi_s"] for r in g),
   "icu_mean_aoi_s":statistics.mean(r["icu"]["mean_time_average_aoi_s"] for r in g),
   "worst_patient_mean_aoi_s":statistics.mean(r["hospital"]["worst_patient_mean_aoi_s"] for r in g),
   "hospital_pdr_mean":statistics.mean(r["hospital"]["pdr"] for r in g),
   "icu_pdr_mean":statistics.mean(r["icu"]["pdr"] for r in g),
   "deadline_violation_mean":statistics.mean(r["hospital"]["deadline_violation_fraction"] for r in g),
   "icu_max_peak_s":max(r["icu"]["max_instantaneous_peak_aoi_s"] for r in g)})
 payload={"protocol":{"configuration":"512-element, 1.20 m, 2-bit passive RIS candidate; 110 beds/23 AP; 3 channel groups",
  "sampling":"ADAPTIVE_CLOSED_LOOP unchanged","control_interval_s":.05,"seeds":a.seeds,
  "split":"development only; selected case requires independent held-out confirmation"},"summary":summaries,"runs":rows}
 (a.output/"summary.json").write_text(json.dumps(payload,indent=2)+"\n")
 with (a.output/"summary.csv").open("w",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(summaries[0]));w.writeheader();w.writerows(summaries)
if __name__=="__main__":main()
