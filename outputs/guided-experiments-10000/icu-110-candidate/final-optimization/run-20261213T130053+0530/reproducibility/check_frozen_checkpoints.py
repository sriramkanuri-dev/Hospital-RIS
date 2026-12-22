#!/usr/bin/env python3
"""Inference-only compatibility smoke check for immutable 10k checkpoints."""
import hashlib,json
from pathlib import Path
import torch
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.learning import observe
from hospital_ns3.closed_loop import load_checkpoint

P=Path.cwd(); OUT=P/"outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T130053+0530"
CFG=P/"configs/hospital_v2_selected.json"
cfg=HospitalSettings.load(CFG); sim=cfg.simulation(95209); snap=sim.snapshot()
torch.set_num_threads(6); results=[]
for name in ("best.pt","latest.pt"):
    path=P/"outputs/guided-experiments-10000/icu-110-candidate"/name
    before=hashlib.sha256(path.read_bytes()).hexdigest()
    model=load_checkpoint(path)
    obs=observe(sim,snap,getattr(model,"geometry_prior_enabled",False))
    with torch.no_grad(): actions, *_ = model.decision(obs,greedy=True)
    result={"checkpoint":name,"sha256_before":before,"sha256_after":hashlib.sha256(path.read_bytes()).hexdigest(),
            "observation_wards":len(obs),"observed_patients":sum(len(x[1]) for x in obs),
            "output_wards":len(actions),"finite_observations":all(torch.isfinite(x[2]).all().item() and torch.isfinite(x[3]).all().item() for x in obs),
            "actions":[{"ward":int(k),"ris_code":int(v.code),"sampling_scale":float(v.sampling_scale),
                        "association_mode":str(getattr(v,"association_mode",None))} for k,v in sorted(actions.items())]}
    result["passed"]=(result["sha256_before"]==result["sha256_after"] and result["observation_wards"]==11 and
                       result["observed_patients"]==110 and result["output_wards"]==11 and result["finite_observations"])
    results.append(result)
out={"mode":"inference-only; no optimizer, no weight writes","seed":95209,"config":str(CFG),"results":results}
(OUT/"reproducibility/frozen-checkpoint-inference.json").write_text(json.dumps(out,indent=2)+"\n")
print(json.dumps(out,indent=2))
if not all(x["passed"] for x in results): raise SystemExit(1)
