#!/usr/bin/env python3
"""Matched 110-bed fixed-cadence Python event model and ns-3 packet study."""
import argparse
import csv
import json
import statistics
from dataclasses import replace
from pathlib import Path

from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.ns3_validate import run_channel_plan


def python_run(base, seed, duration_s, interval_s, propagation):
    net = replace(base.network, interval_s=interval_s, packet_bits=1024,
        sampling_intervals_s=(interval_s,)*3, adaptive_sampling=False,
        adaptive_backpressure=False, adaptive_stale_replacement=False,
        priority_change_probability=0., event_driven_packets=True,
        reuse_channels=3, initial_battery_j=base.network.battery_capacity_j)
    radio=replace(base.radio,direct=(propagation=="combined"))
    sim = HospitalSettings(base.topology, net, radio, base.infrastructure_power).simulation(seed)
    steps = round(duration_s / interval_s)
    weighted = []
    for _ in range(steps):
        state = sim.step(policy="fair")
        weighted.append(state["metrics"]["weighted_aoi_s"])
    rows = state["patients"]
    offered, received = sum(p["offered"] for p in rows), sum(p["received"] for p in rows)
    return {"evidence": "Python event-timing model", "propagation":propagation,"seed": seed, "steps": steps,
        "duration_s": duration_s, "interval_s": interval_s, "packet_bits": 1024,
        "stations": len(rows), "generated": offered, "received": received,
        "pdr": received/max(1,offered), "weighted_aoi_s": statistics.mean(weighted),
        "worst_patient_mean_aoi_s": max(p["mean_aoi_s"] for p in rows)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--config",type=Path,default=Path("configs/hospital_v2.json"))
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--seeds",type=int,nargs="+",default=(1501,1502,1503))
    parser.add_argument("--duration",type=float,default=8.)
    parser.add_argument("--interval",type=float,default=.25)
    parser.add_argument("--binary",type=Path,default=Path("runs/ns3/hospital-ns3"))
    args=parser.parse_args(); args.output.mkdir(parents=True,exist_ok=True)
    base=HospitalSettings.load(args.config)
    rows=[]
    for seed in args.seeds:
      for py_mode in ("reflected","combined"):
        result=python_run(base,seed,args.duration,args.interval,py_mode)
        result.update(topology="icu-110-bed",channels=3)
        rows.append(result)
        print(f"python {py_mode:9s} seed={seed} PDR={result['pdr']*100:.4f}% AoI={result['weighted_aoi_s']:.4f}s",flush=True)
      for mode in ("direct","reflected","combined"):
        packet=run_channel_plan("icu-110-bed",3,mode,-1,"pi4",seed,
            args.duration,args.interval,False,args.binary,base,objective="meanlog")
        packet.update(evidence="ns-3 packet-level",topology="icu-110-bed",channels=3,
                      weighted_aoi_s=None,worst_patient_mean_aoi_s=None)
        rows.append(packet)
        print(f"ns-3 {mode:9s} seed={seed} PDR={packet['pdr']*100:.4f}% "
              f"goodput={packet.get('goodput_bps',0):.1f}bps",flush=True)
    (args.output/"matched-summary.json").write_text(json.dumps({"protocol":{
        "beds":110,"wards":11,"access_points":23,"ris_per_ward":1,
        "charging_antennas_per_ward":1,"rectenna_sensor_battery_per_bed":1,
        "duration_s":args.duration,"sampling_interval_s":args.interval,
        "packet_bits":1024,"channel_groups":3,"seeds":args.seeds,
        "RIS code":"shared per ward; meanlog coverage code",
        "matching":"same bed/AP topology, packet payload, generation cadence, duration, seeds and three-channel allocation; ns-3 adds MAC contention/retries",
        "scope":"model comparison, not hardware validation"},"runs":rows},indent=2)+"\n")
    fields=sorted(set().union(*(r.keys() for r in rows)))
    with (args.output/"matched-summary.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)


if __name__=="__main__":main()
