#!/usr/bin/env python3
"""Build every final-study figure from measured JSON/CSV outputs.

Nothing here invents data: each figure is skipped with a printed reason when its
source file is absent. Every figure is written as 300-DPI PNG next to a CSV
of exactly the numbers that were plotted.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/final-research"
FIG = OUT / "figures"
TABLES = OUT / "tables"
COLORS = {"learned": "#1f4e79", "heuristic": "#a33b20", "neutral": "#555555",
          "energy": "#b8860b", "good": "#2e6b34", "bad": "#8b1a1a"}

plt.rcParams.update({
    "figure.dpi": 130, "savefig.dpi": 300, "font.size": 9,
    "axes.grid": True, "grid.alpha": .25, "grid.linewidth": .6,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.titlesize": 10, "axes.labelsize": 9, "legend.fontsize": 8,
    "figure.autolayout": True,
})


def read(path):
    path = Path(path)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text())
    except ValueError as error:
        print(f"skip {path}: {error}")
        return None


def save(figure, name, rows, header):
    FIG.mkdir(parents=True, exist_ok=True)
    figure.savefig(FIG / f"{name}.png", dpi=300, bbox_inches="tight")
    plt.close(figure)
    TABLES.mkdir(parents=True, exist_ok=True)
    with (TABLES / f"{name}.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(rows)
    print(f"wrote {name} ({len(rows)} rows)")


def window(row, key):
    value = row.get(key)
    if isinstance(value, dict):
        return (value.get("mean"), value.get("ci_low"), value.get("ci_high"))
    if value is None:
        return (None, None, None)
    return (value, None, None)


def bar_panel(axis, rows, key, label, scale=1., better="low", reference=None):
    names = [row["controller"] for row in rows]
    values = [window(row, key)[0] for row in rows]
    lows = [window(row, key)[1] for row in rows]
    highs = [window(row, key)[2] for row in rows]
    values = [v * scale if v is not None else 0. for v in values]
    errors = [[max(0., (v - l) * scale) if l is not None else 0. for v, l in zip(values, lows)],
              [max(0., (h - v) * scale) if h is not None else 0. for v, h in zip(values, highs)]]
    colors = [COLORS["learned"] if row["family"] == "learned" else COLORS["heuristic"]
              for row in rows]
    positions = np.arange(len(names))
    axis.bar(positions, values, yerr=errors, color=colors, capsize=2, width=.72,
             error_kw={"linewidth": .8, "ecolor": "#333333"})
    if reference is not None:
        axis.axhline(reference, color=COLORS["neutral"], linestyle="--", linewidth=.9,
                     label=f"target {reference:g}")
    axis.set_xticks(positions)
    axis.set_xticklabels(names, rotation=45, ha="right", fontsize=7)
    axis.set_ylabel(label)
    axis.margins(y=.18)


def figure_controller_comparison(summary, factor):
    rows = summary["rows"]
    order = sorted(rows, key=lambda row: (window(row, "weighted_time_average_aoi_s")[0]
                                          if window(row, "weighted_time_average_aoi_s")[0] is not None
                                          else 1e9))
    figure, axes = plt.subplots(2, 1, figsize=(7.4, 6.8), sharex=True)
    positions = np.arange(len(order))
    colors = [COLORS["learned"] if row["family"] == "learned" else COLORS["heuristic"]
              for row in order]
    for position, row, color in zip(positions, order, colors):
        mean, low, high = window(row, "weighted_time_average_aoi_s")
        if mean is None:
            continue
        axes[0].errorbar(position, mean,
                         yerr=[[mean - low] if low is not None else [0],
                               [high - mean] if high is not None else [0]],
                         fmt="o", color=color, markersize=5, capsize=2, linewidth=.8)
    axes[0].axhline(.5, color=COLORS["neutral"], linestyle="--", linewidth=.9)
    axes[0].set_yscale("log")
    axes[0].set_ylabel("Weighted AoI (s, log scale)")
    axes[0].set_title(f"Controller comparison, scenario C, reuse factor {factor} "
                      "(mean and 95% bootstrap CI, 3 held-out seeds)")
    pdr = [100 * window(row, "final_cohort_pdr")[0] if window(row, "final_cohort_pdr")[0] is not None
           else 0. for row in order]
    low = [100 * window(row, "final_cohort_pdr")[1] if window(row, "final_cohort_pdr")[1] is not None
           else 0. for row in order]
    high = [100 * window(row, "final_cohort_pdr")[2] if window(row, "final_cohort_pdr")[2] is not None
            else 0. for row in order]
    axes[1].bar(positions, pdr, color=colors, width=.72,
                yerr=[[max(0., value - l) for value, l in zip(pdr, low)],
                      [max(0., h - value) for value, h in zip(pdr, high)]],
                error_kw={"linewidth": .8, "ecolor": "#333333"}, capsize=2)
    axes[1].axhline(95, color=COLORS["neutral"], linestyle="--", linewidth=.9)
    axes[1].set_ylabel("Packet delivery ratio (%)")
    axes[1].set_ylim(0, 105)
    axes[1].set_xticks(positions)
    axes[1].set_xticklabels([row["controller"] for row in order], rotation=45, ha="right", fontsize=7)
    save(figure, f"fig-controller-comparison-reuse{factor}",
         [[row["controller"], row["family"],
           *window(row, "weighted_time_average_aoi_s"),
           *window(row, "final_cohort_pdr"),
           *window(row, "deadline_violation_fraction")] for row in order],
         ["controller", "family", "aoi_mean", "aoi_low", "aoi_high", "pdr_mean", "pdr_low",
          "pdr_high", "viol_mean", "viol_low", "viol_high"])


def figure_priority(summary, factor):
    wanted = ["aoi_sparse", "geometry", "previous_curriculum",
              "guided-s321", "guided-s322", "control-s323"]
    rows = [row for row in summary["rows"]
            if row["controller"] in wanted
            and all(window(row, f"{key}_aoi_s")[0] is not None
                    for key in ("critical", "moderate", "normal"))]
    if not rows:
        print("skip priority figure: incomplete priority metrics")
        return
    order = sorted(rows, key=lambda row: window(row, "weighted_time_average_aoi_s")[0])
    figure, axis = plt.subplots(figsize=(7.0, 3.3))
    positions = np.arange(len(order))
    width = .27
    for offset, (key, label, color) in enumerate((("critical", "critical (w=10)", "#8b1a1a"),
                                                 ("moderate", "moderate (w=5)", "#b8860b"),
                                                 ("normal", "normal (w=1)", "#2e6b34"))):
        axis.bar(positions + (offset - 1) * width,
                 [window(row, f"{key}_aoi_s")[0] for row in order], width=width,
                 label=label, color=color)
    axis.set_xticks(positions)
    axis.set_xticklabels([row["controller"] for row in order], rotation=45, ha="right", fontsize=7)
    axis.set_ylabel("Mean AoI per priority class (s)")
    axis.set_title(f"Priority-resolved AoI, scenario C, reuse factor {factor}")
    axis.legend(ncol=3)
    save(figure, f"fig-priority-aoi-reuse{factor}",
         [[row["controller"], *[window(row, f"{key}_aoi_s")[0]
                               for key in ("critical", "moderate", "normal")]] for row in order],
         ["controller", "critical_aoi_s", "moderate_aoi_s", "normal_aoi_s"])


def figure_tradeoff(summary, factor):
    wanted = ["aoi", "aoi_sparse", "geometry", "previous_curriculum",
              "previous_balanced_hybrid", "guided-s321", "guided-s322", "control-s323"]
    rows = [row for row in summary["rows"]
            if row["controller"] in wanted
            and window(row, "weighted_time_average_aoi_s")[0] is not None]
    figure, axis = plt.subplots(figsize=(5.6, 4.2))
    for row in rows:
        aoi, low, high = window(row, "weighted_time_average_aoi_s")
        pdr = window(row, "final_cohort_pdr")[0]
        color = COLORS["learned"] if row["family"] == "learned" else COLORS["heuristic"]
        axis.errorbar(aoi, 100 * pdr, xerr=[[aoi - low] if low is not None else [0],
                                            [high - aoi] if high is not None else [0]],
                      fmt="o", color=color, markersize=4, capsize=2, linewidth=.7)
        axis.annotate(row["controller"], (aoi, 100 * pdr), fontsize=6,
                      xytext=(3, 3), textcoords="offset points")
    axis.axvline(.5, color=COLORS["neutral"], linestyle="--", linewidth=.9)
    axis.axhline(95, color=COLORS["neutral"], linestyle="--", linewidth=.9)
    axis.set_xlabel("Priority-weighted AoI (s), lower is better")
    axis.set_ylabel("Packet delivery ratio (%), higher is better")
    axis.set_title(f"Accuracy/freshness trade-off, reuse factor {factor}")
    save(figure, f"fig-tradeoff-reuse{factor}",
         [[row["controller"], *window(row, "weighted_time_average_aoi_s"),
           *window(row, "final_cohort_pdr")] for row in rows],
         ["controller", "aoi_mean", "aoi_low", "aoi_high", "pdr_mean", "pdr_low", "pdr_high"])


def figure_ablation(ablation_summary):
    if not ablation_summary:
        return
    lookups = {row["label"]: row for row in ablation_summary}

    def grouped(prefix, labels, title, filename, xlabel):
        rows = [(label, lookups[f"{prefix}{label}"]) for label in labels
                if f"{prefix}{label}" in lookups]
        if not rows:
            print(f"skip {filename}: no data")
            return
        figure, axes = plt.subplots(1, 2, figsize=(7.2, 3.1))
        positions = np.arange(len(rows))
        axes[0].bar(positions, [row["aoi_mean"] for _, row in rows], color=COLORS["learned"])
        axes[0].set_ylabel("Weighted AoI (s)")
        axes[1].bar(positions, [100 * row["pdr_mean"] for _, row in rows], color=COLORS["good"])
        axes[1].set_ylabel("PDR (%)")
        for axis in axes:
            axis.set_xticks(positions)
            axis.set_xticklabels([label for label, _ in rows], rotation=30, ha="right", fontsize=8)
            axis.margins(y=.18)
        axes[0].set_title("Weighted AoI")
        axes[1].set_title("Packet delivery")
        figure.suptitle(title, fontsize=10)
        save(figure, filename,
             [[label, row["aoi_mean"], row["aoi_sd"], row["pdr_mean"], row["viol_mean"],
               row["p95_mean"], row["starved_mean"], row["jain_mean"]] for label, row in rows],
             ["case", "aoi_mean", "aoi_sd", "pdr_mean", "viol_mean", "p95_mean",
              "starved_fraction", "jain_delivery"])
        print(f"  {xlabel}")

    grouped("reuse", [f"{factor}-aoi" for factor in (1, 2, 3)],
            "Inter-ward channel reuse factor (policy: AoI scheduling)", "fig-reuse-factor",
            "reuse 1..3")
    grouped("objective-", ["meanlog", "minimax", "sum", "success"],
            "Passive RIS codebook selection objective, reuse 3", "fig-code-objective", "objectives")
    grouped("codebook-", ["targeted", "greedy"],
            "Codebook construction, reuse 3", "fig-codebook-mode", "codebook modes")
    grouped("attempts-", ["1", "2", "4", "8", "16"],
            "Intra-interval attempt cap, reuse 1, demand-capped AoI scheduling",
            "fig-attempt-cap", "attempt caps")
    grouped("minrate-", ["250", "1000", "4200", "6000"],
            "Per-patient minimum rate, reuse 3", "fig-min-rate", "minimum rates")


def figure_reuse_series(ablation):
    if not ablation:
        return
    policies = ["aoi", "aoi_sparse", "edf", "random", "static_priority"]
    lookups = {}
    for row in ablation:
        for factor in (1, 2, 3):
            if row["label"] == f"reuse{factor}-{row['policy']}":
                lookups.setdefault(row["policy"], {})[factor] = row
    series = [(policy, factor, lookups[policy][factor])
              for policy in policies for factor in (1, 2, 3)
              if policy in lookups and factor in lookups[policy]]
    if not series:
        print("skip reuse series")
        return
    figure, axes = plt.subplots(1, 2, figsize=(7.2, 3.2))
    for policy in policies:
        if policy not in lookups:
            continue
        factors = sorted(lookups[policy])
        axes[0].plot(factors, [lookups[policy][f]["weighted_time_average_aoi_s"] for f in factors],
                     marker="o", linewidth=1.2, label=policy)
        axes[1].plot(factors, [100 * lookups[policy][f]["final_cohort_pdr"] for f in factors],
                     marker="o", linewidth=1.2, label=policy)
    axes[0].set_yscale("log")
    axes[0].set_ylabel("Weighted AoI (s, log scale)")
    axes[1].set_ylabel("PDR (%)")
    for axis in axes:
        axis.set_xlabel("Inter-ward reuse factor")
        axis.set_xticks([1, 2, 3])
    axes[1].legend(ncol=2, fontsize=7)
    figure.suptitle("Scheduling matters only when wards share one channel", fontsize=10)
    save(figure, "fig-reuse-scheduler-interaction",
         [[row["label"], row["policy"], row["reuse_channels"], row["seed"],
           row["weighted_time_average_aoi_s"], row["final_cohort_pdr"],
           row["deadline_violation_fraction"]] for _, _, row in series],
         ["label", "policy", "reuse_channels", "seed", "aoi_s", "pdr", "violations"])


def figure_energy(energy, sensitivity):
    if not energy:
        print("skip energy figure: link-budget.json missing")
        return
    rows = sensitivity or []
    per_bed = energy.get("per_bed", [])
    figure, axes = plt.subplots(1, 2, figsize=(7.2, 3.2))
    if per_bed:
        rf = [row["rf_power_w_at_eirp"] for row in per_bed]
        dc = [max(row["dc_power_w"], 1e-30) for row in per_bed]
        axes[0].scatter(rf, dc, s=14, color=COLORS["energy"])
        axes[0].set_xscale("log")
        axes[0].set_yscale("log")
        axes[0].set_xlabel("Received RF power at the rectenna (W)")
        axes[0].set_ylabel("Rectified DC power (W)")
        axes[0].set_title("Per-bed harvesting at the configured charger EIRP")
    scale = [row for row in rows if row["case"].startswith("eirp_")]
    if scale:
        eirp = [row["eirp_w"] for row in scale]
        stored = [max(row["stored_j_per_interval"], 1e-30) for row in scale]
        need = float(energy["configuration"]["consumption_j_per_interval"])
        axes[1].loglog(eirp, stored, marker="o", color=COLORS["energy"],
                       label="stored energy per interval")
        axes[1].axhline(need, color=COLORS["bad"], linestyle="--",
                        label="sensor consumption per interval")
        required = float(energy["configuration"]["required_eirp_w"])
        axes[1].axvline(required, color=COLORS["neutral"], linestyle=":",
                        label=f"neutrality EIRP {required:.1e} W")
        axes[1].set_xlabel("Charger EIRP (W)")
        axes[1].set_ylabel("Energy per 0.25 s interval (J)")
        axes[1].set_title("Harvesting gap is orders of magnitude")
        axes[1].legend(fontsize=6, loc="lower right")
    save(figure, "fig-energy-feasibility",
         [["link", row["ward"], row["bed"], row["distance_charger_ris_m"],
           row["distance_ris_rectenna_m"], row["gain_per_w"], row["rf_power_w_at_eirp"],
           row["rf_power_dbm"], row["dc_power_w"]] for row in per_bed],
         ["source", "ward", "bed", "d_charger_ris_m", "d_ris_rectenna_m", "gain_per_w",
          "rf_power_w", "rf_power_dbm", "dc_power_w"])


def figure_energy_sensitivity(rows):
    if not rows:
        return
    figure, axis = plt.subplots(figsize=(7.2, 3.6))
    labels = [row["case"] for row in rows]
    values = [row["net_j_per_interval"] for row in rows]
    colors = [COLORS["good"] if row["neutral"] else COLORS["bad"] for row in rows]
    axis.barh(np.arange(len(rows)), values, color=colors, height=.72)
    axis.set_yticks(np.arange(len(rows)))
    axis.set_yticklabels(labels, fontsize=6)
    axis.axvline(0, color="#333333", linewidth=.8)
    axis.set_xlabel("Net energy per patient per interval (J), positive = energy neutral")
    axis.set_title("Energy sensitivity: no combination reaches neutrality with the calibrated rectenna")
    save(figure, "fig-energy-sensitivity",
         [[row["case"], row["eirp_w"], row["rf_power_w"], row["dc_power_w"],
           row["stored_j_per_interval"], row["consumed_j_per_interval"],
           row["net_j_per_interval"], row["neutral"]] for row in rows],
         ["case", "eirp_w", "rf_power_w", "dc_power_w", "stored_j", "consumed_j", "net_j",
          "neutral"])


def figure_rectenna(rectenna):
    if not rectenna:
        print("skip rectenna figure: rectenna-validation.json missing")
        return
    path = OUT / "rectenna/rectenna-curve.csv"
    if not path.is_file():
        return
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    dbm = np.asarray([float(row["input_dbm"]) for row in rows])
    dc = np.asarray([float(row["dc_w"]) for row in rows])
    eta = 100 * np.asarray([float(row["efficiency_available"]) for row in rows])
    figure, axis = plt.subplots(figsize=(5.6, 3.6))
    axis.semilogy(dbm, np.maximum(dc, 1e-24), marker="o", markersize=3,
                  color=COLORS["energy"], label="rectified DC power")
    axis2 = axis.twinx()
    axis2.plot(dbm, eta, marker="s", markersize=3, color=COLORS["learned"],
               label="RF-to-DC efficiency")
    axis.axvspan(-75, -45, color="#cccccc", alpha=.35)
    axis.text(-74, 1e-21, "received power at the\nconfigured 1 W EIRP", fontsize=6)
    axis.set_xlabel("Rectenna input power (dBm, 5.8 GHz)")
    axis.set_ylabel("Rectified DC power (W)")
    axis2.set_ylabel("Efficiency (%)")
    axis2.grid(False)
    axis.set_title("Calibrated rectenna: sensitivity threshold dominates at nW input")
    save(figure, "fig-rectenna-curve",
         [[row["input_dbm"], row["available_w"], row["dc_w"], row["efficiency_available"],
           row["output_v"]] for row in rows],
         ["input_dbm", "available_w", "dc_w", "efficiency_available", "output_v"])


def figure_training(training_root):
    arms = {}
    for path in sorted(Path(training_root).glob("*/metrics.jsonl")):
        series = []
        for line in path.read_text().splitlines():
            try:
                series.append(json.loads(line))
            except ValueError:
                continue
        if series:
            arms[path.parent.name] = series
    if not arms:
        print("skip training figure: no metrics.jsonl")
        return
    figure, axes = plt.subplots(2, 2, figsize=(7.2, 5.2))
    panels = (("evaluation_aoi_s", "Fixed-seed validation AoI (s)", axes[0, 0]),
              ("pdr", "Training-episode PDR", axes[0, 1]),
              ("mean_harvested_j", "Harvested energy (J/patient/interval)", axes[1, 0]),
              ("battery_depletion_rate", "Battery-depletion fraction", axes[1, 1]))
    rows = []
    for name, series in arms.items():
        updates = [row["update"] for row in series]
        for key, label, axis in panels:
            values = [row.get(key) for row in series]
            if any(value is None for value in values):
                continue
            axis.plot(updates, values, linewidth=1.1, label=name)
            axis.set_xlabel("PPO update")
            axis.set_ylabel(label)
        rows += [[name, row["update"], row.get("evaluation_aoi_s"), row.get("pdr"),
                  row.get("weighted_aoi_s"), row.get("mean_harvested_j"),
                  row.get("battery_depletion_rate"), row.get("entropy")]
                 for row in series]
    for key, label, axis in panels:
        if key == "mean_harvested_j":
            axis.set_yscale("log")
    axes[1, 1].legend(fontsize=7)
    figure.suptitle("Final training campaign (real metrics.jsonl telemetry)", fontsize=10)
    axes[1, 1].set_xlabel("PPO update")
    save(figure, "fig-training-curves", rows,
         ["arm", "update", "evaluation_aoi_s", "pdr", "weighted_aoi_s", "mean_harvested_j",
          "battery_depletion_rate", "entropy"])


def figure_traces(trace_dir):
    traces = {}
    for path in sorted(Path(trace_dir).glob("*.json")):
        payload = read(path)
        if payload:
            traces[payload["policy"] + ":" + payload.get("controller", path.stem)] = payload
    if not traces:
        print("skip trace figure: no traces")
        return
    figure, axes = plt.subplots(2, 1, figsize=(7.2, 4.8), sharex=True)
    rows = []
    for name, payload in traces.items():
        frames = payload["frames"]
        time = [frame["time_s"] for frame in frames]
        aoi = [frame["weighted_aoi_s"] for frame in frames]
        pdr = [100 * frame["pdr"] for frame in frames]
        label = payload.get("controller") or payload.get("policy") or name
        axes[0].plot(time, aoi, linewidth=.9, label=label)
        axes[1].plot(time, pdr, linewidth=.9, label=label)
        rows += [[label, frame["time_s"], frame["weighted_aoi_s"], frame["pdr"],
                  frame["deadline_violations"]] for frame in frames]
    axes[0].set_ylabel("Weighted AoI (s)")
    axes[1].set_ylabel("PDR (%)")
    axes[1].set_xlabel("Simulated time (s)")
    axes[0].legend(fontsize=7)
    axes[0].set_title("Interval-level traces, scenario C, seed 801")
    save(figure, "fig-aoi-traces", rows, ["controller", "time_s", "weighted_aoi_s", "pdr",
                                          "deadline_violations"])


def figure_scenarios(summary):
    if not summary:
        print("skip scenario heatmap")
        return
    order = ["D", "E", "F", "G", "H", "J", "heavy", "I"]
    names = sorted(summary, key=lambda name: (order.index(name) if name in order else len(order)))
    controllers = [row["controller"] for row in summary[names[0]]]
    matrix = np.full((len(controllers), len(names)), np.nan)
    rows = []
    for column, name in enumerate(names):
        lookup = {row["controller"]: row for row in summary[name]}
        for row_index, controller in enumerate(controllers):
            row = lookup.get(controller)
            if row is None:
                continue
            aoi = window(row, "weighted_time_average_aoi_s")[0]
            matrix[row_index, column] = aoi
            rows.append([controller, name, aoi, window(row, "final_cohort_pdr")[0],
                         window(row, "deadline_violation_fraction")[0],
                         window(row, "starved_fraction")[0]])
    figure, axis = plt.subplots(figsize=(7.2, .42 * len(controllers) + 1.4))
    finite = matrix[np.isfinite(matrix)]
    norm = (matplotlib.colors.LogNorm(vmin=max(.05, float(finite.min()) * .8),
                                      vmax=float(finite.max()) * 1.2)
            if len(finite) else None)
    image = axis.imshow(matrix, aspect="auto", cmap="YlOrRd", norm=norm)
    axis.set_xticks(range(len(names)))
    axis.set_xticklabels(names)
    axis.set_yticks(range(len(controllers)))
    axis.set_yticklabels(controllers, fontsize=7)
    for row in range(matrix.shape[0]):
        for column in range(matrix.shape[1]):
            if math.isfinite(matrix[row, column]):
                axis.text(column, row, f"{matrix[row, column]:.2f}", ha="center",
                          va="center", fontsize=6)
    figure.colorbar(image, label="Weighted AoI (s)")
    axis.set_title("Weighted AoI across hospital scenarios (deployment reuse)")
    axis.grid(False)
    save(figure, "fig-scenario-heatmap", rows,
         ["controller", "scenario", "aoi_s", "pdr", "violations", "starved_fraction"])


def figure_sampling(payload):
    """Sampling workload: freshness, delivery and the price paid in samples."""
    rows = payload["dev"]["rows"]
    if not rows:
        return
    keep = [row for row in rows if row["aoi_s"] is not None]
    if not keep:
        print("skip sampling figure: no AoI values")
        return
    cases = list(dict.fromkeys(row["case"] for row in keep))
    policies = list(dict.fromkeys(row["policy"] for row in keep))
    palette = ["#1f4e79", "#a33b20", "#2e6b34", "#b8860b"]

    figure, axes = plt.subplots(1, 2, figsize=(10.5, 3.9))
    width = .8 / max(1, len(policies))
    positions = np.arange(len(cases))
    for index, policy in enumerate(policies):
        subset = {row["case"]: row for row in keep if row["policy"] == policy}
        values = [subset.get(case, {}).get("aoi_s", 0.) or 0. for case in cases]
        errors = [subset.get(case, {}).get("aoi_sd", 0.) or 0. for case in cases]
        axes[0].bar(positions + (index - (len(policies) - 1) / 2) * width, values, width,
                    yerr=errors, capsize=2, color=palette[index % len(palette)],
                    label=policy, error_kw={"linewidth": .7, "ecolor": "#333333"})
    axes[0].axhline(.4, color=COLORS["neutral"], linestyle="--", linewidth=.9, label="0.4 s target")
    axes[0].set_xticks(positions)
    axes[0].set_xticklabels(cases, rotation=35, ha="right", fontsize=7)
    axes[0].set_ylabel("weighted time-average AoI (s)")
    axes[0].set_title("Freshness per sampling workload (dev seeds 701-706)")
    axes[0].legend(fontsize=7)

    for index, policy in enumerate(policies):
        subset = [row for row in keep if row["policy"] == policy]
        axes[1].scatter([row["samples_per_patient_interval"] for row in subset],
                        [row["aoi_s"] for row in subset], s=26,
                        color=palette[index % len(palette)], label=policy, alpha=.85)
    for row in keep:
        if row["policy"] == policies[0]:
            axes[1].annotate(f"{row['pdr'] * 100:.1f}%", (row["samples_per_patient_interval"],
                                                          row["aoi_s"]),
                             textcoords="offset points", xytext=(4, -6), fontsize=6,
                             color="#333333")
    axes[1].axhline(.4, color=COLORS["neutral"], linestyle="--", linewidth=.9)
    axes[1].set_xlabel("samples per patient per interval")
    axes[1].set_ylabel("weighted time-average AoI (s)")
    axes[1].set_title("Freshness bought with sampling rate (labels: PDR)")
    axes[1].legend(fontsize=7)
    plotted = [[row["case"], row["policy"], row["aoi_s"], row["aoi_sd"], row["pdr"],
                row["samples_per_patient_interval"], row["mean_delivery_delay_s"],
                row["discard_fraction"], row["mean_net_battery_j"],
                row["energy_per_delivered_packet_j"], row["battery_lifetime_h"]]
               for row in keep]
    save(figure, "sampling-workloads", plotted,
         ["case", "policy", "aoi_s", "aoi_sd", "pdr", "samples_per_patient_interval",
          "mean_delivery_delay_s", "discard_fraction", "mean_net_battery_j",
          "energy_per_delivered_packet_j", "battery_lifetime_h"])


def figure_placement(payload):
    """Placement study: harvested DC power and the distance to break-even."""
    rows = payload.get("rows") or []
    if not rows:
        print("skip placement figure: no rows")
        return
    rows = sorted(rows, key=lambda row: row["mean_dc_w"])
    names = [row["case"] for row in rows]
    dc = np.asarray([row["mean_dc_w"] for row in rows])
    ratio = np.asarray([row["harvest_to_consumption_ratio"] for row in rows])

    figure, axes = plt.subplots(1, 2, figsize=(10.5, 3.9))
    axes[0].barh(np.arange(len(rows)), dc, color=COLORS["energy"])
    axes[0].set_xscale("log")
    axes[0].set_yticks(np.arange(len(rows)))
    axes[0].set_yticklabels(names, fontsize=7)
    axes[0].set_xlabel("mean rectified DC power per rectenna (W, log scale)")
    axes[0].set_title("Harvested DC power by placement (4 W EIRP ceiling)")
    for index, value in enumerate(dc):
        axes[0].text(value * 1.25, index, f"{value:.1e} W", va="center", fontsize=6)

    axes[1].barh(np.arange(len(rows)), ratio, color=COLORS["bad"])
    axes[1].set_xscale("log")
    axes[1].axvline(1., color=COLORS["neutral"], linestyle="--", linewidth=.9,
                    label="energy neutral")
    axes[1].set_yticks(np.arange(len(rows)))
    axes[1].set_yticklabels(names, fontsize=7)
    axes[1].set_xlabel("harvested / consumed energy (log scale)")
    axes[1].set_title(f"Shortfall: best case still needs {payload['best_required_eirp_w']:.2e} W EIRP")
    axes[1].legend(fontsize=7)
    plotted = [[row["case"], "x".join(f"{v:g}" for v in row["ward_size_m"]), row["elements"],
                row["eirp_w"], row["mean_rf_w"], row["mean_dc_w"],
                row["harvest_to_consumption_ratio"], row["sustainable_samples_per_s"],
                row["required_eirp_w"]] for row in rows]
    save(figure, "placement-study", plotted,
         ["case", "ward_size", "elements", "eirp_w", "mean_rf_w", "mean_dc_w",
          "harvest_to_consumption_ratio", "sustainable_samples_per_s", "required_eirp_w"])


def figure_tail(payload):
    """Individual-stream tail, association/reuse and the energy Pareto."""
    policy = [row for row in payload.get("policy", {}).get("rows", [])
              if row["aoi_s"] is not None]
    energy = [row for row in payload.get("energy", {}).get("rows", [])
              if row["aoi_s"] is not None]
    if not policy:
        print("skip tail figure: no policy rows")
        return
    figure, axes = plt.subplots(1, 2, figsize=(10.5, 3.9))
    names = [row["policy"] for row in policy]
    positions = np.arange(len(names))
    width = .38
    axes[0].bar(positions - width / 2, [row["aoi_s"] for row in policy], width,
                color=COLORS["learned"], label="weighted AoI")
    axes[0].bar(positions + width / 2, [row["worst_patient_mean_aoi_s"] for row in policy],
                width, color=COLORS["bad"], label="worst patient (mean)")
    axes[0].axhline(.4, color=COLORS["neutral"], linestyle="--", linewidth=.9,
                    label="0.4 s weighted target")
    axes[0].axhline(.5, color=COLORS["energy"], linestyle=":", linewidth=.9,
                    label="0.5 s individual target")
    axes[0].set_xticks(positions)
    axes[0].set_xticklabels(names, rotation=20, ha="right", fontsize=8)
    axes[0].set_ylabel("AoI (s)")
    axes[0].set_title("Scheduler tail on independent seeds 1001-1003")
    axes[0].legend(fontsize=7)

    if energy:
        scales = [row["case"].replace("scale-", "") for row in energy]
        axes[1].plot([float(value) for value in scales], [row["aoi_s"] for row in energy],
                     marker="o", color=COLORS["learned"], label="weighted AoI")
        axes[1].set_xlabel("global sampling-interval multiplier")
        axes[1].set_ylabel("weighted AoI (s)", color=COLORS["learned"])
        axes[1].tick_params(axis="y", labelcolor=COLORS["learned"])
        twin = axes[1].twinx()
        twin.plot([float(value) for value in scales],
                  [row["battery_lifetime_h"] or 0. for row in energy], marker="s",
                  color=COLORS["energy"], label="battery lifetime")
        twin.set_ylabel("battery lifetime (h)", color=COLORS["energy"])
        twin.tick_params(axis="y", labelcolor=COLORS["energy"])
        twin.grid(False)
        axes[1].set_title("Freshness versus battery lifetime")
        lines = [axes[1].lines[0], twin.lines[0]]
        axes[1].legend(lines, [line.get_label() for line in lines], fontsize=7)
    plotted = [[row["case"], row["policy"], row["aoi_s"], row["aoi_sd"],
                row["worst_patient_mean_aoi_s"], row["p95_patient_mean_aoi_s"],
                row["fraction_patients_lt_500ms"], row["pdr"],
                row["samples_per_patient_interval"], row["battery_lifetime_h"]]
               for row in policy]
    save(figure, "tail-and-energy", plotted,
         ["case", "policy", "aoi_s", "aoi_sd", "worst_patient_mean_aoi_s",
          "p95_patient_mean_aoi_s", "fraction_lt_500ms", "pdr",
          "samples_per_patient_interval", "battery_lifetime_h"])


def figure_sensor(payload):
    """Battery life and required harvested power for sensor architectures."""
    rows = payload.get("rows") or []
    if not rows:
        print("skip sensor figure: no rows")
        return
    rows = sorted(rows, key=lambda row: row["battery_lifetime_h"] or 0.)
    names = [row["case"] for row in rows]
    figure, axes = plt.subplots(1, 2, figsize=(10.5, 3.9))
    axes[0].barh(np.arange(len(rows)), [row["battery_lifetime_h"] or 0. for row in rows],
                 color=COLORS["energy"])
    axes[0].set_yticks(np.arange(len(rows)))
    axes[0].set_yticklabels(names, fontsize=7)
    axes[0].set_xlabel("battery lifetime at 5 J (h)")
    axes[0].set_title("Freshness-preserving battery life by sensor architecture")
    for index, row in enumerate(rows):
        axes[0].text(row["battery_lifetime_h"] or 0., index,
                     f" {row['battery_lifetime_h']:.2f} h", va="center", fontsize=6)
    axes[1].barh(np.arange(len(rows)), [row["required_harvest_w"] for row in rows],
                 color=COLORS["bad"])
    axes[1].set_xscale("log")
    axes[1].axvline(2.53e-9, color=COLORS["neutral"], linestyle="--", linewidth=.9,
                    label="best measured harvested power (2.5 nW)")
    axes[1].set_yticks(np.arange(len(rows)))
    axes[1].set_yticklabels(names, fontsize=7)
    axes[1].set_xlabel("harvested power for break-even (W, log scale)")
    axes[1].set_title("Shortfall is unchanged by the sensor architecture")
    axes[1].legend(fontsize=7)
    plotted = [[row["case"], row["aoi_s"], row["pdr"], row["battery_lifetime_h"],
                row["required_harvest_w"], row["idle_j_per_interval"],
                row["sensing_j_per_interval"], row["transmission_j_per_interval"]]
               for row in rows]
    save(figure, "sensor-architectures", plotted,
         ["case", "aoi_s", "pdr", "battery_lifetime_h", "required_harvest_w",
          "idle_j_per_interval", "sensing_j_per_interval", "transmission_j_per_interval"])


def figure_joint(payload):
    """Joint-control campaign: training curves and the held-out comparison."""
    root = OUT / "training-joint"
    curves = {}
    for name in ("joint-s331", "control-s332"):
        path = root / name / "metrics.jsonl"
        if not path.is_file():
            continue
        updates, values = [], []
        with path.open() as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                updates.append(row["update"])
                values.append(row.get("evaluation_aoi_s"))
        curves[name] = (updates, values)
    if not curves:
        print("skip joint figure: no training telemetry")
        return
    rows = payload.get("rows") or []
    if not rows:
        return
    figure, axes = plt.subplots(1, 2, figsize=(10.5, 3.9))
    for name, (updates, values) in curves.items():
        axes[0].plot(updates, values, linewidth=1.1, label=name)
    axes[0].set_xlabel("PPO update")
    axes[0].set_ylabel("validation weighted AoI (s)")
    axes[0].set_title("Joint-control campaign, validation episode")
    axes[0].legend(fontsize=7)

    labels = [row["arm"].replace("-s3", "-s3\n") for row in rows]
    positions = np.arange(len(rows))
    axes[1].bar(positions - .2, [row["aoi_s"] for row in rows], .4,
                color=COLORS["learned"], label="weighted AoI")
    axes[1].bar(positions + .2, [row["worst_patient_mean_aoi_s"] for row in rows], .4,
                color=COLORS["bad"], label="worst patient (mean)")
    axes[1].axhline(.4, color=COLORS["neutral"], linestyle="--", linewidth=.9)
    axes[1].axhline(.5, color=COLORS["energy"], linestyle=":", linewidth=.9)
    axes[1].set_xticks(positions)
    axes[1].set_xticklabels(labels, rotation=25, ha="right", fontsize=6.5)
    axes[1].set_ylabel("AoI (s)")
    axes[1].set_title("Independent seeds 1001-1003")
    axes[1].legend(fontsize=7)
    plotted = [[row["arm"], row["aoi_s"], row["aoi_sd"], row["worst_patient_mean_aoi_s"],
                row["pdr"], row["samples_per_patient_interval"], row["mean_sampling_scale"],
                row["association_sinr_fraction"]] for row in rows]
    save(figure, "joint-control", plotted,
         ["arm", "aoi_s", "aoi_sd", "worst_patient_mean_aoi_s", "pdr",
          "samples_per_patient_interval", "mean_sampling_scale", "association_sinr_fraction"])


def main():
    global OUT, FIG, TABLES
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    OUT = args.output
    FIG = OUT / "figures"
    TABLES = OUT / "tables"

    for factor in (1, 3):
        path = OUT / f"evaluation/summary-reuse{factor}.json"
        if not path.is_file():
            path = OUT / f"evaluation/summary-reuse{factor}-partial.json"
            if path.is_file():
                print(f"warning: using partial summary for reuse {factor}: {path.name}")
        summary = read(path)
        if not summary:
            print(f"skip evaluation figures for reuse {factor}")
            continue
        figure_controller_comparison(summary, factor)
        figure_priority(summary, factor)
        figure_tradeoff(summary, factor)

    ablation = read(OUT / "ablation/ablation-C.json")
    ablation_summary = read(OUT / "ablation/ablation-summary-C.json")
    figure_ablation(ablation_summary)
    figure_reuse_series(ablation)

    energy = read(OUT / "energy-analysis/link-budget.json")
    balance = read(OUT / "energy-analysis/simulated-balance.json")
    sensitivity = []
    path = OUT / "energy-analysis/sensitivity.csv"
    if path.is_file():
        with path.open() as stream:
            sensitivity = list(csv.DictReader(stream))
        for row in sensitivity:
            for key in ("eirp_w", "rf_power_w", "rf_power_dbm", "dc_power_w",
                        "stored_j_per_interval", "consumed_j_per_interval", "net_j_per_interval"):
                row[key] = float(row[key])
            row["neutral"] = row["neutral"] == "True"
    figure_energy(energy, sensitivity)
    figure_energy_sensitivity(sensitivity)

    rectenna = read(OUT / "rectenna/rectenna-validation.json")
    figure_rectenna(rectenna)
    figure_training(OUT / "training")
    figure_traces(OUT / "evaluation/traces")
    figure_scenarios(read(OUT / "evaluation/scenario-summary.json"))
    figure_sampling(read(OUT / "sampling/sampling-matrix.json"))
    figure_placement(read(OUT / "placement/placement-study.json"))
    figure_tail(read(OUT / "tail/tail-study.json"))
    figure_sensor(read(OUT / "sensor/sensor-study.json"))
    figure_joint(read(OUT / "training-joint/summary.json"))


if __name__ == "__main__":
    main()
