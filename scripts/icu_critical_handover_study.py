#!/usr/bin/env python3
"""Development-only test of ICU-specific AP handover overrides."""
import argparse,csv,json,statistics
from dataclasses import replace
from pathlib import Path
from wardrl.hospital.presets import ADAPTIVE_CLOSED_LOOP,DEPLOYMENT
from wardrl.hospital.settings import HospitalSettings
from icu_event_driven_study import evaluate

ARMS={
 "selected-global":{},
 "sinr-reference":{"association_mode":"sinr"},
 "icu-fast-association":{"icu_handover_hysteresis_db":0.,"icu_min_residence_s":0.,"icu_handover_penalty":0.},
 "icu-mild-residence":{"icu_handover_hysteresis_db":0.,"icu_min_residence_s":.25,"icu_handover_penalty":0.},
 "icu-hys05-res025":{"icu_handover_hysteresis_db":.5,"icu_min_residence_s":.25,"icu_handover_penalty":0.},
 "icu-hys1-res025":{"icu_handover_hysteresis_db":1.,"icu_min_residence_s":.25,"icu_handover_penalty":0.},
}

def main():
 ap=argparse.ArgumentParser();ap.add_argument("--config",type=Path,default=Path("configs/hospital_v2_selected.json"));ap.add_argument("--output",type=Path,required=True);ap.add_argument("--seeds",type=int,nargs="+",default=(2311,2312));ap.add_argument("--duration-s",type=float,default=120.)
 a=ap.parse_args();a.output.mkdir(parents=True,exist_ok=True);base=HospitalSettings.load(a.config)
 common={**DEPLOYMENT,**ADAPTIVE_CLOSED_LOOP,"interval_s":.05,"event_driven_packets":True,"association_mode":"balanced","initial_battery_j":base.network.battery_capacity_j}
 steps=round(a.duration_s/.05);allrows=[]
 for arm,extra in ARMS.items():
  # Merge first so arm-specific overrides (for example the SINR reference) can
  # replace common defaults without a duplicate-keyword TypeError.
  n=replace(base.network,**(common | extra));settings=HospitalSettings(base.topology,n,base.radio,base.infrastructure_power)
  for seed in a.seeds:
   row=evaluate(settings,"fair","event-driven",seed,steps)
   row.update(arm=arm,seed=seed,duration_s=a.duration_s,overrides=extra)
   (a.output/f"{arm}-seed{seed}.json").write_text(json.dumps(row,indent=2)+"\n");allrows.append(row)
   print(f"{arm} seed={seed} ICU peak={row['icu']['max_instantaneous_peak_aoi_s']:.3f}s "
         f"mean={row['icu']['mean_time_average_aoi_s']:.3f}s ICU PDR={row['icu']['pdr']*100:.5f}% "
         f"handovers hospital/ICU={row['hospital']['handovers']}/{row['icu']['handovers']}",flush=True)
 summary=[]
 for arm in ARMS:
  g=[r for r in allrows if r["arm"]==arm]
  summary.append({"arm":arm,"seeds":list(a.seeds),"n":len(g),"duration_s":a.duration_s,
   "hospital_weighted_aoi_mean_s":statistics.mean(r["hospital_weighted_time_average_aoi_s"] for r in g),
   "icu_mean_aoi_s":statistics.mean(r["icu"]["mean_time_average_aoi_s"] for r in g),
   "worst_patient_mean_aoi_s":statistics.mean(r["hospital"]["worst_patient_mean_aoi_s"] for r in g),
   "max_icu_peak_s":max(r["icu"]["max_instantaneous_peak_aoi_s"] for r in g),
   "icu_pdr":sum(r["icu"]["delivered"] for r in g)/sum(r["icu"]["offered"] for r in g),
   "hospital_pdr":sum(r["hospital"]["delivered"] for r in g)/sum(r["hospital"]["offered"] for r in g),
   "mean_total_handovers":statistics.mean(r["hospital"]["handovers"] for r in g),
   "mean_icu_handovers":statistics.mean(r["icu"]["handovers"] for r in g),
   "deadline_violation_mean":statistics.mean(r["icu"]["deadline_violation_fraction"] for r in g)})
 (a.output/"summary.json").write_text(json.dumps({"protocol":{"heldout":False,"topology":"110 beds, shared RIS per ward, 3 channels","base_config":str(a.config),"duration_s":a.duration_s},"summary":summary},indent=2)+"\n")
 with (a.output/"summary.csv").open("w",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)
if __name__=="__main__":main()
