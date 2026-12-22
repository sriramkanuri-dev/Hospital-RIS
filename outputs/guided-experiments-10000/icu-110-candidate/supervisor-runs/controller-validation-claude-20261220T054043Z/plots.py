import json, sys, pathlib
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
V = pathlib.Path(sys.argv[1]); RUN = pathlib.Path(sys.argv[2])
plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.edgecolor": "#6b6b6b", "axes.labelcolor": "#222", "xtick.color": "#444", "ytick.color": "#444"})
BLUE, ORANGE, GRID = "#2a6fdb", "#d9822b", "#e3e3e3"
c = json.load(open(V / "dev/comparison.json"))["arms"]
arms = ["heuristic", "frozen-best", "frozen-latest", "cand-best", "cand-latest"]
labels = ["Heuristic", "Frozen\nbest.pt", "Frozen\nlatest.pt", "Candidate\nbest.pt", "Candidate\nlatest.pt"]
panels = [("Maximum ICU instantaneous AoI (ms)", lambda a: max(r["max_icu_peak_aoi_ms"] for r in c[a]["runs"]), 500, "gate 500 ms"),
          ("MAC final failures (mean per 60 s run)", lambda a: c[a]["mean"]["mac_final_failures"], 1.1 * c["heuristic"]["mean"]["mac_final_failures"], "gate 1.1 × heuristic"),
          ("Sensor energy spent (J per 60 s, 110 sensors)", lambda a: c[a]["mean"]["energy_spent_j"], None, None)]
fig, axes = plt.subplots(1, 3, figsize=(10, 3.4))
for ax, (title, fn, gate, glabel) in zip(axes, panels):
    vals = [fn(a) for a in arms]
    bars = ax.bar(range(5), vals, color=[BLUE] + [ORANGE] * 4, width=.62, zorder=2)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v, f"{v:.0f}" if v >= 20 else f"{v:.2f}", ha="center", va="bottom", fontsize=8, color="#222")
    if gate:
        ax.axhline(gate, color="#222", lw=1, ls="--", zorder=3); ax.annotate(glabel, (4.4, gate), xytext=(0, 4), textcoords="offset points", ha="right", va="bottom", fontsize=7.5, color="#222", bbox=dict(fc="white", ec="none", pad=1))
    ax.set_xticks(range(5), labels, fontsize=7.5); ax.set_title(title, fontsize=9, loc="left"); ax.grid(axis="y", color=GRID, zorder=0)
fig.suptitle("Development-seed promotion check (seeds 71001–71003, 50 J, 110 beds, persistent ns-3): no MAHDRL checkpoint passes", fontsize=9.5, x=.01, ha="left")
fig.tight_layout(); fig.savefig(V / "graphs/v01-promotion-check.png", dpi=300); plt.close(fig)

rows = [json.loads(l) for l in open(RUN / "metrics.jsonl")]
u = [r["update"] for r in rows]
fig, axes = plt.subplots(1, 3, figsize=(10, 3.2))
for ax, key, title, scale in ((axes[0], "episode_reward", "Episode reward", 1), (axes[1], "evaluation_aoi_s", "Evaluation weighted AoI (ms, Python)", 1e3), (axes[2], "entropy", "Policy entropy", 1)):
    ax.plot(u, [r[key] * scale for r in rows], color=ORANGE, lw=1.2); ax.set_title(title, fontsize=9, loc="left"); ax.set_xlabel("PPO update"); ax.grid(color=GRID)
fig.suptitle("Candidate full-actions-lr1e-4-seed42301: 500 warm-start PPO updates (Python simulator)", fontsize=9.5, x=.01, ha="left")
fig.tight_layout(); fig.savefig(V / "graphs/v02-candidate-training.png", dpi=300); plt.close(fig)

g = json.load(open(V / "ris_logit_gap.json"))
names = ["Frozen best.pt", "Frozen latest.pt", "Candidate best.pt", "Candidate latest.pt"]
vals = [sum(v[1]) / len(v[1]) for v in g.values()]
fig, ax = plt.subplots(figsize=(6, 3))
bars = ax.barh(range(4), vals, color=ORANGE, height=.55, zorder=2)
for b, v in zip(bars, vals): ax.text(v, b.get_y() + b.get_height() / 2, f" {v:.2f}", va="center", fontsize=8)
ax.set_yticks(range(4), names); ax.invert_yaxis(); ax.axvline(0, color="#222", lw=1); ax.grid(axis="x", color=GRID, zorder=0)
ax.set_xlabel("logit(code 6) − logit(code 7), mean over 11 wards (> 0 favours code 6)")
ax.set_title("RIS preference after training (Python state after 200 steps)", fontsize=9, loc="left")
fig.tight_layout(); fig.savefig(V / "graphs/v03-ris-logit-gap.png", dpi=300); plt.close(fig)
