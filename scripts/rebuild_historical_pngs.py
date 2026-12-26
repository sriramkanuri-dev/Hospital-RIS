#!/usr/bin/env python3
"""Rebuild two retained historical figures from their recorded metrics."""
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/final-research/historical"
plt.rcParams.update({"font.size": 9, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True,
                     "grid.alpha": .25, "savefig.dpi": 300})


def main():
    records = json.loads((OUT / "hospital-v2-validation/comparison-seeds-801-803.json").read_text())
    policies = sorted({r["policy"] for r in records})
    rows = []
    for name in policies:
        group = [r for r in records if r["policy"] == name]
        rows.append({"policy": name, "n": len(group),
                     "weighted_aoi_mean_s": float(np.mean([r["weighted_time_average_aoi_s"] for r in group])),
                     "weighted_aoi_sd_s": float(np.std([r["weighted_time_average_aoi_s"] for r in group], ddof=1)),
                     "pdr_mean": float(np.mean([r["final_cohort_pdr"] for r in group])),
                     "deadline_violation_mean": float(np.mean([r["deadline_violation_fraction"] for r in group]))})
    fig, axes = plt.subplots(2, 1, figsize=(7.5, 5.5), constrained_layout=True)
    x = np.arange(len(rows)); names = [r["policy"] for r in rows]
    axes[0].bar(x, [100*r["pdr_mean"] for r in rows], color="#356d9a")
    axes[0].set_ylabel("Final-cohort PDR (%)"); axes[0].set_ylim(0, 105)
    axes[1].bar(x, [r["weighted_aoi_mean_s"] for r in rows], color="#a65332")
    axes[1].set_ylabel("Priority-weighted time-average AoI (s)")
    for ax in axes:
        ax.set_xticks(x, names, rotation=25, ha="right")
        ax.set_xlabel("Controller")
    path = OUT / "hospital-v2-validation/policy-aoi-comparison.png"
    fig.savefig(path, dpi=300, bbox_inches="tight"); plt.close(fig)
    with (OUT / "hospital-v2-validation/policy-aoi-comparison.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(path)


if __name__ == "__main__":
    main()
