from pathlib import Path
import csv,json
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
OUT=Path(__file__).resolve().parent
rows=[]
for phase in ("before","guard-fixed"):
    for seed in (97301,97302,97303):
        r=json.loads((OUT/f"{phase}-{seed}.json").read_text())
        icu=[p for p in r["per_patient"] if p["ward"]==11]
        deadlines=r["deadline_validation"]
        critical={key:sum(deadlines["by_patient"][str(p["patient_id"])][key] for p in icu) for key in ("matured","violations")}
        rows.append(dict(phase=phase,seed=seed,icu_peak_s=max(p["peak_aoi_s"] for p in icu),
            icu_mean_s=float(np.mean([p["mean_aoi_s"] for p in icu])),
            icu_generated=sum(p["generated"] for p in icu),icu_received=sum(p["received"] for p in icu),
            hospital_generated=r["generated"],hospital_received=r["received"],
            icu_deadline_matured=critical["matured"],icu_deadline_violations=critical["violations"],
            all_deadline_matured=deadlines["counts"]["matured_packets"],
            all_deadline_violations=deadlines["counts"]["deadline_violations"],
            discretionary_handovers=r["ap_changes"]["discretionary"],forced_handovers=r["ap_changes"]["forced"],
            startup_changes=r["ap_changes"]["startup"],
            icu_confirmed_handovers=sum(p["handover_confirmations"] for p in icu),
            icu_mac_retries=sum(p["retries"] for p in icu),
            icu_mac_final_failures=sum(p["mac_final_failed"] for p in icu)))
with (OUT/"per-seed-results.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
(OUT/"per-seed-results.json").write_text(json.dumps(rows,indent=2))
fields=["application_pending_packets","disassociation_frames_acked","old_ap_association_releases","time_s","patient_id","aoi_s","latest_generation_s","generated_total","received_total",
 "generated_delta","received_delta","queue_packets","ap_id","ap_has_station","requested_ap_id",
 "handover_requests","handover_confirmations","forced_reassociations","mac_retries_total","mac_final_failed_total",
 "sinr_samples_delta","tx_power_dbm","ris_code","packet_cap_drops_total"]
fig,axes=plt.subplots(3,1,figsize=(10,8),sharex=True,layout="constrained")
for phase in ("before","guard-fixed"):
    trace=[json.loads(line) for line in (OUT/f"{phase}-97301.patients.jsonl").read_text().splitlines()]
    selected=[r for r in trace if r["patient_id"] in (104,107,109)]
    rawdir = "full-regression-before" if phase == "before" else "guard-regression-fixed"
    raw = [json.loads(line) for line in (OUT/rawdir/"raw-icu-ticks.jsonl").read_text().splitlines()]
    lookup = {(round(r["time_s"]-1.,6), r["patient_id"]):r for r in raw}
    for row in selected:
        extra=lookup.get((round(row["time_s"],6), row["patient_id"]),{})
        for key in ("application_pending_packets","disassociation_frames_acked","old_ap_association_releases"):
            row[key]=extra.get(key)
    with (OUT/f"{phase}-patient-timeline.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction="ignore");w.writeheader();w.writerows(selected)
    for ax,pid in zip(axes,(104,107,109)):
        rr=[r for r in selected if r["patient_id"]==pid]
        ax.plot([r["time_s"] for r in rr],[r["aoi_s"] for r in rr],label=phase)
        ax.set_ylabel(f"Patient {pid}\nAoI (s)");ax.axhline(.5,color="black",ls="--",lw=.7)
        ax.legend(frameon=False)
    r=json.loads((OUT/f"{phase}-97301.json").read_text()); events=[]
    for path in r["packet_event_csv"]:
        with Path(path).open(newline="") as f:
            events.extend(row for row in csv.DictReader(f) if int(row["patient_id"]) in (104,107,109))
    with (OUT/f"{phase}-patient-packet-events.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=events[0]);w.writeheader();w.writerows(events)
axes[-1].set_xlabel("Time since workload start (s)")
fig.suptitle("Matched dynamic seed 97301; unchanged traffic, topology and thresholds")
fig.savefig(OUT/"icu-patient-aoi-timelines.png",dpi=300)
print(json.dumps(rows,indent=2))
