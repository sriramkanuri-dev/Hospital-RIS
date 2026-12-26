#!/usr/bin/env python3
"""Summarize completed long-horizon per-seed runs, including interrupted campaigns."""
import argparse,json,math,statistics
from pathlib import Path

def wilson(k,n):
    if not n:return [None,None]
    z=1.959963984540054;p=k/n;den=1+z*z/n
    c=(p+z*z/(2*n))/den;h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return [c-h,c+h]

def main():
    ap=argparse.ArgumentParser();ap.add_argument("directory",type=Path);a=ap.parse_args()
    runs=[json.loads(p.read_text()) for p in sorted(a.directory.glob("*.json")) if p.name!="summary.json"]
    groups={}
    for r in runs:groups.setdefault((r.get("arm","unknown"),r.get("split","unknown")),[]).append(r)
    summaries=[]
    for (arm,split),g in groups.items():
        ik=sum(r["icu"]["delivered"] for r in g);inn=sum(r["icu"]["offered"] for r in g)
        hk=sum(r["hospital"]["delivered"] for r in g);hn=sum(r["hospital"]["offered"] for r in g)
        summaries.append({"arm":arm,"split":split,"n_seeds":len(g),"seeds":[r["seed"] for r in g],
          "duration_s_each":g[0].get("protocol_duration_s"),"icu_delivered":ik,"icu_generated":inn,
          "icu_pdr":ik/max(inn,1),"icu_pdr_wilson95":wilson(ik,inn),"hospital_delivered":hk,
          "hospital_generated":hn,"hospital_pdr":hk/max(hn,1),"hospital_pdr_wilson95":wilson(hk,hn),
          "weighted_aoi_mean_s":statistics.mean(r["hospital_weighted_time_average_aoi_s"] for r in g),
          "icu_mean_aoi_s":statistics.mean(r["icu"]["mean_time_average_aoi_s"] for r in g),
          "worst_patient_mean_aoi_s":statistics.mean(r["hospital"]["worst_patient_mean_aoi_s"] for r in g),
          "maximum_icu_peak_aoi_s":max(r["icu"]["max_instantaneous_peak_aoi_s"] for r in g),
          "deadline_violation_fraction":statistics.mean(r["icu"]["deadline_violation_fraction"] for r in g),
          "mean_handovers":statistics.mean(r["hospital"]["handovers"] for r in g)})
    out={"evidence":"Python event-timing model; Wilson score 95% intervals assume independent Bernoulli packet outcomes",
         "packet_level_rows":runs,"summary":summaries}
    (a.directory/"summary.json").write_text(json.dumps(out,indent=2)+"\n")
    print(json.dumps(summaries,indent=2))
if __name__=="__main__":main()
