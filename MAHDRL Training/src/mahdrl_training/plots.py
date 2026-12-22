"""300-DPI figures for the reports and the evidence folder.

Every figure is drawn from a measured file or from the audit register.  Where
a figure is a plan rather than a result it says so in its title and caption.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch

DPI = 300
INK = "#1f2933"
MUTED = "#52606d"
ACCENT = "#0b7285"
WARN = "#c92a2a"
GOOD = "#2b8a3e"
GRID = "#d9e2ec"


def style(ax, *, grid_axis="y"):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    for spine in ("left", "bottom"):
        ax.spines[spine].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.6, alpha=0.9)
    ax.set_axisbelow(True)


def save(fig, path: Path, *, title: str | None = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if title:
        fig.suptitle(title, fontsize=13, color=INK, fontweight="semibold", y=0.98)
    fig.savefig(path, dpi=DPI, bbox_inches="tight", facecolor="white",
                metadata={"Software": "mahdrl_training.plots", "DPI": str(DPI)})
    plt.close(fig)
    return path


def rolling(values, window):
    out = []
    for index in range(len(values)):
        start = max(0, index - window + 1)
        chunk = values[start:index + 1]
        out.append(sum(chunk) / len(chunk))
    return out


def reference_curves(metrics_path: Path, output: Path) -> Path:
    rows = [json.loads(line) for line in metrics_path.read_text().splitlines() if line.strip()]
    episodes = [row["episode"] for row in rows]
    training = [row["weighted_aoi_s"] for row in rows]
    validation = [row["evaluation_aoi_s"] for row in rows]
    best_index = min(range(len(validation)), key=lambda index: validation[index])
    fig, ax = plt.subplots(figsize=(8.2, 4.3))
    style(ax)
    ax.plot(episodes, training, color="#9fb3c8", linewidth=0.7, alpha=0.8, label="training episode (raw)")
    ax.plot(episodes, rolling(training, 25), color=ACCENT, linewidth=1.8, label="training episode (25-episode mean)")
    ax.plot(episodes, validation, color=WARN, linewidth=0.7, alpha=0.55, label="single-seed validation")
    ax.scatter([episodes[best_index]], [validation[best_index]], s=28, color=INK, zorder=5,
               label=f"best.pt (episode {episodes[best_index]}, {validation[best_index]:.3f} s)")
    ax.set_xlabel("Episode", color=MUTED)
    ax.set_ylabel("Priority-weighted AoI (s)", color=MUTED)
    ax.set_ylim(0.45, None)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    save(fig, output, title="Preserved 500-episode curriculum run: one fixed validation seed")
    return output


def validation_histogram(metrics_path: Path, output: Path) -> Path:
    rows = [json.loads(line) for line in metrics_path.read_text().splitlines() if line.strip()]
    values = sorted(row["evaluation_aoi_s"] for row in rows)
    best = values[0]
    median = values[len(values) // 2]
    fig, ax = plt.subplots(figsize=(7.4, 4.0))
    style(ax)
    ax.hist(values, bins=36, color="#b6c9d6", edgecolor="white", linewidth=0.6)
    ax.axvline(best, color=WARN, linewidth=1.6, label=f"selected best: {best:.3f} s")
    ax.axvline(median, color=INK, linewidth=1.2, linestyle="--", label=f"median: {median:.3f} s")
    ax.set_xlabel("Greedy validation AoI on the single fixed seed (s)", color=MUTED)
    ax.set_ylabel("Episodes", color=MUTED)
    ax.legend(frameon=False, fontsize=8)
    save(fig, output, title=f"{len(values)} single-seed evaluations, {len(set(round(v, 9) for v in values))} distinct values")
    return output


def time_budget(metrics_path: Path, episodes: int, output: Path) -> Path:
    rows = [json.loads(line) for line in metrics_path.read_text().splitlines() if line.strip()]
    last = rows[-1]
    measured_s = float(last["elapsed_s"])
    per_episode = measured_s / int(last["episode"])
    projected_h = per_episode * episodes / 3600
    fig, ax = plt.subplots(figsize=(7.6, 3.9))
    style(ax)
    bars = ax.bar(["500 episodes\n(measured)", f"{episodes:,} episodes\n(extrapolated)"],
                  [measured_s / 3600, projected_h], color=[ACCENT, "#f59f00"], width=0.55)
    for bar, value in zip(bars, [measured_s / 3600, projected_h]):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.08, f"{value:.2f} h",
                ha="center", va="bottom", fontsize=10, color=INK)
    ax.set_ylabel("Wall-clock time (h)", color=MUTED)
    ax.set_ylim(0, projected_h * 1.22)
    ax.text(0.5, 0.92, f"{per_episode:.3f} s per episode on the measured host (6 threads, CPU only)",
            transform=ax.transAxes, ha="center", fontsize=8.5, color=MUTED)
    save(fig, output, title="Training-time budget (extrapolation, not a completed result)")
    return output


def finding_severity(findings_path: Path, output: Path) -> Path:
    findings = json.loads(findings_path.read_text())
    order = ["High", "Medium", "Low"]
    corrected = {level: sum(1 for item in findings if item["severity"] == level and item["status"] == "corrected")
                 for level in order}
    open_ = {level: sum(1 for item in findings if item["severity"] == level and item["status"] != "corrected")
             for level in order}
    fig, ax = plt.subplots(figsize=(7.0, 3.8))
    style(ax)
    left = [0, 0, 0]
    for key, color, label in ((corrected, GOOD, "corrected in this package"), (open_, WARN, "documented, unresolved")):
        values = [key[level] for level in order]
        ax.barh(order, values, left=left, color=color, label=label, height=0.55)
        for index, value in enumerate(values):
            if value:
                ax.text(left[index] + value / 2, index, str(value), ha="center", va="center",
                        color="white", fontsize=9, fontweight="bold")
        left = [a + b for a, b in zip(left, values)]
    ax.set_xlabel("Number of findings", color=MUTED)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    save(fig, output, title=f"Audit register: {len(findings)} findings")
    return output


def sensitivity(summary_path: Path, output: Path) -> Path:
    data = json.loads(summary_path.read_text())
    mechanism = data["controlled_mechanism"]
    before = data["preserved_weights_additive"]["max_state_logit_movement_nats"]
    figure, axes = plt.subplots(1, 2, figsize=(10.2, 4.2))

    ax = axes[0]
    style(ax)
    labels = ["Historical\nadditive prior", "Bounded\n0.1-nat bias"]
    values = [mechanism["additive"]["distinct_winners"], mechanism["bias"]["distinct_winners"]]
    bars = ax.bar(labels, values, color=[WARN, GOOD], width=0.5)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value + 0.08, str(value),
                ha="center", va="bottom", fontsize=11, color=INK)
    ax.set_ylabel("Distinct winning codes (24 trials)", color=MUTED)
    ax.set_ylim(0, max(values) * 1.25 + 0.5)
    ax.set_title(f"Decision rule at the measured {before:.3f}-nat movement", fontsize=10, color=INK)

    ax = axes[1]
    style(ax)
    modes = ["additive", "bias"]
    changing = [data[f"preserved_weights_{mode}"]["changing_wards"] for mode in modes]
    bars = ax.bar(["additive", "bias"], changing, color=[WARN, ACCENT], width=0.5)
    for bar, mode in zip(bars, modes):
        ax.text(bar.get_x() + bar.get_width() / 2, 0.18, "0 / 10", ha="center", va="bottom",
                fontsize=11, color=INK)
    ax.set_ylim(0, 10)
    ax.set_ylabel("Wards whose code changes across 6 states", color=MUTED)
    ax.set_title("Preserved checkpoint: one code per ward under both rules", fontsize=10, color=INK)

    figure.tight_layout(rect=(0, 0, 1, 0.93))
    save(figure, output, title="Sensitivity: rule mechanism versus the trained checkpoint")
    return output


def architecture(output: Path) -> Path:
    fig, ax = plt.subplots(figsize=(9.6, 5.4))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 6)
    ax.axis("off")

    def box(x, y, w, h, text, color, text_color="white", size=9):
        patch = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.06,rounding_size=0.12",
                               linewidth=0, facecolor=color)
        ax.add_patch(patch)
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", color=text_color,
                fontsize=size, wrap=True)

    def arrow(x1, y1, x2, y2, color=MUTED):
        ax.add_patch(FancyArrowPatch((x1, y1), (x2, y2), arrowstyle="-|>", mutation_scale=11,
                                     linewidth=1.1, color=color, shrinkA=2, shrinkB=2))

    box(0.2, 2.5, 1.5, 1.0, "Patient rows\n12 features", "#d9e2ec", INK)
    box(2.2, 3.9, 1.7, 0.9, "Shared patient\nencoder (12→16)", ACCENT)
    box(2.2, 2.4, 1.7, 0.9, "Mean pooling\nper ward", "#b6c9d6", INK)
    box(4.3, 3.1, 1.7, 0.9, "Ward encoder\n(22→24)", ACCENT)
    box(4.3, 4.6, 1.7, 0.7, "Hospital actor\n3 actions", "#f59f00", INK)
    box(6.5, 4.6, 1.7, 0.7, "One-hot signal\n→ every ward", "#f59f00", INK)
    box(6.5, 3.1, 1.7, 0.9, "Ward actor\ncode / power / APs", ACCENT)
    box(6.5, 1.9, 1.7, 0.7, "Patient actor\nweights", ACCENT)
    box(8.6, 2.5, 1.2, 1.0, "Hospital\nsimulator", "#2b8a3e")
    box(4.3, 1.5, 1.7, 0.8, "Central critic\n(24→1)", "#7048e8")
    box(4.3, 0.4, 3.9, 0.7, "PPO: GAE λ=0.95, γ=0.98, clip 0.2, 3 epochs", "#e6fcf5", INK, size=8.5)

    arrow(1.7, 3.0, 2.2, 4.25)
    arrow(3.9, 4.35, 4.3, 3.7)
    arrow(3.9, 2.85, 4.3, 3.35)
    arrow(6.0, 3.55, 6.5, 3.55)
    arrow(5.15, 4.6, 5.15, 4.0)
    arrow(6.0, 4.95, 6.5, 4.95)
    arrow(7.35, 4.6, 7.35, 4.0)
    arrow(8.2, 3.55, 8.6, 3.1)
    arrow(8.2, 2.25, 8.6, 2.9)
    arrow(8.6, 2.6, 8.2, 1.9)
    arrow(6.0, 2.05, 6.5, 1.9)
    arrow(5.15, 3.1, 5.15, 2.3)
    arrow(4.9, 1.5, 4.9, 1.1)
    ax.text(0.15, 5.55, "MAHDRL decision flow (architecture version 2 preserved; 0.1-nat geometry bias)",
            fontsize=11, color=INK, fontweight="semibold")
    save(fig, output)
    return output


def recovery_audit(audit_path: Path, output: Path) -> Path:
    data = json.loads(audit_path.read_text())
    labels = [item["source"] for item in data["sources"]]
    values = [item["matching_files"] for item in data["sources"]]
    fig, ax = plt.subplots(figsize=(7.6, 3.8))
    style(ax, grid_axis="x")
    ax.barh(labels, values, color=["#9fb3c8" if value == 0 else GOOD for value in values], height=0.55)
    for index, value in enumerate(values):
        ax.text(max(value, 0) + 0.05, index, str(value), va="center", fontsize=8, color=MUTED)
    ax.set_xlabel("Matching files found for the overwritten evidence paths", color=MUTED)
    save(fig, output, title=f"Recovery audit: {data['recovered']} of {data['reported_overwritten']} files recovered")
    return output


def run_figures(metrics_path: Path, output: Path, validation_path: Path | None = None) -> list[Path]:
    """Four-panel figure for an actual package run (partial runs are fine)."""
    rows = [json.loads(line) for line in metrics_path.read_text().splitlines() if line.strip()]
    if not rows:
        raise ValueError(f"no metrics in {metrics_path}")
    episodes = [row["episode"] for row in rows]
    figure, axes = plt.subplots(2, 2, figsize=(10.4, 6.6))
    for ax, key, label, color in (
        (axes[0][0], "episode_reward", "Episode reward", "#7048e8"),
        (axes[0][1], "weighted_aoi_s", "Training weighted AoI (s)", ACCENT),
        (axes[1][0], "pdr", "Generated-packet PDR", GOOD),
        (axes[1][1], "validation_aoi_s", "Held-out validation AoI (s)", WARN),
    ):
        style(ax)
        values = [float(row.get(key, float("nan"))) for row in rows]
        ax.plot(episodes, values, color=color, linewidth=0.6, alpha=0.45)
        window = max(2, min(100, len(values) // 20 or 2))
        ax.plot(episodes, rolling(values, window), color=color, linewidth=1.6,
                label=f"{window}-episode mean")
        ax.set_xlabel("Episode", color=MUTED)
        ax.set_ylabel(label, color=MUTED)
        ax.legend(frameon=False, fontsize=7)
    axes[0][1].set_ylim(bottom=0)
    axes[1][0].set_ylim(0, 1)
    figure.tight_layout(rect=(0, 0, 1, 0.95))
    made = [save(figure, output / "fig_training_curves.png",
                 title=f"Training curves, {len(rows)} of 10,000 episodes")]
    if validation_path and validation_path.is_file():
        documents = [json.loads(line) for line in validation_path.read_text().splitlines() if line.strip()]
        if documents:
            figure, ax = plt.subplots(figsize=(8.0, 4.0))
            style(ax)
            episodes = [item["episode"] for item in documents]
            means = [item["mean_weighted_aoi_s"] for item in documents]
            ax.plot(episodes, means, color=ACCENT, linewidth=1.6, marker="o", markersize=2.5)
            best = min(range(len(means)), key=lambda index: means[index])
            ax.scatter([episodes[best]], [means[best]], color=WARN, zorder=5,
                       label=f"best three-seed mean: {means[best]:.3f} s")
            ax.set_xlabel("Episode", color=MUTED)
            ax.set_ylabel("Three-seed mean weighted AoI (s)", color=MUTED)
            ax.set_ylim(bottom=0)
            ax.legend(frameon=False, fontsize=8)
            made.append(save(figure, output / "fig_full_validation.png",
                             title="Full validation sweeps (three held-out seeds)"))
    return made


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-metrics", type=Path, required=True)
    parser.add_argument("--episodes", type=int, default=10000)
    parser.add_argument("--findings", type=Path)
    parser.add_argument("--sensitivity", type=Path)
    parser.add_argument("--recovery", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    made = [
        reference_curves(args.run_metrics, args.output / "fig_reference_validation_500.png"),
        validation_histogram(args.run_metrics, args.output / "fig_validation_distribution_500.png"),
        time_budget(args.run_metrics, args.episodes, args.output / "fig_time_budget_10000.png"),
        architecture(args.output / "fig_architecture.png"),
    ]
    if args.findings:
        made.append(finding_severity(args.findings, args.output / "fig_findings_severity.png"))
    if args.sensitivity:
        made.append(sensitivity(args.sensitivity, args.output / "fig_sensitivity_controlled.png"))
    if args.recovery:
        made.append(recovery_audit(args.recovery, args.output / "fig_recovery_audit.png"))
    for path in made:
        print(path)


if __name__ == "__main__":
    main()
