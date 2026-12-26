#!/usr/bin/env python3
"""Create ICU iteration figures from recorded CSV/JSON evidence only."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


ROOT = Path("outputs/final-research/icu-research")
OUT = Path("outputs/final-research/figures")
COLORS = {"fair": "#146c94", "edf": "#f08a24", "aoi": "#2f855a",
          "curriculum": "#805ad5", "joint-s341": "#c53030",
          "control-s342": "#718096", "learned": "#718096"}


def rows(path):
    with path.open(newline="") as stream:
        return list(csv.DictReader(stream))


def save(fig, stem):
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"icu-{stem}.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def main():
    global ROOT, OUT
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    ROOT, OUT = args.root, args.output
    plt.rcParams.update({"font.size": 9, "axes.grid": True, "grid.alpha": .25,
                         "figure.figsize": (7.2, 4.2)})

    # Sensor backup traces, preserving right-censored data and actual battery state.
    candidates = [("16.67 J", ROOT / "outage-6h-corrected" / "minute_metrics.csv"),
                  ("32 J", ROOT / "outage-6h-32j" / "minute_metrics.csv")]
    for seed in (702, 703):
        candidates.append((f"32 J seed {seed}",
                           ROOT / f"outage-6h-32j-seed{seed}" / "minute_metrics.csv"))
    fig, ax = plt.subplots()
    plotted = False
    for label, path in candidates:
        summary_path = path.parent / "six-hour-outage.json"
        complete = False
        if summary_path.exists():
            summary = json.loads(summary_path.read_text())
            complete = (summary.get("progress", {}).get("steps_completed") ==
                        summary.get("protocol", {}).get("steps_target"))
        if path.exists() and complete:
            data = rows(path)
            ax.plot([float(r["sim_time_s"]) / 3600 for r in data],
                    [float(r["mean_battery_j"]) for r in data], label=f"{label} mean")
            ax.plot([float(r["sim_time_s"]) / 3600 for r in data],
                    [float(r["min_battery_j"]) for r in data], linestyle="--", label=f"{label} minimum")
            plotted = True
    if plotted:
        ax.set(xlabel="Simulated outage time (h)", ylabel="Battery energy (J)",
               title="110-sensor battery state during a six-hour outage")
        ax.legend(); save(fig, "battery-outage")
    else:
        plt.close(fig)

    eval_path = ROOT / "evaluation-110-final" / "summary.csv"
    if not eval_path.exists():
        eval_path = ROOT / "evaluation-110-labeled-v2" / "summary.csv"
    if eval_path.exists():
        data = rows(eval_path)
        names = list(dict.fromkeys(r["controller"] for r in data))
        vals = [[float(r["weighted_time_average_aoi_s"]) for r in data if r["controller"] == name]
                for name in names]
        fig, ax = plt.subplots()
        bp = ax.boxplot(vals, tick_labels=names, patch_artist=True, showmeans=True)
        for patch, name in zip(bp["boxes"], names):
            patch.set_facecolor(COLORS.get(name, "#4a5568")); patch.set_alpha(.72)
        ax.axhline(.4, color="#c53030", linestyle=":", label="0.4 s research target")
        ax.set(ylabel="Priority-weighted time-average AoI (s)", title="Matched 110-bed held-out controller evaluation")
        ax.tick_params(axis="x", rotation=22); ax.legend(); save(fig, "controller-aoi")

    hand_path = ROOT / "handover-v2" / "handover-study.csv"
    if hand_path.exists():
        data = rows(hand_path)
        fig, ax1 = plt.subplots()
        labels = [r["case"] for r in data]
        x = np.arange(len(data))
        ax1.bar(x - .18, [float(r["handovers"]) for r in data], .36,
                color="#146c94", label="handovers")
        ax1.set_ylabel("AP handovers (count)"); ax1.set_xticks(x, labels, rotation=20, ha="right")
        ax2 = ax1.twinx()
        ax2.bar(x + .18, [100*float(r["pdr"]) for r in data], .36,
                color="#f08a24", label="PDR")
        ax2.set_ylabel("PDR (%)"); ax2.axhline(99, color="#c53030", linestyle=":")
        ax1.set_title("Held-out handover trade-off"); save(fig, "handover-tradeoff")

    ns3_high = ROOT / "ns3-high-load-matched" / "summary.csv"
    ns3_path = ROOT / "ns3-topology-matrix-payload128" / "summary.csv"
    if ns3_high.exists():
        data = rows(ns3_high)
        groups = list(dict.fromkeys((r["topology"], r["mode"], r["channels"]) for r in data))
        labels = [f"{topo}\n{mode}, reuse {channel}" for topo, mode, channel in groups]
        pdr = [100*np.mean([float(r["pdr"]) for r in data
                            if (r["topology"], r["mode"], r["channels"]) == g]) for g in groups]
        fig, ax = plt.subplots(figsize=(10, 4.5))
        ax.bar(np.arange(len(groups)), pdr,
               color=["#146c94" if "100" in g[0] else "#805ad5" for g in groups])
        ax.set_xticks(np.arange(len(groups)), labels, rotation=40, ha="right", fontsize=7)
        ax.set(ylabel="Packet delivery ratio (%)", ylim=(0, 101),
               title="Matched ns-3 high-load validation (20 Hz; seed mean)")
        ax.grid(axis="y", alpha=.2)
        save(fig, "ns3-pdr-20hz-matched")
    elif ns3_path.exists():
        data = rows(ns3_path)
        groups = list(dict.fromkeys((r["topology"], r["channels"]) for r in data))
        labels = [f"{topo}\nreuse {channel}" for topo, channel in groups]
        pdr = [100*np.mean([float(r["pdr"]) for r in data
                            if (r["topology"], r["channels"]) == g]) for g in groups]
        fig, ax = plt.subplots()
        ax.bar(np.arange(len(groups)), pdr, color="#146c94")
        ax.set_xticks(np.arange(len(groups)), labels)
        ax.set(ylabel="Packet delivery ratio (%)", ylim=(98.5, 100.1),
               title="Matched ns-3 packet simulations (three seeds per case)")
        save(fig, "ns3-pdr")

    ns3_high = ROOT / "ns3-topology-matrix-20hz" / "summary.csv"
    if ns3_high.exists():
        data = rows(ns3_high)
        groups = list(dict.fromkeys((r["topology"], r["channels"]) for r in data))
        labels = [f"{topo}\nreuse {channel}" for topo, channel in groups]
        pdr = [100*np.mean([float(r["pdr"]) for r in data
                            if (r["topology"], r["channels"]) == g]) for g in groups]
        fig, ax = plt.subplots()
        ax.bar(np.arange(len(groups)), pdr, color="#805ad5")
        ax.set_xticks(np.arange(len(groups)), labels)
        ax.set(ylabel="Packet delivery ratio (%)", ylim=(98.5, 100.1),
               title="Matched ns-3 packet simulations at 20 Hz")
        save(fig, "ns3-pdr-20hz-multichannel")

    infra_path = ROOT / "infrastructure-power" / "summary.csv"
    if infra_path.exists():
        data = rows(infra_path)
        labels = [r["scenario"].replace("-", "\n") for r in data]
        times = [float(r["first_server_off_s"] or 21600) / 3600 for r in data]
        fig, ax = plt.subplots()
        ax.bar(np.arange(len(data)), times, color="#2f855a")
        ax.axhline(6, color="#c53030", linestyle=":", label="six-hour horizon")
        ax.set_xticks(np.arange(len(data)), labels, fontsize=7)
        ax.set(ylabel="Time before server power loss (h)", title="Modeled infrastructure backup scenarios")
        ax.legend(); save(fig, "infrastructure-backup")

    rect = ROOT / "rectenna-validation" / "rectenna-curve.csv"
    if rect.exists():
        data = rows(rect)
        dbm = [float(r["input_dbm"]) for r in data]
        dc = [float(r["dc_w"]) for r in data]
        efficiency = [100*float(r["efficiency_available"]) for r in data]
        fig, ax = plt.subplots()
        ax.semilogy(dbm, np.maximum(dc, 1e-18), label="DC output power (W)")
        ax.set(xlabel="Rectenna RF input (dBm)", ylabel="DC output power (W)",
               title="ngspice-calibrated rectenna curve")
        ax2 = ax.twinx(); ax2.plot(dbm, efficiency, color="#c53030", label="efficiency")
        ax2.set_ylabel("RF-to-DC efficiency (%)"); save(fig, "rectenna")

    outage_summary = ROOT / "outage-6h-32j" / "six-hour-outage.json"
    if outage_summary.exists():
        result = json.loads(outage_summary.read_text())["final"]
        classes = result["classes"]
        fig, ax = plt.subplots()
        labels = ["General mean", "General minimum", "ICU mean", "ICU minimum"]
        energy = [classes["general"]["mean_final_battery_j"],
                  classes["general"]["minimum_final_battery_j"],
                  classes["icu"]["mean_final_battery_j"],
                  classes["icu"]["minimum_final_battery_j"]]
        ax.bar(np.arange(4), energy, color=["#146c94", "#63b3d0", "#805ad5", "#b794f4"])
        ax.axhline(0, color="black", linewidth=.7)
        ax.set_xticks(np.arange(4), labels, rotation=15)
        ax.set(ylabel="Remaining battery energy after 6 h (J)",
               title="General versus ICU battery state (seed 701)")
        save(fig, "battery-by-class")

    spectrum_path = ROOT / "spectrum" / "spectrum-study.json"
    if spectrum_path.exists():
        rows_spectrum = json.loads(spectrum_path.read_text())["rows"]
        picked = [r for r in rows_spectrum if r["reuse_channels"] in (3, 4)]
        fig, ax = plt.subplots()
        ax.bar(["3-channel", "4-channel"], [r["spectrum_mhz"] for r in picked],
               color=["#146c94", "#805ad5"])
        ax.set(ylabel="Nominal occupied width (MHz)", title="2.4 GHz reuse width; nominal plan")
        ax.text(.5, .97, "20 MHz/channel; adjacent leakage not measured",
                transform=ax.transAxes, ha="center", va="top", fontsize=8)
        save(fig, "spectrum-reuse")

    link_path = Path("outputs/final-research/energy-analysis/energy-sensitivity-new.json/link-budget.json")
    if link_path.exists():
        budget = json.loads(link_path.read_text())
        bed = budget["per_bed"]
        dc = np.asarray([float(row["dc_power_w"]) for row in bed])
        load = float(budget["configuration"]["consumption_w"])
        fig, ax = plt.subplots()
        ax.bar(["Modeled mean RF-to-DC", "Sensor load"], [dc.mean(), load],
               color=["#146c94", "#c53030"])
        ax.set_yscale("log")
        ax.set(ylabel="Power per bed (W, log scale)",
               title="Modeled harvested DC versus sensor consumption")
        save(fig, "energy-gap")

    fail_path = ROOT / "failure-study-v3" / "both-active-aps.json"
    if fail_path.exists():
        trace = json.loads(fail_path.read_text())["trace"]
        fig, ax = plt.subplots()
        time_s = [float(r["time_s"]) for r in trace]
        ap_count = [len(r["active_aps"]) for r in trace]
        aoi = [float(r["icu_mean_aoi_s"]) for r in trace]
        ax.step(time_s, ap_count, where="post", color="#146c94", label="active ICU APs")
        ax.set(xlabel="Time (s)", ylabel="Active AP count", ylim=(-.1, 3.4),
               title="ICU dual-AP failure and AP-3 failover")
        ax2 = ax.twinx(); ax2.plot(time_s, aoi, color="#c53030", label="ICU mean AoI")
        ax2.set_ylabel("ICU mean AoI (s)"); save(fig, "ap-failover")

    training = ROOT / "training" / "icu-joint-s343" / "metrics.jsonl"
    if training.exists():
        records = [json.loads(line) for line in training.read_text().splitlines() if line.strip()]
        if records:
            update = [int(r.get("update", r.get("episode", i + 1))) for i, r in enumerate(records)]
            fig, axes = plt.subplots(2, 2, figsize=(9, 6))
            axes[0, 0].plot(update, [r["episode_reward"] for r in records], color="#146c94")
            axes[0, 0].set(title="Training reward", ylabel="Reward", xlabel="Update")
            axes[0, 1].plot(update, [r["weighted_aoi_s"] for r in records], color="#c53030")
            axes[0, 1].plot(update, [r["evaluation_aoi_s"] for r in records], color="#805ad5", alpha=.8,
                            label="validation AoI")
            axes[0, 1].set(title="Priority-weighted AoI", ylabel="AoI (s)", xlabel="Update")
            axes[0, 1].legend(fontsize=7)
            axes[1, 0].plot(update, [100*r["pdr"] for r in records], color="#2f855a")
            axes[1, 0].set(title="Training PDR", ylabel="PDR (%)", xlabel="Update")
            axes[1, 1].plot(update, [r["policy_loss"] for r in records], label="actor", color="#146c94")
            axes[1, 1].plot(update, [r["value_loss"] for r in records], label="critic", color="#f08a24")
            axes[1, 1].set(title="PPO losses", ylabel="Loss", xlabel="Update"); axes[1, 1].legend(fontsize=7)
            fig.tight_layout(); save(fig, "mahdrl-training")

    print(f"Figures saved under {OUT}; source histories are read directly from experiment CSV files.")


if __name__ == "__main__":
    main()
