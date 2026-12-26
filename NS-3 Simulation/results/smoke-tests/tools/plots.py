#!/usr/bin/env python3
"""300-DPI PNG graphs for the smoke/performance report, from measured JSON/CSV only."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np

SM = Path(__file__).resolve().parents[1]
M = SM / "metrics"; G = SM / "graphs"; G.mkdir(exist_ok=True)
BLUE, ORANGE, AQUA, GREY, INK, MUTED = "#257de0", "#f47230", "#00b894", "#9c9c9c", "#1f1f1f", "#5f5f5f"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": "#c8c8c8",
                     "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": "#ececec", "grid.linewidth": .6, "axes.axisbelow": True,
                     "axes.titleweight": "bold", "axes.titlesize": 10, "legend.frameon": False})
manifest = []


def load(name):
    return json.loads((M / name).read_text())


def save(fig, name, sources, note):
    path = G / name
    fig.tight_layout(); fig.savefig(path, dpi=300); plt.close(fig)
    manifest.append({"file": name, "dpi": 300, "sources": sources, "content": note})


def barh(ax, labels, values, fmt, color=BLUE):
    y = np.arange(len(labels))
    ax.barh(y, values, color=color, height=.6, edgecolor="white", linewidth=1)
    ax.set_yticks(y, labels); ax.invert_yaxis(); ax.grid(axis="y", visible=False)
    for yi, v in zip(y, values):
        ax.text(v, yi, " " + fmt(v), va="center", ha="left", color=INK, fontsize=8)
    ax.set_xlim(0, max(values) * 1.22)


# 1 epoch reset: PDR
rows = load("epoch-study.json")["rows"]; epochs = [1, 2, 4, 8, 16]
fig, ax = plt.subplots(figsize=(6.2, 3.4))
for seed, marker in zip((2711, 2712, 2713), ("o", "s", "^")):
    vals = [100 * next(r["pdr"] for r in rows if r["seed"] == seed and r["epochs"] == e) for e in epochs]
    ax.plot(epochs, vals, color=GREY, lw=1, marker=marker, ms=4, label=f"seed {seed}")
mean = [100 * np.mean([r["pdr"] for r in rows if r["epochs"] == e]) for e in epochs]
ax.plot(epochs, mean, color=BLUE, lw=2, marker="o", ms=7, label="mean of 3 seeds")
for e, v in zip(epochs, mean):
    ax.annotate(f"{v:.2f}%", (e, v), textcoords="offset points", xytext=(6, 6), fontsize=8, color=INK)
ax.set_xscale("log", base=2); ax.set_xticks(epochs, [f"{e}\n({8/e:g} s)" for e in epochs])
ax.set_xlabel("Number of ns-3 epochs for the same 8 s of traffic (epoch length)")
ax.set_ylabel("Packet delivery ratio (%)"); ax.set_title("Packet delivery falls as ns-3 is rebuilt more often")
ax.legend(loc="lower left", fontsize=8)
save(fig, "epoch-reset-pdr.png", ["metrics/epoch-study.json"], "PDR versus epoch count, fixed controller")

# 2 epoch reset: loss rate by packet order
fig, ax = plt.subplots(figsize=(6.2, 3.4))
orders = [("first", "First packet of each station in an epoch", ORANGE),
          ("second", "Second packet", AQUA), ("later", "Third and later packets", BLUE)]
width = .26; x = np.arange(len(epochs))
for i, (key, label, color) in enumerate(orders):
    vals = []
    for e in epochs:
        g = sum(r["loss_by_packet_order_in_epoch"][key]["generated"] for r in rows if r["epochs"] == e)
        l = sum(r["loss_by_packet_order_in_epoch"][key]["lost"] for r in rows if r["epochs"] == e)
        vals.append(100 * l / g if g else np.nan)
    bars = ax.bar(x + (i - 1) * width, vals, width, color=color, label=label, edgecolor="white", linewidth=1)
    for b, v in zip(bars, vals):
        if not np.isnan(v):
            ax.text(b.get_x() + b.get_width() / 2, v, f"{v:.1f}", ha="center", va="bottom", fontsize=7, color=INK)
ax.set_xticks(x, [str(e) for e in epochs]); ax.set_xlabel("Number of ns-3 epochs (16 epochs of 0.5 s have no third packet)")
ax.set_ylabel("Packets lost (%)"); ax.set_title("Losses concentrate on the first packets after each rebuild")
ax.legend(fontsize=8, loc="upper left"); ax.grid(axis="x", visible=False)
save(fig, "epoch-reset-loss-by-packet-order.png", ["metrics/epoch-study.json"], "loss rate by packet order")

# 3 epoch reset: MAC failed attempts
fig, ax = plt.subplots(figsize=(6.2, 3.0))
mac = [np.mean([r["mac_failed_data_attempts"] for r in rows if r["epochs"] == e]) for e in epochs]
ax.plot(epochs, mac, color=BLUE, lw=2, marker="o", ms=7)
for e, v in zip(epochs, mac):
    ax.annotate(f"{v:,.0f}", (e, v), textcoords="offset points", xytext=(6, -12), fontsize=8, color=INK)
ax.set_xscale("log", base=2); ax.set_xticks(epochs, [str(e) for e in epochs])
ax.set_xlabel("Number of ns-3 epochs for 8 s of traffic"); ax.set_ylabel("Failed MAC data attempts per run")
ax.set_title("Medium access control (MAC) retries grow with every rebuild")
save(fig, "epoch-reset-mac-failures.png", ["metrics/epoch-study.json"], "MAC failed attempts vs epochs")

# 4 SINR composition
s = load("sinr-audit.json"); kinds = ["data", "control", "beacon", "management"]
names = {"data": "Data frames", "control": "Control frames\n(acknowledgements)", "beacon": "Beacons from APs",
         "management": "Management frames"}
fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.2))
barh(axes[0], [names[k] for k in kinds], [100 * s["by_kind"][k]["share"] for k in kinds], lambda v: f"{v:.1f}%")
axes[0].set_xlabel("Share of aggregate samples (%)"); axes[0].set_title("What the aggregate averages")
vals = [s["by_kind"][k]["mean_linear"] for k in kinds]
barh(axes[1], [names[k] for k in kinds], vals, lambda v: f"{v:,.0f}", color=ORANGE)
axes[1].xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(4)); axes[1].xaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))
axes[1].set_yticklabels([]); axes[1].set_xlabel("Mean SINR, linear"); axes[1].set_title("Mean SINR by frame type")
axes[1].axvline(s["aggregate_mean_rx_sinr_linear"], color=INK, lw=1, ls="--")
axes[1].text(s["aggregate_mean_rx_sinr_linear"], 3.55, f" reported aggregate {s['aggregate_mean_rx_sinr_linear']:,.0f}",
             fontsize=7, color=INK, va="bottom")
fig.suptitle("Aggregate access-point SINR mixes frame types (seed 1603, 8 s)", fontsize=10, fontweight="bold")
save(fig, "sinr-aggregate-composition.png", ["metrics/sinr-audit.json"], "SINR sample composition")

# 5 ns-3 scaling
sc = load("perf-ns3-scaling.json")["rows"]
fig, ax = plt.subplots(figsize=(6.2, 3.3))
d = [r["duration_s"] for r in sc]; wall = [r["ns3_wall_s_sum"] for r in sc]; sim = [1 + x + .25 for x in d]
ax.plot(d, wall, color=BLUE, lw=2, marker="o", ms=7, label="ns-3 wall time, all 3 channel groups")
ax.plot(d, sim, color=GREY, lw=1.5, ls="--", label="simulated time (real-time reference)")
for x_, w in zip(d, wall):
    ax.annotate(f"{w:.1f} s", (x_, w), textcoords="offset points", xytext=(-8, 8), fontsize=8, color=INK)
ax.set_xlabel("Traffic duration (s), 0.25 s sampling, 110 sensors"); ax.set_ylabel("Seconds")
ax.set_title("ns-3 run time grows linearly; about 2x faster than real time"); ax.legend(fontsize=8)
save(fig, "ns3-runtime-scaling.png", ["metrics/perf-ns3-scaling.json"], "wall vs duration")

# 6 load scaling
ld = load("perf-ns3-load.json")["rows"]
fig, ax = plt.subplots(figsize=(6.2, 3.0))
labels = [f"{r['interval_s']:g} s sampling\n({r['generated']:,} packets)" for r in ld]
rtf = [(1 + r["duration_s"] + .25) / r["ns3_wall_s_sum"] for r in ld]
barh(ax, labels, rtf, lambda v: f"{v:.2f}x real time")
ax.axvline(1, color=INK, lw=1, ls="--"); ax.set_xlabel("Hospital-level speed (simulated seconds per wall second)")
ax.set_title("Below 0.1 s sampling ns-3 runs slower than real time")
save(fig, "ns3-load-speed.png", ["metrics/perf-ns3-load.json"], "speed vs offered load")

# 7/8 resources per workload
work = [("Repository test suite (209 tests)", "repository-suite-after.json"),
        ("Package tests (11 tests)", "focused-after.json"),
        ("ns-3 build", "build-ns3.json"),
        ("Python mode, fair, 8 s", "perf/python-fair-8s.json"),
        ("Python mode, MAHDRL inference, 8 s", "perf/python-mahdrl-8s.json"),
        ("ns-3 mode + paired energy, 8 s", "modes/ns3-reflected-seed1603.json"),
        ("Replay of recorded events", "modes/replay-recorded-seed1603.json"),
        ("Closed loop, heuristic, 3 x 2 s", "modes/closed-loop-heuristic-seed2701.json"),
        ("Closed loop, MAHDRL, 3 x 2 s", "modes/closed-loop-mahdrl-seed2801.json"),
        ("Closed loop, heuristic, 25 x 2 s", "perf/closed-loop-heuristic-25x2s.json")]
data = [(label, load(f)) for label, f in work]
fig, ax = plt.subplots(figsize=(7.0, 3.8))
barh(ax, [l for l, _ in data], [m["peak_sampled_tree_rss_mib"] for _, m in data], lambda v: f"{v:.0f} MiB")
ax.set_xlabel("Peak resident memory of the process tree (MiB)"); ax.set_title("Peak memory (RAM) by workload")
save(fig, "resource-peak-memory.png", [f for _, f in work], "peak RSS")
fig, ax = plt.subplots(figsize=(7.0, 3.8))
barh(ax, [l for l, _ in data], [m["wall_s"] for _, m in data], lambda v: f"{v:.1f} s", color=AQUA)
ax.set_xlabel("Wall-clock execution time (s)"); ax.set_title("Execution time by workload")
save(fig, "resource-execution-time.png", [f for _, f in work], "wall time")
fig, ax = plt.subplots(figsize=(7.0, 3.8))
barh(ax, [l for l, _ in data], [100 * m["mean_cores_busy"] for _, m in data], lambda v: f"{v:.0f}%", color=ORANGE)
ax.set_xlabel("Mean CPU use (% of one logical core; 16 available)"); ax.set_title("Mean CPU use by workload")
save(fig, "resource-cpu.png", [f for _, f in work], "mean CPU")

# 9 closed-loop long run: epoch time and memory
stamps = [float(l.split("\t")[0]) for l in (SM / "logs/closed-loop-25-epoch-stamps.txt").read_text().splitlines() if '"epoch"' in l]
dt = np.diff([0] + stamps)
samples = list(csv.DictReader((M / "perf/closed-loop-heuristic-25x2s-samples.csv").open()))
fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.0))
axes[0].plot(range(len(dt)), dt, color=BLUE, lw=2, marker="o", ms=4)
axes[0].axhline(2, color=GREY, ls="--", lw=1); axes[0].text(0, 2.02, "2 s simulated per epoch", fontsize=7, color=MUTED)
axes[0].set_ylim(0, 2.4); axes[0].set_xlabel("Epoch"); axes[0].set_ylabel("Wall time per epoch (s)")
axes[0].set_title("Epoch time stays below real time")
axes[1].plot([float(x["t_s"]) for x in samples], [float(x["rss_bytes"]) / 2**20 for x in samples], color=ORANGE, lw=2)
axes[1].set_xlabel("Wall time (s)"); axes[1].set_ylabel("Process-tree memory (MiB)")
axes[1].set_title("Memory grows about 0.4 MiB per epoch")
save(fig, "closed-loop-long-run.png", ["logs/closed-loop-25-epoch-stamps.txt", "metrics/perf/closed-loop-heuristic-25x2s-samples.csv"],
     "25-epoch heuristic run timing and memory")

# 10 website soak memory
fig, ax = plt.subplots(figsize=(6.2, 3.0))
for mode, color, label in (("plain", BLUE, "Shared simulator"), ("live", ORANGE, "Live ns-3 telemetry overlay"),
                           ("replay", AQUA, "Recorded ns-3 replay")):
    w = load(f"website-soak-{mode}.json")
    ax.plot([x["t_s"] for x in w["samples"]], [x["rss_mib"] for x in w["samples"]], color=color, lw=2, label=label)
ax.set_xlabel("Soak time (s), both sites polled 4 times per second"); ax.set_ylabel("Backend memory (MiB)")
ax.set_ylim(0, 100); ax.set_title("Website backend memory is flat during soak"); ax.legend(fontsize=8, loc="lower right")
save(fig, "website-soak-memory.png", ["metrics/website-soak-*.json"], "website RSS over time")

# 11 energy per packet
e = load("energy-ledger-comparison.json")
fig, ax = plt.subplots(figsize=(6.2, 2.6))
barh(ax, ["Closed-loop ledger\n(full transmit power, as ns-3)", "Paired Python model\n(transmit power control)"],
     [1e6 * e["closed_loop_j_per_packet_formula"], 1e6 * e["python_j_per_packet"]], lambda v: f"{v:.0f} µJ")
ax.set_xlabel("Sensor energy per generated packet (microjoules)")
ax.set_title("Energy ledgers differ by transmit power control")
save(fig, "energy-per-packet-ledgers.png", ["metrics/energy-ledger-comparison.json"], "energy per packet")

(G / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print("\n".join(m["file"] for m in manifest))
