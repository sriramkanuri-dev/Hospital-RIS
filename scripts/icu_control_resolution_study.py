#!/usr/bin/env python3
"""Test controller time resolution without changing nominal sampling workload."""
import argparse,csv,json,statistics
from dataclasses import replace
from pathlib import Path
from icu_event_driven_study import evaluate
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.presets import ADAPTIVE_CLOSED_LOOP,DEPLOYMENT

def main():
 p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True)
 p.add_argument("--seeds",type=int,nargs="+",default=(1701,1702,1703));p.add_argument("--duration",type=float,default=50.)
 a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True);base=HospitalSettings.load("configs/hospital_v2_candidate.json");rows=[]
 for dt in (.25,.05):
  steps=round(a.duration/dt)
  for assoc in ("sinr","balanced"):
   net=replace(base.network,**{**DEPLOYMENT,**ADAPTIVE_CLOSED_LOOP,"interval_s":dt,
       "packet_bits":1024,"association_mode":assoc,"event_driven_packets":True,
       "priority_change_probability":0.,"initial_battery_j":base.network.battery_capacity_j})
   setup=HospitalSettings(base.topology,net,base.radio,base.infrastructure_power)
   for seed in a.seeds:
    tag=f"dt{dt:g}-{assoc}-seed{seed}";path=a.output/f"{tag}.json"
    row=json.loads(path.read_text()) if path.exists() else evaluate(setup,"fair","event-driven",seed,steps)
    row.update(control_interval_s=dt,association=assoc,seed=seed);path.write_text(json.dumps(row,indent=2)+"\n");rows.append(row)
    print(f"{tag:28s} weighted={row['hospital_weighted_time_average_aoi_s']:.3f}s "
          f"ICU={row['icu']['mean_time_average_aoi_s']:.3f}s tail={row['hospital']['worst_patient_mean_aoi_s']:.3f}s "
          f"PDR={row['hospital']['pdr']*100:.4f}% peak={row['icu']['max_instantaneous_peak_aoi_s']:.3f}s",flush=True)
 sums=[]
 for dt in (.25,.05):
  for assoc in ("sinr","balanced"):
   g=[r for r in rows if r["control_interval_s"]==dt and r["association"]==assoc]
   sums.append({"control_interval_s":dt,"association":assoc,"n":len(g),"seeds":a.seeds,
    "weighted_aoi_mean_s":statistics.mean(r["hospital_weighted_time_average_aoi_s"] for r in g),
    "icu_mean_aoi_s":statistics.mean(r["icu"]["mean_time_average_aoi_s"] for r in g),
    "worst_patient_mean_aoi_s":statistics.mean(r["hospital"]["worst_patient_mean_aoi_s"] for r in g),
    "hospital_pdr":statistics.mean(r["hospital"]["pdr"] for r in g),
    "icu_pdr":statistics.mean(r["icu"]["pdr"] for r in g),
    "max_instantaneous_icu_peak_s":statistics.mean(r["icu"]["max_instantaneous_peak_aoi_s"] for r in g),
    "deadline_violation_rate":statistics.mean(r["hospital"]["deadline_violation_fraction"] for r in g),
    "handovers":statistics.mean(r["hospital"]["handovers"] for r in g),
    "samples_per_patient_interval":statistics.mean(r["hospital"]["mean_samples_per_patient_interval"] for r in g)})
 payload={"protocol":{"nominal_sampling_periods_s":[.5,.35,.2],"workload":"ADAPTIVE_CLOSED_LOOP unchanged",
   "duration_s":a.duration,"seeds":a.seeds,"event_timing":"effective-goodput model only"},"summary":sums,"runs":rows}
 (a.output/"summary.json").write_text(json.dumps(payload,indent=2)+"\n")
 with (a.output/"summary.csv").open("w",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(sums[0]));w.writeheader();w.writerows(sums)
if __name__=="__main__":main()
