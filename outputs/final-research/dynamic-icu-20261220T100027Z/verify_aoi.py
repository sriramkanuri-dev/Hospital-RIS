from pathlib import Path
import json,csv
OUT=Path(__file__).resolve().parent
rows=[]
for phase in ("before","guard-fixed"):
 for seed in (97301,97302,97303):
  r=json.loads((OUT/f"{phase}-{seed}.json").read_text())
  received={pid:[] for pid in range(101,111)}
  for path in r["packet_event_csv"]:
   with Path(path).open(newline="") as f:
    for e in csv.DictReader(f):
     pid=int(e["patient_id"])
     if pid in received and e["event"]=="received":
      received[pid].append((float(e["server_receive_s"]),float(e["generation_s"])))
  for p in r["per_patient"]:
   pid=p["patient_id"]
   if pid not in received: continue
   latest=1.; peak=0.;at=1.;generation=1.
   for rx,gen in sorted(received[pid]):
    if rx-latest>peak:peak=rx-latest;at=rx;generation=latest
    latest=max(latest,gen)
   stop=1.+r["duration_s"]+.25
   if stop-latest>peak:peak=stop-latest;at=stop;generation=latest
   assert abs(peak-p["peak_aoi_s"])<1e-7,(phase,seed,pid,peak,p["peak_aoi_s"])
   rows.append(dict(phase=phase,seed=seed,patient_id=pid,peak_s=peak,peak_absolute_time_s=at,
                    latest_valid_generation_absolute_s=generation))
with (OUT/"aoi-independent-verification.csv").open("w",newline="") as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
print("All",len(rows),"ICU patient peaks reproduce directly from valid generation and server receive timestamps.")
