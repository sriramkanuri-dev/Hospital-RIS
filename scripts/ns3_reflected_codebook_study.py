#!/usr/bin/env python3
"""Test shared per-ward RIS code objectives for reflected-only ns-3 links."""
import argparse,csv,json
from pathlib import Path
from dataclasses import replace
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import SimulationConfig
from wardrl.hospital.ns3_validate import run_channel_plan
from wardrl.hospital.radio import WardRadio
from wardrl.hospital.topology import HospitalTopology


def main():
 p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True)
 p.add_argument("--seeds",type=int,nargs="+",default=(1601,1602,1603))
 p.add_argument("--duration",type=float,default=8.);p.add_argument("--interval",type=float,default=.05)
 p.add_argument("--elements",type=int,default=64);p.add_argument("--aperture-m",type=float,default=.45)
 p.add_argument("--objectives",nargs="+",choices=("meanlog","minimax","sum","success"),default=("meanlog","minimax","sum","success"))
 p.add_argument("--legacy-code1",action="store_true")
 p.add_argument("--channels",type=int,default=3);p.add_argument("--binary",type=Path,default=Path("runs/ns3/hospital-ns3"));a=p.parse_args()
 a.output.mkdir(parents=True,exist_ok=True);base=HospitalSettings.load("configs/hospital_v2.json")
 net=SimulationConfig(interval_s=a.interval,packet_bits=1024,sampling_intervals_s=(a.interval,)*3,
   adaptive_sampling=False,reuse_channels=a.channels)
 radio=replace(base.radio,elements=a.elements,aperture_m=a.aperture_m)
 setup=HospitalSettings(base.topology,net,radio,base.infrastructure_power)
 selections=([("legacy-code-1",1,None)] if a.legacy_code1 else [])+[(name,-1,name) for name in a.objectives]
 rows=[]
 for name,code,obj in selections:
  for seed in a.seeds:
   r=run_channel_plan("icu-110-bed",a.channels,"reflected",code,"pi4",seed,a.duration,
       a.interval,False,a.binary,setup,objective=obj)
   topology=HospitalTopology(setup.topology);capture=[];communication_capture=[]
   for ward in topology.wards:
    radio_model=WardRadio(ward,setup.radio);selected=r["selected_codes"][ward.id]
    capture.append(float(radio_model.energy_gain[selected].sum()))
    communication_capture.append(float((abs(radio_model.reflected[selected])**2).sum(axis=1).max()))
   r["mean_ward_rectenna_capture_fraction"]=sum(capture)/len(capture)
   r["max_ward_rectenna_capture_fraction"]=max(capture)
   r["max_ward_comm_reflection_fraction"]=max(communication_capture)
   r["passive_power_check"]=bool(max(capture)<=1+1e-12 and max(communication_capture)<=1+1e-12)
   if not r["passive_power_check"]:raise RuntimeError("RIS power conservation bound violated")
   r.update(candidate=name,channels=a.channels,topology="icu-110-bed",evidence="ns-3 packet-level")
   rows.append(r);print(f"{name:14s} seed={seed} PDR={100*r['pdr']:.4f}% AoI={r['mean_aoi_s']:.3f}s",flush=True)
 with (a.output/"codebook-study.json").open("w") as f:json.dump({"protocol":{
   "configuration":"110 beds, 23 AP, 20 Hz, 1024-bit packets, shared single RIS phase per ward",
   "channel_groups":a.channels,"duration_s":a.duration,"seeds":a.seeds,
   "ris_elements":a.elements,"ris_aperture_m":a.aperture_m,"passive_power_constraint":"unchanged",
   "objectives":[x[0] for x in selections],"hardware":"not measured"},"runs":rows},f,indent=2)
 with (a.output/"codebook-study.csv").open("w",newline="") as f:
  fields=["candidate","ris_objective","seed","stations","aps","generated","received","pdr","mean_aoi_s","goodput_bps","mac_failed_data_attempts","mac_final_data_failures","mean_ward_rectenna_capture_fraction","max_ward_rectenna_capture_fraction","max_ward_comm_reflection_fraction","passive_power_check"]
  w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows({k:r.get(k) for k in fields} for r in rows)

if __name__=="__main__":main()
