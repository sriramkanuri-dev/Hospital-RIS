#!/usr/bin/env python3
"""Reconstruct ICU missing sequence sets and sampled AoI peaks from preserved events."""
import csv, glob, json
from pathlib import Path

PROJECT=Path(__file__).resolve().parents[6]
OLD=PROJECT/"outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T113415+0530"
OUT=Path(__file__).resolve().parents[1]/"patient-diagnostics"
stems=[OLD/"corrections/post-watchdog/mahdrl-seed94901-post-watchdog",
       Path(__file__).resolve().parents[1]/"controller-comparisons/mahdrl-seed95201-dynamic-arp"]
summaries=[]
for stem in stems:
    summary=json.loads(Path(str(stem)+".json").read_text())
    generated={}; received={}; generations={}
    for f in glob.glob(str(stem)+"-packet-events/*.csv"):
        for r in csv.DictReader(open(f,newline="")):
            pid=int(r["patient_id"]); seq=int(r["sequence"])
            if r["event"]=="generated":
                generated.setdefault(pid,set()).add(seq)
                generations[(pid,seq)]=float(r["generation_s"])
            elif r["event"]=="received": received.setdefault(pid,set()).add(seq)
    rows=[]
    for p in summary["per_patient"]:
        if p["ward"]!=11: continue
        pid=p["patient_id"]
        loss=sorted(generated.get(pid,set())-received.get(pid,set()))
        rows.append({**p,"missing_sequences":loss,
                     "missing_sequence_generation_s":[generations[(pid,s)] for s in loss]})
    trace={}
    for line in open(Path(str(stem)+".patients.jsonl")):
        r=json.loads(line)
        if r["ward"]==11: trace.setdefault(r["patient_id"],[]).append(r)
    for r in rows:
        samples=trace.get(r["patient_id"],[])
        peak=max(samples,key=lambda x:x["aoi_s"]) if samples else {}
        r["sampled_peak_aoi_s"]=peak.get("aoi_s")
        r["sampled_peak_time_s"]=peak.get("time_s")
        r["ap_history"]=[{"time_s":x["time_s"],"ap_id":x["ap_id"],"requested_ap_id":x["requested_ap_id"],
                           "confirmed":x["handover_confirmations"],"deassoc":x["deassoc_events"],
                           "arp_drops":x["arp_dropped_total"],"queue_drop":x["queue_dropped_total"],
                           "mac_final_fail":x["mac_final_failed_total"],"sinr_samples":x["sinr_samples_delta"],
                           "aoi_s":x["aoi_s"]} for x in samples]
    diagnostics={"seed":summary["seed"],"controller":"frozen MAHDRL","duration_s":summary["duration_s"],
      "source_result":str(Path(str(stem)+".json").resolve()),
      "scope":"ICU ward 11 only; sequence sets reconstructed by patient ID and sequence from generated/received ns-3 event CSVs",
      "limitation":"Aggregate ARP/MAC/queue counters do not map every missing application sequence to one definitive drop cause; no per-sequence cause is inferred.","patients":rows}
    out=OUT/f"icu-seed{summary['seed']}-packet-loss-diagnostics.json"
    out.write_text(json.dumps(diagnostics,indent=2)+"\n")
    summaries.extend([{"seed":summary["seed"],"patient_id":x["patient_id"],"pdr":x["pdr"],"missing":len(x["missing_sequences"]),
                       "arp_drops":x["arp_dropped"],"queue_drops":x["queue_dropped"],"mac_final_failed":x["mac_final_failed"],
                       "aoi_peak_s":x["peak_aoi_s"],"sampled_peak_time_s":x["sampled_peak_time_s"]} for x in rows])
print(json.dumps(summaries,indent=2))
