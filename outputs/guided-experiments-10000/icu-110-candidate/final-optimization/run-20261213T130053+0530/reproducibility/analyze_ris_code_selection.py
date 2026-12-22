#!/usr/bin/env python3
"""Check repeated phase-code choice against the actual geometry codebook."""
import json
from pathlib import Path
from collections import Counter
from wardrl.hospital.settings import HospitalSettings

ROOT=Path.cwd(); RUN=ROOT/"outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T130053+0530"
settings=HospitalSettings.load(ROOT/"configs/hospital_v2_selected.json")
sim=settings.simulation(95210)
rows=[]
for ward in sim.topology.wards:
    radio=sim.radios[ward.id]
    gain=[abs(radio.communication(i,"reflected"))**2 for i in range(len(radio.codebook))]
    per_bed=[g.max(axis=1) for g in gain]
    scores=[]
    for code,g in enumerate(per_bed):
        import numpy as np
        scores.append({"code":code,"mean_log_best_ap":float(np.log(np.maximum(g,1e-30)).mean()),
                       "p10_log_best_ap":float(np.percentile(np.log(np.maximum(g,1e-30)),10)),
                       "mean_best_ap_gain":float(g.mean()),
                       "mean_rectenna_link_gain":float(radio.energy_gain[code].mean())})
    rows.append({"ward":ward.id,"codebook_size":len(radio.codebook),
                 "best_meanlog_code":radio.coverage_code("reflected","meanlog"),
                 "best_minimax_code":radio.coverage_code("reflected","minimax"),
                 "code6":scores[6] if len(scores)>6 else None,
                 "code7":scores[7] if len(scores)>7 else None,
                 "top_meanlog":sorted(scores,key=lambda x:x["mean_log_best_ap"],reverse=True)[:5]})
models=json.loads((RUN/"reproducibility/frozen-checkpoint-inference.json").read_text())
policy_counts={r["checkpoint"]:dict(Counter(a["ris_code"] for a in r["actions"])) for r in models["results"]}
outputs=[]
for n in ("mahdrl-seed95201-dynamic-arp.json","heuristic-seed95201-dynamic-arp.json"):
 d=json.loads((RUN/"controller-comparisons"/n).read_text())
 outputs.append({"file":n,"final_codes":d["final_ris_codes"],"code_counts":dict(Counter(d["final_ris_codes"].values()))})
out={"claim":"Repeated action selection alone does not establish policy collapse.",
     "policy_code_counts":policy_counts,"actual_ns3_final_code_counts":outputs,
     "per_ward_geometry_code_comparison":rows,
     "interpretation":"The two frozen checkpoints select code 6 for every ward on the selected observation; the persistent controller heuristic selects code 7. Compare geometry scores and packet metrics before interpreting repetition. Wards share repeated floorplan geometry, so repeated codes may be rational. This diagnostic does not establish optimality under all traffic/interference states."}
(RUN/"root-cause-analysis/ris-code-selection-diagnostic.json").write_text(json.dumps(out,indent=2)+"\n")
print(json.dumps({"policy":policy_counts,"actual":outputs,"ward1_codes":{"best_meanlog":rows[0]["best_meanlog_code"],"best_minimax":rows[0]["best_minimax_code"],"code6":rows[0]["code6"],"code7":rows[0]["code7"]}},indent=2))
