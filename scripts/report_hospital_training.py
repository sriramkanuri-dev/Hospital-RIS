"""Summarize the completed 100-update comparison from its actual saved outputs."""
import json
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1]
directory = root / "outputs" / "final-research" / "historical" / "hospital-balanced-100"
history = [json.loads(line) for line in (directory / "metrics.jsonl").read_text().splitlines()]
run = [m for m in history if m["update"] > 3]
best = min(history, key=lambda m: m["evaluation_aoi_s"])
figure, axes = plt.subplots(2, 1, figsize=(8, 6), constrained_layout=True)
for ax, key, title in zip(axes, ["evaluation_aoi_s", "pdr"], ["Greedy validation · weighted AoI (s)", "Exploratory training · packet delivery ratio"]):
    ax.plot([m["update"] for m in history], [m[key] for m in history], color="#087d79")
    ax.set(xlabel="Completed update", ylabel=title)
    ax.grid(alpha=.2)
figure.savefig(directory / "training.png", dpi=300)
plt.close(figure)

report = [
    "# BALANCED hospital training through update 100", "",
    "Resumed update 3 on the 100-bed topology. Results below use CPU PyTorch and six Torch threads.", "",
    f"The 97 additional updates averaged {mean(m['steps_per_second'] for m in run):.2f} training steps/s "
    f"and peaked at {max(m['peak_rss_mib'] for m in run):.1f} MiB RSS. "
    f"Elapsed training time including evaluation was {run[-1]['elapsed_s'] - history[2]['elapsed_s']:.1f} seconds. ETA is zero.", "",
    f"Fixed-seed evaluation AoI averaged {mean(m['evaluation_aoi_s'] for m in run[:10]):.3f} s over the first ten resumed updates "
    f"and {mean(m['evaluation_aoi_s'] for m in run[-10:]):.3f} s over the last ten. "
    f"The minimum was {best['evaluation_aoi_s']:.3f} s at update {best['update']}. "
    "Each validation episode spans only eight simulated seconds. A flat curve on this episode cannot establish convergence.", "",
    "![Training and validation curves](outputs/final-research/historical/hospital-balanced-100/training.png)", "",
    "## Held-out evaluation", "",
    "Seed means for 801, 802 and 803, each with 96 intervals (24 simulated seconds), 10 wards and 100 beds. "
    "Geometry selects one common code per ward by mean log best-AP gain. The hybrid changes only the learned RIS code at inference. "
    "Each baseline uses the same synthetic priority transitions and energy model.", "",
    "| Controller | Weighted mean AoI (s) | Delivery | Deadline violations | Stored J / patient interval | Net battery J / patient interval |",
    "| --- | ---: | ---: | ---: | ---: |",
]
for name in ("baselines", "best", "latest"):
    records = json.loads((directory / (name + ".json")).read_text())
    for policy in sorted({r["policy"] for r in records}):
        subset = [r for r in records if r["policy"] == policy]
        avg = lambda key: mean(r[key] for r in subset)
        label = policy if name == "baselines" else f"{policy} · {name}"
        report.append(f"| {label} | {avg('weighted_time_average_aoi_s'):.3f} | {avg('final_cohort_pdr'):.2%} | "
                      f"{avg('deadline_violation_fraction'):.2%} | {avg('mean_stored_j'):.2e} | {avg('mean_net_battery_j'):.2e} |")
report += ["", "Historical results and checkpoints are preserved. Updated checkpoints, raw per-seed evaluation rows and the training log are in "
           "[the run directory](outputs/final-research/historical/hospital-balanced-100)."]
(root / "DEVELOPMENT_PROGRESS.md").write_text("\n".join(report) + "\n")
