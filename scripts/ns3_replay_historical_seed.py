#!/usr/bin/env python3
"""Replay the historical 100-bed ns-3 seed under the current helper/binary."""
import json
from pathlib import Path
from wardrl.hospital.ns3_validate import run_channel_plan

out=Path("outputs/final-research/icu-research/ns3-high-load-matched/seed1301-replay")
out.mkdir(parents=True,exist_ok=True)
rows=[]
for mode in ("combined","reflected"):
    result=run_channel_plan("C",1,mode,1,"pi4",1301,8.0,.05,False,
                            Path("runs/ns3/hospital-ns3"))
    result.update(topology="historical-100-bed",mode=mode,channels=1)
    (out/f"{mode}-seed1301.json").write_text(json.dumps(result,indent=2)+"\n")
    rows.append({"mode":mode,"seed":1301,"stations":result["stations"],"aps":result["aps"],
                 "generated":result["generated"],"received":result["received"],"pdr":result["pdr"],
                 "mean_aoi_s":result["mean_aoi_s"],"mac_failed_data_attempts":result["mac_failed_data_attempts"]})
    print(f"{mode}: PDR={100*result['pdr']:.3f}% ({result['received']}/{result['generated']})",flush=True)
(out/"summary.json").write_text(json.dumps({"purpose":"exact-seed replay of historical single-channel 20 Hz 100-bed result", "rows":rows},indent=2)+"\n")
