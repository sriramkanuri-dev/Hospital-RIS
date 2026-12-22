#!/usr/bin/env python3
"""Compare server packet timestamps from the event model and ns-3 directly."""
import argparse
import csv
import json
import statistics
from dataclasses import replace
from pathlib import Path

import numpy as np

from wardrl.hospital.radio import WardRadio
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import WardAction
from wardrl.hospital.topology import HospitalTopology
from wardrl.hospital.ns3_validate import run_channel_plan


def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=Path,required=True)
    p.add_argument("--seed",type=int,default=2501);p.add_argument("--duration",type=float,default=8.)
    p.add_argument("--sampling-s",type=float,default=.25);p.add_argument("--channels",type=int,default=3)
    p.add_argument("--binary",type=Path,default=Path("runs/ns3/hospital-ns3"));a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    base=HospitalSettings.load("configs/hospital_v2_ris512_candidate.json")
    net=replace(base.network,interval_s=.01,packet_bits=1024,
        sampling_intervals_s=(a.sampling_s,)*3,adaptive_sampling=False,
        adaptive_backpressure=False,event_driven_packets=True,
        association_mode="balanced",priority_change_probability=0.)
    setup=HospitalSettings(base.topology,net,base.radio,base.infrastructure_power)
    topology=HospitalTopology(setup.topology);sim=setup.simulation(seed=a.seed)
    total_steps=round(a.duration/net.interval_s);phases={};group_counts={}
    by_group={g:[] for g in range(a.channels)}
    for ward in topology.wards:
        g=(ward.id-1)%a.channels
        for bed_position,bed in enumerate(ward.beds):by_group[g].append((ward.id,bed_position,bed.id))
    for group,patients in by_group.items():
        n=len(patients)
        for station,(_,_,patient_id) in enumerate(patients):
            phases[patient_id]=.9*a.sampling_s*station/max(1,n)
        group_counts[group]=n
    for patient_id,phase in phases.items():sim.patients[patient_id].next_sample_s=phase
    actions={}
    for ward in topology.wards:
        radio=sim.radios[ward.id];code=radio.coverage_code("reflected",objective="minimax")
        gains=np.abs(radio.communication(code,"reflected"))**2;usage=np.zeros(len(radio.ap_ids));associations={}
        for i,bed in enumerate(ward.beds):
            ap_i=int(np.argmax(gains[i]/(1.+usage)));usage[ap_i]+=1
            associations[bed.id]=radio.ap_ids[ap_i]
        actions[ward.id]=WardAction(code=code,associations=associations,association_mode="balanced")
    py_events=[];snapshot=sim.snapshot()
    for _ in range(total_steps):
        old=sim.time_s;seq={pid:pt.sequence_number for pid,pt in sim.patients.items()}
        snapshot=sim.step(policy="fair",actions=actions)
        for pid,pt in sim.patients.items():
            if pt.sequence_number>seq[pid]:
                py_events.append({"event":"generated","patient_id":pid,"sequence":pt.sequence_number,
                    "generation_s":pt.last_sample_s,"server_receive_s":"","age_s":""})
        for event in sim.events:
            if event["kind"]=="packet" and event["time_s"]>old+1e-9:
                py_events.append({"event":"received" if event["delivered"] else "failed",
                    "patient_id":event["bed"],"sequence":event.get("sequence",""),
                    "generation_s":event["generation_s"],"server_receive_s":event["time_s"],
                    "age_s":event["time_s"]-event["generation_s"] if event["delivered"] else ""})
    py_path=a.output/"python-packet-events.csv"
    with py_path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(py_events[0]));w.writeheader();w.writerows(py_events)
    ns=run_channel_plan("icu-110-bed",a.channels,"reflected",-1,"pi4",a.seed,
        a.duration,a.sampling_s,False,a.binary,setup,objective="minimax",
        packet_event_dir=a.output/"ns3-events",stagger_fraction=.9)
    py_received=[float(r["age_s"]) for r in py_events if r["event"]=="received"]
    ns_received=[];generation_rows=[]
    for path in (a.output/"ns3-events").glob("*.csv"):
        with path.open(newline="") as f:
            for row in csv.DictReader(f):
                if row["event"]=="received":ns_received.append(float(row["age_s"]))
                elif row["event"]=="generated":
                    pid=int(row["patient_id"])
                    generation_rows.append((pid,int(row["sequence"]),float(row["generation_s"])))
    python_generation={(e["patient_id"],e["sequence"]):float(e["generation_s"])
                       for e in py_events if e["event"]=="generated"}
    aligned=[]
    for pid,sequence,ns_time in generation_rows:
        py_time=python_generation.get((pid,sequence+1))
        if py_time is not None:
            aligned.append(abs(ns_time-(py_time+1.)))
    # First Python application generations start at t=0; ns-3 starts at t=1 s.
    # Delivery-delay distributions are invariant to this common startup shift.
    def describe(values):
        return {"n":len(values),"mean_s":statistics.mean(values) if values else None,
          "p50_s":float(np.percentile(values,50)) if values else None,
          "p95_s":float(np.percentile(values,95)) if values else None,
          "p99_s":float(np.percentile(values,99)) if values else None}
    payload={"protocol":{"topology":"110-bed, 512-element 1.2 m RIS, three channel groups",
      "application_payload_bits":1024,"sampling_interval_s":a.sampling_s,
      "duration_s":a.duration,"seed":a.seed,"python_step_s":net.interval_s,
      "traffic_phase":"same 0.9*interval*station/group_count offsets; Python quantized to 10 ms",
      "ris":"one minimax-selected 2-bit shared phase vector per ward; passive coefficient bound unchanged",
      "measurement":"timestamp records; Python effective-goodput model versus ns-3 Wi-Fi MAC; not identical PHY/MAC"},
      "python":{"generated":sum(e["event"]=="generated" for e in py_events),
                 "delivered":snapshot["metrics"]["delivered"],"pdr":snapshot["metrics"]["delivered"]/
                 max(1,sum(e["event"]=="generated" for e in py_events)),"server_age_on_delivery_s":describe(py_received),
                 "events_csv":str(py_path)},
      "ns3":{"generated":ns["generated"],"received":ns["received"],"pdr":ns["pdr"],
             "server_age_on_delivery_s":describe(ns_received),"mean_packet_delay_s":ns["mean_delay_s"],
             "mac_failed_attempts":ns["mac_failed_data_attempts"],"mac_final_failures":ns["mac_final_data_failures"],
             "event_files":sorted(str(p) for p in (a.output/"ns3-events").glob("*.csv"))},
      "generation_timestamp_alignment":{"matched_packets":len(aligned),
        "mean_absolute_error_s":statistics.mean(aligned) if aligned else None,
        "max_absolute_error_s":max(aligned) if aligned else None,
        "interpretation":"Python source generation is 10 ms-grid quantized; ns-3 uses the same 0.9 interval phase spread plus a 1 s startup offset."},
      "notes":["Packet timing is logged from source generation and server receive callbacks.",
        "Python packet events are measured at modeled event completion; they do not emulate 802.11 contention.",
        "PDR difference reflects PHY/MAC abstractions and is not calibrated away."]}
    (a.output/"timestamp-validation.json").write_text(json.dumps(payload,indent=2)+"\n")
    print(json.dumps(payload,indent=2))

if __name__=="__main__":main()
