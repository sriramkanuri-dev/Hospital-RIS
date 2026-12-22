from pathlib import Path
import json, csv, sys
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT/'NS-3 Simulation/src'))
from hospital_ns3.closed_loop import load_checkpoint
from wardrl.hospital.learning import observe
from wardrl.hospital.settings import HospitalSettings
OUT=Path(__file__).resolve().parent
base=ROOT/'outputs/guided-experiments-10000/icu-110-candidate'
model=load_checkpoint(base/'best.pt')
raw=json.loads((base/'final-optimization/candidates/config/hospital_v2_candidate_50j_rxfloor.json').read_text())
rows=[]
for angle in (-30.,0.,30.):
    config=json.loads(json.dumps(raw))
    for ward in config['wards']:
        ward['ris_yaw_deg']=float(ward.get('ris_yaw_deg',0.))+angle
        if angle:
            ward['ris_position']=[2.,ward['size'][1]/2,ward['size'][2]-.7]
    path=OUT/f'dev-geometry-inset2-yaw-{angle}.json'
    path.write_text(json.dumps(config,indent=2))
    sim=HospitalSettings.load(path).simulation(71001)
    for _ in range(40): sim.step('fair')
    with torch.inference_mode():
        actions=model.decision(observe(sim,sim.snapshot(),getattr(model,'geometry_prior_enabled',False)),greedy=True)[0]
    for ward in sim.topology.wards:
        radio=sim.radios[ward.id]
        code=int(actions[ward.id].code)
        gains=np.stack([np.abs(radio.communication(k))**2 for k in range(len(radio.codebook))])
        score=np.percentile(np.log(np.maximum(gains.max(axis=2),1e-30)),10,axis=1)
        best=int(np.argmax(score))
        for k,s in enumerate(score):
            rows.append(dict(yaw_delta_deg=angle,ward=ward.id,code=k,
                predicted_weak_decile_log_gain=float(s),learned_code=code,geometry_code=best,
                learned_gap_db=float((score[best]-score[code])*10/np.log(10)),
                learned_selected=(k==code)))
with (OUT/'ris-geometry-scores.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
summary={'evidence':'modeled channel gain, not packet or hardware performance',
         'geometry_prior_enabled':model.geometry_prior_enabled,
         'wards_tested':33,'learned_codes':sorted(set(r['learned_code'] for r in rows)),
         'geometry_codes':sorted(set(r['geometry_code'] for r in rows)),
         'mean_learned_gap_db':float(np.mean([r['learned_gap_db'] for r in rows if r['code']==0]))}
(OUT/'ris-geometry-summary.json').write_text(json.dumps(summary,indent=2))
print(summary)
