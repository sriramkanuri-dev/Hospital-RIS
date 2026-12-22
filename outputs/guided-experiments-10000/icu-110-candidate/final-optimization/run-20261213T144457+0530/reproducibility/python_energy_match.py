#!/usr/bin/env python3
"""Short Python reference run using the selected config and inference only."""
import argparse, json
from dataclasses import replace
from pathlib import Path
import numpy as np
import torch
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.api import load_policy_checkpoint
from wardrl.hospital.learning import observe

ap=argparse.ArgumentParser()
ap.add_argument("--seed",type=int,default=95602)
ap.add_argument("--duration",type=float,default=30.)
ap.add_argument("--checkpoint",type=Path,default=Path("outputs/guided-experiments-10000/icu-110-candidate/best.pt"))
ap.add_argument("--output",type=Path,required=True)
a=ap.parse_args(); torch.set_num_threads(4); settings=HospitalSettings.load("configs/hospital_v2_selected.json")
sim=settings.simulation(a.seed); model=load_policy_checkpoint(a.checkpoint); steps=round(a.duration/settings.network.interval_s)
max_age=0.; weighted=[]; spent=stored=0.; scale_sums={w.id:[] for w in sim.topology.wards}
for _ in range(steps):
    snap=sim.snapshot()
    with torch.no_grad(): actions=model.decision(observe(sim,snap,getattr(model,"geometry_prior_enabled",False)),greedy=True)[0]
    for wid,action in list(actions.items()):
        actions[wid]=replace(action,charging_fraction=0.)
        scale_sums[wid].append(float(action.sampling_scale))
    snap=sim.step(policy="aoi",actions=actions)
    rows=snap["patients"]
    max_age=max(max_age,max(float(x.get("peak_aoi_s",x["aoi_s"])) for x in rows))
    weighted.append(float(snap["metrics"]["weighted_aoi_s"]))
    spent+=sum(float(x.get("consumed_j",0.)) for x in rows)
    stored+=sum(float(x.get("stored_j",0.)) for x in rows)
final=sim.snapshot()["patients"]
generated=sum(int(x["offered"]) for x in final); received=sum(int(x["received"]) for x in final)
result={"evidence":"Python mathematical simulation; inference only; no weight changes",
 "seed":a.seed,"duration_s":a.duration,"steps":steps,"topology":sim.topology.export()["counts"],
 "checkpoint":str(a.checkpoint.resolve()),"generated":generated,"received":received,
 "pdr":received/max(1,generated),"weighted_aoi_s_mean":float(np.mean(weighted)),
 "maximum_instantaneous_aoi_s":max_age,"energy_spent_j":spent,"energy_stored_j":stored,
 "net_energy_j":stored-spent,"end_battery_min_j":min(float(x["battery_j"]) for x in final),
 "sampling_intervals_s":list(settings.network.sampling_intervals_s),
 "mean_policy_sampling_scale_by_ward":{str(k):float(np.mean(v)) for k,v in scale_sums.items()},
 "sampling_counter_note":"offered and received are cumulative counters from the final snapshot; energy fields are per-step increments and are summed"}
a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result,indent=2))
