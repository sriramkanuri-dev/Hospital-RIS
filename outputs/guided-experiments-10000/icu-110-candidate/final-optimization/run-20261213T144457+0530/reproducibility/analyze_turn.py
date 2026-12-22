#!/usr/bin/env python3
"""Summarize immutable matched diagnostics for the 2026-12-13 correction run."""
from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[6]
RUN = Path(__file__).resolve().parents[1]
CORR = RUN / "corrections"
OUT = RUN / "statistics"
GRAPHS = RUN / "graphs"
DIAG = RUN / "patient-diagnostics"
OUT.mkdir(exist_ok=True); GRAPHS.mkdir(exist_ok=True); DIAG.mkdir(exist_ok=True)

arms = {"MAHDRL frozen best.pt": [], "MAHDRL frozen latest.pt": [], "Matched heuristic": []}
patient_rows = []
lost_rows = []
trace_paths = {}
for seed in (95602, 95603, 95604):
    inputs = [(f"mahdrl-priority-adaptive-events-seed{seed}.json", "MAHDRL frozen best.pt"),
              (f"heuristic-priority-adaptive-events-seed{seed}.json", "Matched heuristic")]
    if seed == 95602:
        inputs.append(("mahdrl-latest-priority-adaptive-seed95602.json", "MAHDRL frozen latest.pt"))
    for name, arm in inputs:
        path = CORR / name
        if not path.exists():
            continue
        data = json.loads(path.read_text())
        trace_paths[(arm, seed)] = data.get("patient_trace")
        arms[arm].append({"seed": seed, "generated": data["generated"], "received": data["received"],
                          "pdr": data["pdr"], "weighted_aoi_s": data["priority_weighted_aoi_s"],
                          "max_peak_aoi_s": data["maximum_peak_aoi_s"],
                          "energy_spent_j": data["energy"]["spent_j"],
                          "energy_stored_j": data["energy"]["stored_j"],
                          "energy_residual_j": data["energy"]["residual_j"],
                          "mac_final_failures": data["mac_final_failures"],
                          "handover_confirmations": sum(p["handover_confirmations"] for p in data["per_patient"]),
                          "worst_patient_pdr": data["worst_patient_pdr"],
                          "simulated_s_per_wall_s": data["simulated_s_per_wall_s"]})
        for patient in data["per_patient"]:
            patient_rows.append({"arm": arm, "seed": seed, **{k: patient.get(k) for k in (
                "patient_id", "ward", "priority", "generated", "received", "pdr", "mean_aoi_s",
                "peak_aoi_s", "ap_index", "handover_confirmations", "retries", "mac_final_failed",
                "queue_expired", "queue_dropped", "arp_dropped", "ip_dropped", "mean_sinr_linear",
                "final_tx_power_dbm", "battery_final_j")}})
        generated_events = {}
        received_events = {}
        for event_path in data.get("packet_event_csv", []):
            with open(event_path, newline="") as f:
                for e in csv.DictReader(f):
                    if not e.get("patient_id") or not e.get("sequence"):
                        continue
                    key = (int(e["patient_id"]), int(e["sequence"]))
                    if e["event"] == "generated":
                        generated_events[key] = float(e["generation_s"])
                    elif e["event"] == "received":
                        received_events[key] = float(e["server_receive_s"])
        # Write each ICU packet sequence absent at the central server. This is
        # packet-level evidence, not an inferred loss cause.
        for (pid, seq), gen in generated_events.items():
            if 101 <= pid <= 110 and (pid, seq) not in received_events:
                lost_rows.append({"arm": arm, "seed": seed, "patient_id": pid, "sequence": seq,
                                  "generation_s": gen, "next_received_s": min(
                                      (t for (rp, _), t in received_events.items() if rp == pid and t >= gen),
                                      default=""), "loss_cause": "not directly attributable by current trace"})

with (OUT / "matched-adaptive-events-runs.csv").open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(next(iter(arms.values()))[0].keys()) | {"controller": ""} if False else
                            ["controller", "seed", "generated", "received", "pdr", "weighted_aoi_s",
                             "max_peak_aoi_s", "energy_spent_j", "energy_stored_j", "energy_residual_j",
                             "mac_final_failures", "handover_confirmations", "worst_patient_pdr",
                             "simulated_s_per_wall_s"])
    writer.writeheader()
    for arm, records in arms.items():
        for row in records: writer.writerow({"controller": arm, **row})
with (DIAG / "patient-level-results.csv").open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(patient_rows[0])); writer.writeheader(); writer.writerows(patient_rows)
with (DIAG / "icu-missing-packet-sequences.csv").open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=list(lost_rows[0]) if lost_rows else
                            ["arm", "seed", "patient_id", "sequence", "generation_s", "next_received_s", "loss_cause"])
    writer.writeheader(); writer.writerows(lost_rows)

def mean_sd(values):
    return {"mean": float(np.mean(values)), "sample_sd": float(np.std(values, ddof=1)) if len(values)>1 else None,
            "n_seeds": len(values)}

summary = {"classification": "short development diagnostics; not held-out acceptance evidence",
           "configuration": "110-bed selected configuration; 3 channels; reflected-only; TPC on; charger off; 30 s; seeds 95602-95604",
           "controllers": {}, "paired_differences_mahdrl_minus_heuristic": {},
           "packet_loss_counted": "generated minus received at server; no lost packets excluded",
           "icu_patient_ids": list(range(101, 111)), "icu_unreceived_packet_sequences": len(lost_rows)}

# Compare executed actions from the synchronized patient traces. The AP field
# is actual associated AP telemetry; RIS code is the ward-shared applied code.
actions = {}
handover_events = []
for (arm, seed), trace_path in trace_paths.items():
    if not trace_path or not Path(trace_path).exists(): continue
    last_handover = {}
    for line in Path(trace_path).read_text().splitlines():
        x=json.loads(line); pid=int(x["patient_id"]); ward=int(x["ward"])
        key=(x.get("time_s"),ward)
        actions.setdefault((arm,seed),{}).setdefault(key,{
            "ris_code":x.get("ris_code"),"sampling_interval_s_by_patient":{},
            "associated_ap_by_patient":{}})
        actions[(arm,seed)][key]["sampling_interval_s_by_patient"][str(pid)]=x.get("sampling_interval_s")
        actions[(arm,seed)][key]["associated_ap_by_patient"][str(pid)]=x.get("ap_id")
        count=int(x.get("handover_confirmations",0) or 0)
        old=last_handover.get(pid,0)
        if count>old:
            handover_events.append({"arm":arm,"seed":seed,"patient_id":pid,"ward":ward,
                                    "time_s":x.get("time_s"),"actual_ap_id":x.get("ap_id"),
                                    "handover_counter":count,"assoc_events":x.get("assoc_events"),
                                    "deassoc_events":x.get("deassoc_events"),
                                    "classification":"confirmed startup policy-directed AP reassociation in static non-mobile scenario"})
        last_handover[pid]=count
action_summaries={}
for key, ticks in actions.items():
    codes={str(w):{} for w in range(1,12)}
    for (_,ward), row in ticks.items():
        code=str(row["ris_code"])
        codes.setdefault(str(ward),{})[code]=codes.setdefault(str(ward),{}).get(code,0)+1
    action_summaries[f"{key[0]} seed {key[1]}"]={"ticks":len(ticks),"ward_ris_code_counts":codes}
summary["executed_action_analysis"]={"ris_code_counts_by_ward_and_tick":action_summaries,
                                    "best_latest_shared_tick_action_differences":None,
                                    "confirmed_ap_transition_events":handover_events}
best=actions.get(("MAHDRL frozen best.pt",95602),{})
latest=actions.get(("MAHDRL frozen latest.pt",95602),{})
common=best.keys() & latest.keys()
different=[k for k in sorted(common) if best[k]!=latest[k]]
summary["executed_action_analysis"]["best_latest_shared_tick_action_differences"]={
    "common_ward_ticks":len(common),"different_ward_ticks":len(different),
    "first_differences":[{"time_s":k[0],"ward":k[1]} for k in different[:20]]}
with (DIAG / "confirmed-ap-transition-events.csv").open("w", newline="") as f:
    fields=["arm","seed","patient_id","ward","time_s","actual_ap_id","handover_counter",
            "assoc_events","deassoc_events","classification"]
    writer=csv.DictWriter(f,fieldnames=fields); writer.writeheader(); writer.writerows(handover_events)
for arm, records in arms.items():
    summary["controllers"][arm] = {metric: mean_sd([r[metric] for r in records]) for metric in
                                    ("pdr", "weighted_aoi_s", "max_peak_aoi_s", "energy_spent_j",
                                     "energy_stored_j", "handover_confirmations", "worst_patient_pdr")
                                    if records and metric in records[0]}
for metric in ("pdr", "weighted_aoi_s", "max_peak_aoi_s", "energy_spent_j", "handover_confirmations"):
    a = {r["seed"]: r[metric] for r in arms["MAHDRL frozen best.pt"]}
    b = {r["seed"]: r[metric] for r in arms["Matched heuristic"]}
    keys=sorted(a.keys() & b.keys()); diffs=np.array([a[k]-b[k] for k in keys],dtype=float)
    sd=float(np.std(diffs,ddof=1)) if len(diffs)>1 else float("nan")
    half=float(stats.t.ppf(.975,len(diffs)-1)*sd/math.sqrt(len(diffs))) if len(diffs)>1 else float("nan")
    test=stats.ttest_rel([a[k] for k in keys],[b[k] for k in keys]) if len(keys)>1 else None
    summary["paired_differences_mahdrl_minus_heuristic"][metric] = {
        "seed_differences": {str(k): float(a[k]-b[k]) for k in keys},
        "mean_difference": float(np.mean(diffs)),"sample_sd":sd,
        "paired_t_95pct_ci":[float(np.mean(diffs)-half),float(np.mean(diffs)+half)],
        "paired_t_p_two_sided":float(test.pvalue) if test is not None else None,
        "cohen_dz":float(np.mean(diffs)/sd) if math.isfinite(sd) and sd>0 else None,
        "independent_seed_clusters":len(keys)}
(OUT / "matched-adaptive-events-statistics.json").write_text(json.dumps(summary, indent=2) + "\n")

# Plot measured patient-level PDR and the observed run-wise AoI peaks.
fig, ax = plt.subplots(1, 2, figsize=(12, 5), constrained_layout=True)
colors = {"MAHDRL frozen best.pt": "#ad343e", "MAHDRL frozen latest.pt": "#e09f3e",
          "Matched heuristic": "#246a73"}
for arm in arms:
    vals = [r for r in patient_rows if r["arm"] == arm and r["ward"] == 11]
    by_id = {pid: [r for r in vals if r["patient_id"] == pid] for pid in range(101, 111)}
    offsets = {"MAHDRL frozen best.pt": -0.12, "MAHDRL frozen latest.pt": 0., "Matched heuristic": 0.12}
    x = np.arange(10) + offsets[arm]
    pdr = [np.mean([r["pdr"] for r in by_id[p]]) * 100 for p in range(101,111)]
    peak = [np.max([r["peak_aoi_s"] for r in by_id[p]]) * 1000 for p in range(101,111)]
    ax[0].scatter(x, pdr, label=arm, color=colors[arm], s=28)
    ax[1].scatter(x, peak, label=arm, color=colors[arm], s=28)
ax[0].axhline(99.99, color="black", linestyle="--", linewidth=1, label="ICU PDR target")
ax[0].set(title="ICU patient packet delivery", xlabel="ICU patient (IDs 101–110)", ylabel="Received / generated (%)")
ax[0].set_xticks(np.arange(10), [str(i) for i in range(101,111)], rotation=45)
ax[0].set_ylim(95,100.1); ax[0].grid(alpha=.25)
ax[1].axhline(500, color="black", linestyle="--", linewidth=1, label="500 ms target")
ax[1].set(title="Observed maximum instantaneous AoI by ICU patient", xlabel="ICU patient ID", ylabel="Maximum AoI (ms)")
ax[1].set_xticks(np.arange(10), [str(i) for i in range(101,111)], rotation=45)
ax[1].grid(alpha=.25)
for a in ax: a.legend(fontsize=8)
fig.suptitle("30 s development diagnostics, matched seeds 95602–95604")
fig.savefig(GRAPHS / "icu-pdr-and-instantaneous-aoi-development.png", dpi=300)
plt.close(fig)

# Controller-level and energy accounting comparisons use actual saved runs.
fig, ax=plt.subplots(1,2,figsize=(10,4.5),constrained_layout=True)
plot_arms=["MAHDRL frozen best.pt","Matched heuristic"]
x=np.arange(2)
pdr=[np.mean([r["pdr"] for r in arms[a]])*100 for a in plot_arms]
pdr_sd=[np.std([r["pdr"] for r in arms[a]],ddof=1)*100 for a in plot_arms]
aoi=[np.mean([r["weighted_aoi_s"] for r in arms[a]])*1000 for a in plot_arms]
aoi_sd=[np.std([r["weighted_aoi_s"] for r in arms[a]],ddof=1)*1000 for a in plot_arms]
ax[0].bar(x,pdr,yerr=pdr_sd,capsize=4,color=[colors[a] for a in plot_arms])
ax[0].axhline(99,color="black",linestyle="--",linewidth=1)
ax[0].set(xticks=x,xticklabels=["Frozen MAHDRL","Heuristic"],ylabel="Hospital PDR (%)",title="30 s matched development runs")
ax[0].grid(axis="y",alpha=.25)
ax[1].bar(x,aoi,yerr=aoi_sd,capsize=4,color=[colors[a] for a in plot_arms])
ax[1].set(xticks=x,xticklabels=["Frozen MAHDRL","Heuristic"],ylabel="Priority-weighted AoI (ms)",title="Mean across paired seeds")
ax[1].grid(axis="y",alpha=.25)
fig.savefig(GRAPHS / "matched-controller-comparison-development.png",dpi=300); plt.close(fig)

energy_rows=[]
for file,label in (("diagnostic-mahdrl-fixed.json","ns-3 MAHDRL fixed 50 ms"),
                   ("diagnostic-mahdrl-priority-config.json","ns-3 MAHDRL priority periodic"),
                   ("mahdrl-priority-adaptive-events-seed95602.json","ns-3 MAHDRL adaptive event"),
                   ("heuristic-priority-adaptive-events-seed95602.json","ns-3 heuristic adaptive event")):
    d=json.loads((CORR/file).read_text()); e=d["energy"]
    energy_rows.append({"scenario":label,"duration_s":d["duration_s"],"generated":d["generated"],
                        "energy_spent_j":e["spent_j"],"energy_stored_j":e["stored_j"],
                        "energy_residual_j":e["residual_j"],"charger":d["charger"]})
py=json.loads((RUN/"energy-validation/python-selected-priority-profile-seed95602.json").read_text())
energy_rows.append({"scenario":"Python selected-profile model","duration_s":py["duration_s"],
                    "generated":py["generated"],"energy_spent_j":py["energy_spent_j"],
                    "energy_stored_j":py["energy_stored_j"],"energy_residual_j":None,"charger":"off"})
with (OUT/"energy-comparison.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(energy_rows[0])); w.writeheader(); w.writerows(energy_rows)
fig,ax=plt.subplots(figsize=(9,4.8),constrained_layout=True)
labels=[r["scenario"] for r in energy_rows]; vals=[r["energy_spent_j"] for r in energy_rows]
ax.bar(np.arange(len(vals)),vals,color=["#9c2c35","#d77a23","#ad343e","#246a73","#6c757d"])
ax.set(xticks=np.arange(len(vals)),xticklabels=labels,ylabel="Modeled sensor energy spent (J / 30 s)",
       title="Energy use under distinct sampling implementations")
plt.setp(ax.get_xticklabels(),rotation=18,ha="right"); ax.grid(axis="y",alpha=.25)
ax.text(.01,.98,"Scenarios use different offered packet counts; not an equal-load controller comparison.",
        transform=ax.transAxes,va="top",fontsize=8)
fig.savefig(GRAPHS/"sampling-domain-energy-comparison.png",dpi=300); plt.close(fig)

# Raw 10,000-row convergence curves plus a clearly labelled 200-update rolling mean.
metrics_path=ROOT/"outputs/guided-experiments-10000/icu-110-candidate/metrics.jsonl"
metrics=[json.loads(line) for line in metrics_path.open() if line.strip()]
if len(metrics)!=10000: raise RuntimeError(f"expected 10,000 training rows, got {len(metrics)}")
updates=np.array([m["update"] for m in metrics])
fig,ax=plt.subplots(2,2,figsize=(12,7),constrained_layout=True)
for axis,key,title,ylabel in ((ax[0,0],"episode_reward","Training reward","Reward (unitless)"),
                             (ax[0,1],"weighted_aoi_s","Priority-weighted AoI","AoI (s)"),
                             (ax[1,0],"pdr","Packet delivery ratio","PDR (fraction)"),
                             (ax[1,1],"value_loss","Critic value loss","Loss (training units)")):
    values=np.array([float(m.get(key,float("nan"))) for m in metrics])
    axis.plot(updates,values,color="#9aa0a6",linewidth=.45,alpha=.45,label="Raw update")
    if len(values)>=200:
        rolling=np.convolve(values,np.ones(200)/200,mode="valid")
        axis.plot(updates[199:],rolling,color="#1f5a94",linewidth=1.3,label="200-update rolling mean")
    axis.set(title=title,xlabel="PPO update",ylabel=ylabel); axis.grid(alpha=.2); axis.legend(fontsize=7)
fig.suptitle("Completed 10,000-update training history (raw rows and rolling mean)")
fig.savefig(GRAPHS/"training-convergence-10000.png",dpi=300); plt.close(fig)

# Compact preservation audit after all evaluation activity.
preserve_paths = [ROOT / "outputs/guided-experiments-10000/icu-110-candidate/best.pt",
                  ROOT / "outputs/guided-experiments-10000/icu-110-candidate/latest.pt",
                  ROOT / "outputs/guided-experiments-10000/icu-110-candidate/metrics.jsonl",
                  ROOT / "configs/hospital_v2_selected.json"]
def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1<<20),b""): h.update(block)
    return h.hexdigest()
before = {x["path"]: x["sha256"] for x in json.loads((RUN/"preservation-audit/before.json").read_text())["files"]}
before_entries = json.loads((RUN/"preservation-audit/before.json").read_text())["files"]
after = []
for item in before_entries:
    p=Path(item["path"])
    current=sha(p)
    is_source=p.suffix in {".py", ".cc"}
    after.append({"path":str(p),"before_sha256":item["sha256"],"after_sha256":current,
                  "size_bytes":p.stat().st_size,"unchanged":item["sha256"]==current,
                  "change_expected":is_source})
(RUN/"preservation-audit/after.json").write_text(json.dumps({"files":after,
    "checkpoints_config_metrics_previous_report_unchanged":all(x["unchanged"] for x in after if not x["change_expected"]),
    "source_changes_are_recorded":all(x["unchanged"] or x["change_expected"] for x in after)},indent=2)+"\n")
print(json.dumps(summary, indent=2))
