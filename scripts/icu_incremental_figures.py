#!/usr/bin/env python3
"""Publication-oriented plots from this iteration's measured CSV/JSON records."""
import csv
import json
import statistics
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


ROOT = Path("outputs/final-research/icu-research")
OPT = Path("outputs/final-research/optimization-20261211")
OUT = Path("outputs/final-research/figures")
OUT.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"font.size": 10, "axes.spines.top": False,
                     "axes.spines.right": False, "figure.dpi": 300,
                     "savefig.dpi": 300})


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def event_plot():
    data = json.loads((ROOT / "event-driven-heldout/summary.json").read_text())
    names = ["slot-end/fair", "event-driven/fair", "event-driven/balanced-association"]
    # Balanced association uses same event timing only in the handover sweep, so its
    # observations are loaded separately and retain their own seeds/workload.
    vals, labels, pdr = [], [], []
    for key in names[:2]:
        v = data["summary"][key]
        vals.append((v["hospital_weighted_aoi_mean_s"], v["icu_mean_aoi_mean_s"],
                     v["hospital_worst_patient_mean_aoi_mean_s"]))
        pdr.append((v["hospital_pdr_mean"], v["icu_pdr_mean"]))
        labels.append(key.replace("/", "\n"))
    h = json.loads((ROOT / "handover-event-dev/summary.json").read_text())["summary"]["balanced-association"]
    vals.append((h["weighted_aoi_mean_s"], h["icu_aoi_mean_s"], h["worst_patient_mean_aoi_s"]))
    pdr.append((h["pdr_mean"], h["icu_pdr_mean"]))
    labels.append("event-driven\nbalanced")
    fig, ax = plt.subplots(figsize=(8.1, 4.4))
    x = np.arange(len(labels)); width = .24
    for j, (label, col) in enumerate((("Hospital weighted", "#176B87"), ("ICU average", "#50A3A2"), ("Worst-patient average", "#E67E22"))):
        ax.bar(x + (j-1)*width, [r[j]*1000 for r in vals], width, label=label, color=col)
    ax.axhline(400, color="#176B87", linestyle="--", linewidth=1, label="400 ms goal")
    ax.axhline(450, color="#E67E22", linestyle=":", linewidth=1, label="450 ms tail goal")
    ax.set_ylabel("Time-average AoI (ms)"); ax.set_xticks(x, labels); ax.legend(frameon=False, ncol=2)
    ax.set_title("110-bed hospital AoI under matched event timing")
    save(fig, "event-driven-aoi-heldout")


def handover_plot():
    data = json.loads((ROOT / "handover-event-dev/summary.json").read_text())["summary"]
    keys = ["baseline", "sticky-association", "balanced-association"]
    labels = ["SINR baseline", "Sticky", "Balanced"]
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    x = np.arange(3); width = .34
    ax.bar(x-width/2, [data[k]["worst_patient_mean_aoi_s"]*1000 for k in keys], width,
           label="Worst-patient mean AoI (ms)", color="#D9822B")
    ax.set_ylabel("AoI (ms)"); ax.set_xticks(x, labels)
    ax2 = ax.twinx(); ax2.spines["top"].set_visible(False)
    ax2.bar(x+width/2, [data[k]["handovers_mean"] for k in keys], width,
            label="Handovers", color="#176B87")
    ax2.set_ylabel("AP handovers per 200-step run")
    ax.set_title("Development-seed handover and freshness trade-off")
    h1,l1=ax.get_legend_handles_labels(); h2,l2=ax2.get_legend_handles_labels()
    ax.legend(h1+h2,l1+l2,frameon=False,loc="upper left")
    save(fig,"handover-freshness-tradeoff-dev")


def ns3_plot():
    path = ROOT / "ns3-reflection-20hz-3ch/summary.csv"
    with path.open(newline="") as f: rows=list(csv.DictReader(f))
    fig, ax = plt.subplots(figsize=(7.2,4.2))
    groups = [("historical-100-bed","direct"),("historical-100-bed","reflected"),
              ("icu-110-bed","direct"),("icu-110-bed","reflected")]
    labels=[]; means=[]; errors=[]
    for topology, mode in groups:
        ys=[100*float(r["pdr"]) for r in rows if r["topology"]==topology and r["mode"]==mode]
        labels.append(("100-bed" if topology.startswith("historical") else "110-bed")+"\n"+mode)
        means.append(np.mean(ys)); errors.append(np.std(ys,ddof=1) if len(ys)>1 else 0)
    bars=ax.bar(np.arange(len(labels)),means,yerr=errors,capsize=4,
                color=["#176B87","#B14E4E","#176B87","#B14E4E"])
    ax.axhline(99,color="#246B45",linestyle="--",label="99% target")
    ax.set_ylim(0,102); ax.set_ylabel("Packet delivery ratio (%)"); ax.set_xticks(range(len(labels)),labels)
    ax.bar_label(bars,fmt="%.1f%%",padding=2); ax.legend(frameon=False)
    ax.set_title("ns-3 3-channel reuse, 20 Hz, 128-byte packets")
    save(fig,"ns3-reflected-vs-direct-20hz")


def matched_plot():
    path=OPT/"matched-event-ns3-v2/matched-summary.csv"
    if not path.exists():return
    with path.open(newline="") as f:rows=list(csv.DictReader(f))
    groups=[("Python event model","reflected"),("Python event model","combined"),("ns-3 packet-level","direct"),
            ("ns-3 packet-level","reflected"),("ns-3 packet-level","combined")]
    labels=[];means=[];errors=[]
    for evidence,mode in groups:
        vals=[100*float(r["pdr"]) for r in rows if r.get("evidence")==evidence and r.get("propagation")==mode]
        if not vals:continue
        labels.append(("Python\nmodel" if evidence.startswith("Python") else "ns-3\n"+mode))
        means.append(np.mean(vals));errors.append(np.std(vals,ddof=1) if len(vals)>1 else 0)
    fig,ax=plt.subplots(figsize=(8.2,4.3));bars=ax.bar(range(len(labels)),means,yerr=errors,capsize=4,
        color=["#4E9A72" if x.startswith("Python") else ("#176B87" if "direct" in x or "combined" in x else "#B14E4E") for x in labels])
    ax.axhline(99,color="#246B45",ls="--",label="99% PDR goal");ax.set_ylim(0,102)
    ax.set_ylabel("Packet delivery ratio (%)");ax.set_xticks(range(len(labels)),labels);ax.bar_label(bars,fmt="%.2f%%",padding=2)
    ax.legend(frameon=False);ax.set_title("Matched 110-bed 0.25 s packet cadence (8 s)")
    save(fig,"matched-python-ns3-pdr")


def codebook_plot():
    rows=[]
    for dirname in ("ns3-reflected-codebook-v2","ns3-reflected-codebook-256dev","ns3-reflected-codebook-256heldout","ns3-reflected-codebook-512dev","ns3-reflected-codebook-512heldout"):
        path=OPT/f"{dirname}/codebook-study.csv"
        if not path.exists():continue
        with path.open(newline="") as f:
            rows.extend({**r,"study":dirname} for r in csv.DictReader(f))
    if not rows:return
    groups=list(dict.fromkeys((r["study"],r["candidate"]) for r in rows));labels=[];means=[];errors=[]
    for study,candidate in groups:
        vals=[100*float(r["pdr"]) for r in rows if r["study"]==study and r["candidate"]==candidate]
        labels.append(study.replace("ns3-reflected-codebook-","")+"\n"+candidate)
        means.append(np.mean(vals));errors.append(np.std(vals,ddof=1) if len(vals)>1 else 0)
    fig,ax=plt.subplots(figsize=(8,4.4));bars=ax.bar(range(len(labels)),means,yerr=errors,capsize=3,
        color="#176B87");ax.axhline(99,color="#246B45",ls="--",label="99% target")
    ax.set_ylim(0,102);ax.set_ylabel("Reflected-only PDR (%)");ax.set_xticks(range(len(labels)),labels,rotation=18,ha="right")
    ax.bar_label(bars,fmt="%.1f%%",padding=2);ax.legend(frameon=False)
    ax.set_title("Shared RIS phase objective sweep, ns-3 packet simulation")
    save(fig,"reflected-ris-objective-sweep")


def battery_plot():
    path=OPT/"outage-6h-32j-seed704/minute_metrics.csv"
    if not path.exists():return
    data=np.genfromtxt(path,delimiter=",",names=True)
    fig,ax=plt.subplots(figsize=(7.3,4.2));ax.plot(data["sim_time_s"]/3600,data["mean_battery_j"],label="Mean sensor battery",lw=2,color="#176B87")
    ax.plot(data["sim_time_s"]/3600,data["min_battery_j"],label="Minimum sensor battery",lw=1.6,color="#D9822B")
    ax.axvline(6,color="#246B45",ls="--",label="6 h backup target");ax.set_xlabel("Outage time (hours)")
    ax.set_ylabel("Stored energy (J)");ax.set_title("Fresh 110-sensor, 32 J outage run (seed 704)")
    ax.legend(frameon=False);save(fig,"battery-six-hour-seed704")


def ris512_battery_plot():
    path=OPT/"outage-6h-32j-ris512-seed705/minute_metrics.csv"
    if not path.exists():return
    data=np.genfromtxt(path,delimiter=",",names=True)
    fig,ax=plt.subplots(figsize=(7.3,4.2))
    ax.plot(data["sim_time_s"]/3600,data["mean_battery_j"],label="Mean sensor battery",lw=2,color="#176B87")
    ax.plot(data["sim_time_s"]/3600,data["min_battery_j"],label="Minimum sensor battery",lw=1.6,color="#D9822B")
    ax.axvline(6,color="#246B45",ls="--",label="6 h backup target")
    ax.set_xlabel("Outage time (hours)");ax.set_ylabel("Stored energy (J)")
    ax.set_title("Selected 512-RIS configuration, 110 sensors, 32 J (seed 705)")
    ax.legend(frameon=False);save(fig,"battery-six-hour-ris512-seed705")


def control_resolution_plot():
    path=OPT/"event-control-resolution/summary.json"
    if not path.exists():return
    rows=json.loads(path.read_text())["summary"]
    labels=[f"{r['control_interval_s']:.2f}s\n{r['association']}" for r in rows]
    fig,ax=plt.subplots(figsize=(8,4.4));x=np.arange(len(rows));w=.24
    for j,(key,label,color) in enumerate((("weighted_aoi_mean_s","Weighted hospital","#176B87"),
        ("icu_mean_aoi_s","ICU mean","#50A3A2"),("worst_patient_mean_aoi_s","Worst patient","#E67E22"))):
        ax.bar(x+(j-1)*w,[1000*r[key] for r in rows],w,label=label,color=color)
    ax.axhline(200,color="#50A3A2",ls=":",lw=1,label="200 ms ICU goal")
    ax.axhline(400,color="#176B87",ls="--",lw=1,label="400 ms hospital goal")
    ax.set_ylabel("Time-average AoI (ms)");ax.set_xticks(x,labels);ax.legend(frameon=False,ncol=2)
    ax.set_title("Control timer resolution, matched event-model workload")
    save(fig,"event-control-resolution")


def long_reliability_plot():
    path=OPT/"icu-long-reliability-512/"
    if not path.exists():return
    import glob,math
    arms=[("selected-balanced-50ms-heldout-", "Selected 512 RIS"),
          ("icu-fast-age-trigger-development-", "Faster ICU sampling (dev)")]
    rows=[]
    for prefix,label in arms:
        group=[json.loads(Path(p).read_text()) for p in glob.glob(str(path/(prefix+"*.json")))]
        if not group:continue
        k=sum(r["icu"]["delivered"] for r in group);n=sum(r["icu"]["offered"] for r in group)
        p=k/max(n,1);z=1.959963984540054;den=1+z*z/n
        center=(p+z*z/(2*n))/den;half=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
        rows.append((label,k,n,p,center-half,center+half,
            statistics.mean(r["icu"]["mean_time_average_aoi_s"] for r in group),
            max(r["icu"]["max_instantaneous_peak_aoi_s"] for r in group)))
    if not rows:return
    fig,(ax,age)=plt.subplots(1,2,figsize=(10,4.4));x=np.arange(len(rows))
    pcts=[r[3]*100 for r in rows];lo=[(r[3]-r[4])*100 for r in rows];hi=[(r[5]-r[3])*100 for r in rows]
    bars=ax.bar(x,pcts,yerr=[lo,hi],capsize=4,color=["#176B87","#D9822B"][:len(rows)])
    ax.axhline(99.99,color="#246B45",ls="--",label="99.99% ICU goal");ax.set_ylim(99.96,100.002)
    ax.set_ylabel("ICU packet delivery (%)");ax.set_xticks(x,[r[0] for r in rows],rotation=12,ha="right")
    ax.bar_label(bars,labels=[f"{r[1]}/{r[2]}" for r in rows],padding=4,fontsize=8);ax.legend(frameon=False)
    age.bar(x,[r[6]*1000 for r in rows],width=.38,label="Mean ICU AoI",color="#50A3A2")
    age.bar(x+.38,[r[7]*1000 for r in rows],width=.38,label="Maximum peak",color="#E67E22")
    age.axhline(500,color="#E67E22",ls="--",label="500 ms peak goal");age.set_ylabel("AoI (ms)")
    age.set_xticks(x+.19,[r[0] for r in rows],rotation=12,ha="right");age.legend(frameon=False,fontsize=8)
    fig.suptitle("600 s ICU reliability and freshness on the 512-element RIS model")
    save(fig,"icu-long-reliability-512")


def packet_timestamp_plot():
    path=OPT/"packet-timestamp-matched/timestamp-validation.json"
    if not path.exists():return
    d=json.loads(path.read_text());names=["Python event model","ns-3 server receive"]
    means=[d["python"]["server_age_on_delivery_s"]["mean_s"]*1000,
           d["ns3"]["server_age_on_delivery_s"]["mean_s"]*1000]
    p95=[d["python"]["server_age_on_delivery_s"]["p95_s"]*1000,
         d["ns3"]["server_age_on_delivery_s"]["p95_s"]*1000]
    fig,ax=plt.subplots(figsize=(7,4.2));x=np.arange(2);w=.34
    ax.bar(x-w/2,means,w,label="Mean generation-to-server",color="#176B87")
    ax.bar(x+w/2,p95,w,label="95th percentile",color="#D9822B")
    ax.set_ylabel("Packet age at successful server receipt (ms)");ax.set_xticks(x,names)
    ax.legend(frameon=False);ax.set_title("Timestamp comparison; same packet generation phases")
    save(fig,"matched-packet-timestamps")


if __name__ == "__main__":
    event_plot(); handover_plot()
    if (ROOT / "ns3-reflection-20hz-3ch/summary.csv").exists(): ns3_plot()
    matched_plot();codebook_plot();battery_plot();control_resolution_plot()
    long_reliability_plot();packet_timestamp_plot();ris512_battery_plot()
    print(f"wrote 300-DPI PNG figures to {OUT}")
