"""Final report figures, made only from recorded data.

Sources (all read-only):
  outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json   frozen final aggregates and paired statistics
  outputs/mahdrl-final-figures-20261226/episodes.csv                    per-episode rows of the same protocol (re-run,
                                                                         aggregates checked equal to the frozen JSON)
  outputs/mahdrl-final-figures-20261226/trace_*.npz                     per-step traces, seed 100801
  outputs/mahdrl-5hz-final-20261225/trained/*/train-log.jsonl           training logs of the 15 final checkpoints
  outputs/mahdrl-5hz-final-20261225/ablation_99801_99830.json           historical inference-time ablations
  outputs/version3-20261225/three_way_ble_97421_97450.json              stage C three-way BLE cross-check
  configs/mahdrl/hospital.json + wardrl.mahdrl channel geometry          topology coordinates

Each figure is written as PNG (200 dpi) and SVG, with the plotted numbers as CSV, to figures/.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Rectangle  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = ROOT / "figures"
OUT.mkdir(exist_ok=True)
sys.path.insert(0, str(ROOT))

FINAL = json.loads((ROOT / "outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json").read_text())
TRAIN = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"

INK, INK2, GRID, SURF = "#191919", "#666666", "#e6e6e6", "#ffffff"
BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = (
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
NEUTRAL = "#a8b3bf"
ALGO_COL = {"mahdrl-ddm": BLUE, "dqn": ORANGE, "ddpg": AQUA, "qmix": YELLOW, "dueling-per-dqn": MAGENTA}
LABEL = {"random": "Random", "fixed": "Fixed rule", "heuristic": "Heuristic", "greedy": "Greedy",
         "dqn": "DQN", "ddpg": "DDPG", "qmix": "QMIX", "dueling-per-dqn": "Dueling-PER-DQN", "mahdrl-ddm": "MAHDRL-DDM"}
ORDER = ["mahdrl-ddm", "dqn", "fixed", "heuristic", "qmix", "ddpg", "dueling-per-dqn", "greedy", "random"]
SCEN_LABEL = {"stationary": "Stationary", "moving_staff": "Moving staff", "body_shadowing": "Body shadowing",
              "wifi_ble_interference": "Wi-Fi/BLE interference", "charger_obstruction": "Charger obstruction",
              "power_fluctuation": "Power fluctuation", "gateway_failure": "Gateway failure",
              "network_congestion": "Network congestion", "changing_positions": "Changing positions",
              "battery_depletion": "Battery depletion", "combined_worst_case": "Combined worst case"}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 8.5, "axes.titlesize": 9.5, "axes.titleweight": "bold",
    "axes.labelsize": 8.5, "xtick.labelsize": 8, "ytick.labelsize": 8, "legend.fontsize": 7.5,
    "axes.edgecolor": "#bdbdbd", "axes.labelcolor": INK, "text.color": INK, "xtick.color": INK2,
    "ytick.color": INK2, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False, "figure.dpi": 100,
    "savefig.dpi": 200, "lines.linewidth": 1.6, "axes.titlelocation": "left"})

INDEX: list[dict] = []


def save(fig, name: str, title: str, source: str, rows: list[list] | None = None, header: list[str] | None = None,
         note: str = ""):
    fig.savefig(OUT / f"{name}.png", bbox_inches="tight", facecolor=SURF)
    fig.savefig(OUT / f"{name}.svg", bbox_inches="tight", facecolor=SURF)
    plt.close(fig)
    if rows is not None:
        with open(OUT / f"{name}.csv", "w", newline="") as fh:
            w = csv.writer(fh)
            if header:
                w.writerow(header)
            w.writerows(rows)
    INDEX.append({"file": f"figures/{name}.png", "title": title, "source": source,
                  "data": f"figures/{name}.csv" if rows is not None else "", "note": note})


def read_rows():
    rows = list(csv.DictReader(open(HERE / "episodes.csv")))
    for r in rows:
        for k, v in r.items():
            if k in ("ctrl", "scen"):
                continue
            if v in ("True", "False"):
                r[k] = v == "True"
            else:
                try:
                    r[k] = float(v)
                except ValueError:
                    pass
    return rows


ROWS = read_rows()


def sel(ctrl=None, scen="combined_worst_case", dur=30.0):
    return [r for r in ROWS if (ctrl is None or r["ctrl"] == ctrl) and r["scen"] == scen and r["dur"] == dur]


def per_seed_mean(rows, key):
    """Mean over training seeds for each evaluation seed (the paired unit of the final statistics)."""
    by = {}
    for r in rows:
        by.setdefault(int(r["es"]), []).append(r[key])
    return np.array([np.mean(by[k]) for k in sorted(by)])


def ci95(x):
    x = np.asarray(x, dtype=float)
    if len(x) < 2:
        return 0.0
    return 2.045 * x.std(ddof=1) / np.sqrt(len(x))  # t(0.975, 29)


def log(algo, seed):
    return [json.loads(l) for l in open(TRAIN / f"hz5-{algo}-s{seed}/train-log.jsonl")]


# ------------------------------------------------------------------ 1. topology
def fig_topology():
    from wardrl.mahdrl import HospitalEnv
    env = HospitalEnv()
    ch = env.channel
    fig, (a, b) = plt.subplots(1, 2, figsize=(10.2, 3.9), gridspec_kw={"width_ratios": [1.05, 1]})
    # (a) schematic hospital: 11 wards as tiles
    a.set_title("(a) Hospital: 11 wards, 110 patients")
    for w in range(11):
        r, c = divmod(w, 4)
        x0, y0 = c * 3.1, (2 - r) * 2.2
        icu = w == 10
        a.add_patch(FancyBboxPatch((x0, y0), 2.8, 1.9, boxstyle="round,pad=0.02,rounding_size=0.08",
                                   fc="#eaf2fc" if icu else "#f5f5f5", ec=BLUE if icu else "#bdbdbd", lw=1.4 if icu else 0.8))
        a.text(x0 + 1.4, y0 + 1.6, f"Ward {w + 1}" + (" (ICU)" if icu else ""), ha="center", fontsize=7.5,
               color=INK, weight="bold" if icu else "normal")
        bx = np.linspace(x0 + 0.35, x0 + 2.45, 5)
        for yy in (y0 + 0.45, y0 + 1.05):
            a.scatter(bx, [yy] * 5, s=9, color=RED if icu else INK2, zorder=3, lw=0)
        ngw = 3 if icu else 2
        a.scatter(np.linspace(x0 + 0.25, x0 + 2.55, ngw), [y0 + 1.38] * ngw, marker="^", s=20, color=GREEN, zorder=3, lw=0)
        a.scatter(np.linspace(x0 + 0.35, x0 + 2.45, 5), [y0 + 0.75] * 5, marker="s", s=9, color=YELLOW, zorder=3, lw=0)
        if icu:
            a.plot([x0 + 0.9, x0 + 1.9], [y0 + 0.08] * 2, color=VIOLET, lw=3)
            a.plot([x0 + 0.9, x0 + 1.9], [y0 + 1.82] * 2, color=VIOLET, lw=3)
    a.set_xlim(-0.2, 12.4); a.set_ylim(-0.7, 6.5); a.axis("off")
    hs = [a.scatter([], [], s=12, color=INK2, label="Normal (1 Hz)"),
          a.scatter([], [], s=12, color=RED, label="ICU (5 Hz)"),
          a.scatter([], [], marker="^", s=22, color=GREEN, label="BLE gateway (23)"),
          a.scatter([], [], marker="s", s=12, color=YELLOW, label="RF charger (55)"),
          a.plot([], [], color=VIOLET, lw=3, label="RIS panel (2, ICU)")[0]]
    a.legend(handles=hs, loc="upper left", bbox_to_anchor=(9.35, 2.05), bbox_transform=a.transData, fontsize=6.2,
             ncol=1, handletextpad=0.4, borderaxespad=0, handlelength=1.2)
    a.text(0, -0.6, "Schematic arrangement of wards; each ward is simulated in its own 12 m x 6 m frame.",
           fontsize=6.5, color=INK2)
    # (b) ICU ward with configured coordinates
    b.set_title("(b) ICU ward (Ward 11), configured coordinates")
    b.add_patch(Rectangle((0, 0), 12, 6, fill=False, ec="#9e9e9e", lw=1))
    beds = ch.base_bed_pos
    b.scatter(beds[:, 0], beds[:, 1], s=40, color=RED, zorder=3, label="ICU bed / sensor (z = 0.9 m)")
    for i, (x, y, _) in enumerate(beds):
        b.text(x, y - 0.42, f"P{101 + i}", ha="center", fontsize=6.5, color=INK2)
    gws = [ch.gw_primary, ch.gw_backup, ch.gw_icu_aux]
    names = ["Primary GW", "Backup GW", "ICU auxiliary GW"]
    for g, n in zip(gws, names):
        b.scatter(g[0], g[1], marker="^", s=70, color=GREEN, zorder=4, edgecolor=SURF, linewidth=1)
        b.text(g[0], g[1] + 0.3, n, ha="center", fontsize=6.5, color=INK)
    b.scatter(ch.charger_pos[:, 0], ch.charger_pos[:, 1], marker="s", s=34, color=YELLOW, zorder=3,
              label=f"RF charger, 4 W EIRP, z = {ch.charger_pos[0, 2]:.2f} m")
    half = 0.5 * (ch.cols - 1) * ch.d_elem
    for c in ch.ris_centers:
        b.plot([c[0] - half, c[0] + half], [c[1], c[1]], color=VIOLET, lw=4, solid_capstyle="butt")
    b.text(6.0, 0.35, f"RIS panel 1 ({ch.rows}x{ch.cols} = {ch.n_elem}, 2-bit)", ha="center", fontsize=6.5, color=VIOLET)
    b.text(6.0, 5.45, f"RIS panel 2 ({ch.n_elem} elements)", ha="center", fontsize=6.5, color=VIOLET)
    b.set_xlim(-0.3, 12.3); b.set_ylim(-0.3, 6.3); b.set_aspect("equal")
    b.set_xlabel("x (m)"); b.set_ylabel("y (m)")
    b.legend(loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=2, fontsize=6.8)
    rows = [["bed", f"P{101 + i}", *beds[i]] for i in range(10)] + [["gateway", n, *g] for n, g in zip(names, gws)] + \
           [["charger", f"C{i + 1}", *p] for i, p in enumerate(ch.charger_pos)] + \
           [["ris_center", f"RIS{i + 1}", *c] for i, c in enumerate(ch.ris_centers)]
    save(fig, "fig01_hospital_topology", "Hospital topology and ICU ward geometry", "configs/mahdrl/hospital.json; wardrl.version4 channel geometry",
         rows, ["kind", "name", "x_m", "y_m", "z_m"])


# ------------------------------------------------------------------ 2. architecture
def fig_architecture():
    fig, ax = plt.subplots(figsize=(10.2, 3.6))
    ax.axis("off"); ax.set_xlim(0, 100); ax.set_ylim(0, 40)

    def box(x, y, w, h, text, fc="#f5f5f5", ec="#bdbdbd", bold=False, size=7.5):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3,rounding_size=0.8", fc=fc, ec=ec, lw=1))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=size, weight="bold" if bold else "normal")

    def arr(x0, y0, x1, y1, ls="-"):
        ax.annotate("", xy=(x1, y1), xytext=(x0, y0), arrowprops=dict(arrowstyle="->", color=INK2, lw=1, ls=ls))

    box(1, 14, 14, 12, "Ward agent i\n(i = 1..11)\nlocal observation\no_i (16 values)", bold=False)
    box(21, 25, 20, 11, "DDPG actor  mu(o_i)\nshared MLP 64-64, tanh\n-> duty d_i in [0.10, 0.90]\n-> TX power in [-8, +4] dBm", fc="#e8f6f1", ec=AQUA)
    box(21, 4, 20, 13, "Double Dueling DQN\nQ_i(o_i, c_i, a)\n10 actions = 5 RIS codes\nx 2 gateways, masked\n+ PER replay", fc="#fdf3e6", ec=ORANGE)
    box(46, 25, 23, 11, "Deterministic safeguards\nenergy-balance duty projection\nICU TX floor / cap by SINR\nnormal-ward fade margin", fc="#fff8e1", ec=YELLOW)
    box(46, 4, 23, 13, "Greedy switching hysteresis\n(execution only)\n+ causal failover in the\nenvironment when a GW is down", fc="#fff8e1", ec=YELLOW)
    box(73, 14, 25, 12, "Hospital environment\n110 BLE sensors, 23 GWs,\n2 x 512 RIS, 55 chargers,\nenergy ledger, dt = 0.25 s", fc="#eaf2fc", ec=BLUE)
    box(73, 30, 25, 8, "Training only (CTDE): centralised critic\nQ_c(s, c_1..c_11), QMIX softmax mixer\nQ_tot(s, Q_1..Q_11), Lagrange multipliers", fc="#f3effd", ec=VIOLET, size=6.8)
    arr(15, 22, 21, 30); arr(15, 18, 21, 11); arr(31, 25, 31, 17); arr(41, 30, 46, 30); arr(41, 10, 46, 10)
    arr(69, 30, 73, 22); arr(69, 10, 73, 18); arr(85, 14, 85, 2); arr(85, 2, 8, 2); arr(8, 2, 8, 14)
    ax.text(46, 0.4, "next observation o_i, reward r (shared)", ha="center", fontsize=7, color=INK2)
    ax.text(31, 21, "c_i", fontsize=7, color=INK2)
    ax.text(28, 38.5, "Learned decisions", fontsize=7.5, color=INK2, weight="bold")
    ax.text(51, 38.5, "Rule-based (not learned)", fontsize=7.5, color=INK2, weight="bold")
    save(fig, "fig02_mahdrl_architecture", "Hybrid MAHDRL-DDM controller architecture", "wardrl/version4/mahdrl_ddm_v4.py (MAHDRLDDMV4Agent)")


# ------------------------------------------------------------------ 3-9. training
def smooth(x, k=10):
    x = np.asarray(x, float)
    return np.convolve(np.pad(x, (k - 1, 0), mode="edge"), np.ones(k) / k, mode="valid")


def fig_training():
    algos = ["mahdrl-ddm-v4", "dqn", "ddpg", "qmix", "dueling-per-dqn"]
    canon = {"mahdrl-ddm-v4": "mahdrl-ddm"}
    data = {a: [log(a, s) for s in (0, 1, 2)] for a in algos}
    fig, axs = plt.subplots(1, 2, figsize=(10.2, 3.2))
    rows = []
    for a in algos:
        c = ALGO_COL[canon.get(a, a)]
        R = np.array([[e["reward"] for e in L] for L in data[a]])
        m = smooth(R.mean(0)); lo = smooth(R.min(0)); hi = smooth(R.max(0))
        ep = np.arange(1, R.shape[1] + 1)
        axs[0].plot(ep, m, color=c, label=LABEL[canon.get(a, a)])
        axs[0].fill_between(ep, lo, hi, color=c, alpha=0.12, lw=0)
        for s in range(3):
            rows += [[canon.get(a, a), s, int(e), float(R[s, i])] for i, e in enumerate(ep)]
    axs[0].set_title("(a) Training reward (3 seeds: mean, min-max band)")
    axs[0].set_xlabel("Training episode (30 s each)"); axs[0].set_ylabel("Episode reward (10-episode moving mean)")
    axs[0].legend(ncol=2, loc="lower right")
    # (b) per-seed final training performance
    x = np.arange(len(algos))
    for j, a in enumerate(algos):
        vals = [np.mean([e["reward"] for e in L[-20:]]) for L in data[a]]
        col = ALGO_COL[canon.get(a, a)]
        axs[1].scatter([x[j]] * 3, vals, color=col, s=26, zorder=3, edgecolor=SURF, linewidth=1)
        axs[1].plot([x[j] - 0.25, x[j] + 0.25], [np.mean(vals)] * 2, color=INK, lw=1.4)
        axs[1].text(x[j] + 0.3, np.mean(vals), f"{np.mean(vals):.1f}", va="center", fontsize=6.8)
    axs[1].set_xticks(x, [LABEL[canon.get(a, a)] for a in algos], rotation=12)
    axs[1].set_xlim(-0.5, len(algos) - 0.2)
    axs[1].set_ylabel("Mean reward, last 20 episodes")
    axs[1].set_title("(b) Final training reward per seed (bar = mean)")
    save(fig, "fig03_training_reward", "Training reward convergence and training-seed comparison",
         "outputs/mahdrl-5hz-final-20261225/trained/*/train-log.jsonl", rows, ["controller", "train_seed", "episode", "reward"])

    # losses
    fig, axs = plt.subplots(1, 4, figsize=(10.2, 2.7))
    specs = [("ddpg_actor_loss", ["mahdrl-ddm-v4", "ddpg"], "(a) Actor loss = -Q"),
             ("ddpg_critic_loss", ["mahdrl-ddm-v4", "ddpg"], "(b) Critic loss"),
             ("dqn_loss", ["mahdrl-ddm-v4", "dqn", "dueling-per-dqn"], "(c) DQN TD loss (Huber)"),
             ("dqn_loss", ["qmix"], "(d) QMIX mixer TD loss")]
    rows = []
    for ax, (key, al, title) in zip(axs, specs):
        for a in al:
            V = np.array([[e.get(key, np.nan) for e in L] for L in data[a]])
            ep = np.arange(1, V.shape[1] + 1)
            ax.plot(ep, smooth(np.nanmean(V, 0)), color=ALGO_COL[canon.get(a, a)], label=LABEL[canon.get(a, a)])
            rows += [[key, canon.get(a, a), s, int(e), float(V[s, i])] for s in range(3) for i, e in enumerate(ep)]
        ax.set_title(title, fontsize=8.5); ax.set_xlabel("Episode")
        ax.set_yscale("log")
        ax.legend(fontsize=6.3, loc="best")
    axs[0].set_ylabel("Loss at episode end\n(mean of 3 seeds, smoothed)")
    note = ("Loss scales differ by design: MAHDRL-DDM's critic uses Huber loss on rewards scaled by 0.1, the DDPG baseline uses MSE on "
            "unscaled rewards; MAHDRL-DDM's DQN loss is the TD loss of the mixed Q_tot. The actor loss is -Q, so it does not fall to zero.")
    save(fig, "fig04_training_losses", "Actor, critic, DQN and QMIX training losses", "train-log.jsonl (last update of each episode)",
         rows, ["metric", "controller", "train_seed", "episode", "value"], note)

    # stability: gradient norms and Lagrange multipliers for MAHDRL
    fig, axs = plt.subplots(1, 3, figsize=(10.2, 2.6))
    rows = []
    for key, ax, title in (("dqn_grad_norm", axs[0], "(a) DQN gradient norm"),
                           ("mixer_grad_norm", axs[0], None), ("ddpg_critic_grad_norm", axs[1], "(b) Critic gradient norm (clip 10)")):
        V = np.array([[e[key] for e in L] for L in data["mahdrl-ddm-v4"]])
        ep = np.arange(1, V.shape[1] + 1)
        ax.plot(ep, smooth(V.mean(0)), color=BLUE if key != "mixer_grad_norm" else VIOLET,
                label={"dqn_grad_norm": "DQN", "mixer_grad_norm": "QMIX mixer", "ddpg_critic_grad_norm": "critic"}[key])
        if title:
            ax.set_title(title, fontsize=8.5)
        rows += [[key, s, int(e), float(V[s, i])] for s in range(3) for i, e in enumerate(ep)]
    axs[1].axhline(10, color=INK2, ls="--", lw=0.8); axs[1].text(5, 7.0, "clip threshold 10", fontsize=6.5, color=INK2); axs[1].set_yscale("log")
    axs[0].legend()
    for key, c, lab in (("lambda_icu", RED, "lambda ICU"), ("lambda_energy", GREEN, "lambda energy")):
        V = np.array([[e[key] for e in L] for L in data["mahdrl-ddm-v4"]])
        ep = np.arange(1, V.shape[1] + 1)
        axs[2].plot(ep, V.mean(0), color=c, label=lab)
        rows += [[key, s, int(e), float(V[s, i])] for s in range(3) for i, e in enumerate(ep)]
    axs[2].set_title("(c) Lagrange multipliers", fontsize=8.5); axs[2].legend()
    for ax in axs:
        ax.set_xlabel("Episode")
    axs[0].set_ylabel("MAHDRL-DDM, mean of 3 seeds")
    save(fig, "fig05_training_stability", "MAHDRL-DDM training stability: gradient norms and Lagrange multipliers",
         "train-log.jsonl (hz5-mahdrl-ddm-v4-s0..s2)", rows, ["metric", "train_seed", "episode", "value"])


# ------------------------------------------------------------------ 10-12. controller comparison
def fig_controllers():
    c30 = FINAL["controllers_30s"]
    key = {"mahdrl-ddm": "mahdrl-ddm-v4"}
    stats = FINAL["statistical_comparisons_30s"]
    fig, axs = plt.subplots(1, 2, figsize=(10.2, 3.3), gridspec_kw={"width_ratios": [1.15, 1]})
    rows = []
    order = [c for c in ORDER if c != "random"]
    for i, c in enumerate(order):
        v = per_seed_mean(sel(c), "return")
        m = c30[key.get(c, c)]["mean_return"]
        assert abs(v.mean() - m) < 1e-3, (c, v.mean(), m)
        h = ci95(v)
        axs[0].errorbar(m, i, xerr=h, fmt="o", ms=5, color=BLUE if c == "mahdrl-ddm" else INK2, capsize=2, lw=1)
        axs[0].text(m + h + 0.3, i, f"{m:.3f}", va="center", fontsize=7)
        rows.append([c, m, h, len(v)])
    rnd = c30["random"]["mean_return"]
    rows.append(["random", rnd, ci95(per_seed_mean(sel("random"), "return")), 30])
    axs[0].set_yticks(range(len(order)), [LABEL[c] for c in order]); axs[0].invert_yaxis()
    axs[0].set_xlim(-93.5, -77.0); axs[0].set_xlabel("Mean episode return (higher is better)")
    axs[0].set_title("(a) Mean return, 30 s combined worst case, 95% CI")
    axs[0].text(-93.3, len(order) - 0.4, f"Random: {rnd:.3f} (off scale)", fontsize=6.8, color=INK2)
    # (b) paired differences with Holm p
    items = sorted(stats.items(), key=lambda kv: kv[1]["mean_diff"])
    for i, (k, s) in enumerate(items):
        name = k.replace("mahdrl_vs_", "")
        axs[1].errorbar(s["mean_diff"], i, xerr=[[s["mean_diff"] - s["ci95_low"]], [s["ci95_high"] - s["mean_diff"]]],
                        fmt="o", color=BLUE, ms=4, capsize=2, lw=1)
        axs[1].text(s["ci95_high"] * 1.15, i, f"+{s['mean_diff']:.3f}  (p_Holm = {s['p_holm']:.2e})", fontsize=6.5, ha="left", va="center")
    axs[1].set_yticks(range(len(items)), [LABEL[k.replace("mahdrl_vs_", "")] for k, _ in items]); axs[1].invert_yaxis()
    axs[1].set_xscale("log"); axs[1].set_xlim(0.06, 400)
    axs[1].set_xlabel("MAHDRL-DDM minus baseline (return, log scale; all > 0)")
    axs[1].set_title("(b) Paired difference, 95% bootstrap CI, Holm p")
    save(fig, "fig06_controller_comparison", "Nine-controller comparison and paired statistical significance",
         "FINAL_VALIDATION_100801.json (controllers_30s, statistical_comparisons_30s); episodes.csv (CI)",
         rows, ["controller", "mean_return", "ci95_half_width_over_30_seeds", "n_eval_seeds"],
         "CI in (a): t-interval over the 30 evaluation-seed means (learned controllers averaged over 3 training seeds first).")


# ------------------------------------------------------------------ 13-18. communication
def fig_communication():
    fig, axs = plt.subplots(1, 4, figsize=(10.2, 2.9))
    rows = []
    order = ORDER
    y = np.arange(len(order))
    metrics = [("mean_aoi_s", "(a) Mean AoI, all (s)", 1.0),
               ("icu_max_peak_s", "(b) ICU peak AoI (s)", 1.0),
               ("pdr_loss_pct", "(c) ICU packet loss (%)", 1.0),
               ("retx_per_tx_pct", "(d) Retransmitted (%)", 1.0)]
    for ax, (k, title, _) in zip(axs, metrics):
        for i, c in enumerate(order):
            rs = sel(c)
            if k == "pdr_loss_pct":
                v = np.array([100 * (1 - r["icu_pdr"]) for r in rs])
            elif k == "retx_per_tx_pct":
                v = np.array([100 * r["retransmissions"] / max(1, r["tx_attempts"]) for r in rs])
            else:
                v = np.array([r[k] for r in rs])
            col = BLUE if c == "mahdrl-ddm" else NEUTRAL
            ax.barh(i, v.mean(), height=0.62, color=col)
            if k == "icu_max_peak_s":
                ax.scatter([v.max()], [i], marker="|", color=INK, s=40, zorder=3)
            rows.append([k, c, float(v.mean()), float(v.min()), float(v.max()), len(v)])
        ax.set_title(title, fontsize=8.3); ax.invert_yaxis()
        ax.set_yticks(y, [LABEL[c] for c in order] if ax is axs[0] else [])
    axs[1].axvline(0.5, color=RED, ls="--", lw=1); axs[1].text(0.51, 8.6, "0.5 s limit", color=RED, fontsize=6.5)
    axs[1].set_xlim(0, 0.6)
    axs[1].set_xlabel("bar = mean, | = worst episode", fontsize=7)
    axs[3].set_xlabel("of all BLE transmissions", fontsize=7)
    save(fig, "fig07_communication_30s", "Freshness, ICU packet loss and retransmissions, 30 s combined worst case",
         "episodes.csv (re-run of the frozen protocol)", rows, ["metric", "controller", "mean", "min", "max", "n_episodes"],
         "ICU AoI violations (peak > 0.5 s): 0 for every controller (300 or 900 patient-episodes each).")

    # 30 s vs 300 s for MAHDRL
    r30, r300 = sel("mahdrl-ddm"), sel("mahdrl-ddm", dur=300.0)
    fig, axs = plt.subplots(1, 3, figsize=(10.2, 2.5))
    rows = []
    for ax, (k, lab, f) in zip(axs, [("icu_max_peak_s", "ICU peak AoI (s)", 1), ("icu_pdr", "ICU PDR (%)", 100),
                                      ("pdr_all", "All-patient PDR (%)", 100)]):
        vals = []
        for rs in (r30, r300):
            v = np.array([(r["received"] / r["generated"]) if k == "pdr_all" else r[k] for r in rs]) * f
            vals.append(v)
        bp = ax.boxplot(vals, vert=False, widths=0.5, patch_artist=True, medianprops=dict(color=INK))
        for p in bp["boxes"]:
            p.set_facecolor("#d6e6f9"); p.set_edgecolor(BLUE)
        ax.set_yticks([1, 2], ["30 s (n=90)", "300 s (n=90)"] if ax is axs[0] else ["", ""])
        ax.set_xlabel(lab)
        for tag, v in zip(("30s", "300s"), vals):
            rows.append([k, tag, float(v.mean()), float(v.min()), float(v.max()), len(v)])
    axs[0].axvline(0.5, color=RED, ls="--", lw=1)
    axs[0].set_title("MAHDRL-DDM, combined worst case: 30 s and sustained 300 s episodes", loc="left")
    save(fig, "fig08_communication_30s_300s", "MAHDRL-DDM ICU freshness and delivery at 30 s and 300 s",
         "episodes.csv", rows, ["metric", "horizon", "mean", "min", "max", "n_episodes"])


# ------------------------------------------------------------------ 19-23. RIS and gateway
def fig_ris_gateway():
    fig, axs = plt.subplots(1, 3, figsize=(10.2, 2.9))
    rows = []
    order = [c for c in ORDER if c != "random"]
    y = np.arange(len(order))
    for ax, k, title in ((axs[0], "total_gw_handovers", "(a) Gateway handovers per episode"),
                         (axs[1], "total_ris_switches", "(b) RIS code switches per episode")):
        for i, c in enumerate(order):
            v = np.array([r[k] for r in sel(c)])
            ax.barh(i, v.mean(), height=0.62, color=BLUE if c == "mahdrl-ddm" else NEUTRAL)
            ax.text(v.mean() + 1.5, i, f"{v.mean():.2f}", va="center", fontsize=6.8)
            rows.append([k, c, float(v.mean())])
        ax.set_title(title, fontsize=8.5); ax.invert_yaxis()
        ax.set_yticks(y, [LABEL[c] for c in order] if ax is axs[0] else [])
    for k in ("total_gw_handovers", "total_ris_switches"):
        rows.append([k, "random", float(np.mean([r[k] for r in sel("random")]))])
    axs[0].text(0.98, 0.02, f"Random: {rows[-2][2]:.0f}", transform=axs[0].transAxes, ha="right", fontsize=6.5, color=INK2)
    axs[1].text(0.98, 0.02, f"Random: {rows[-1][2]:.0f}", transform=axs[1].transAxes, ha="right", fontsize=6.5, color=INK2)
    # (c) diversity / redundancy: ablation
    ab = json.loads((ROOT / "outputs/mahdrl-5hz-final-20261225/ablation_99801_99830.json").read_text())
    full, nogw = ab["full_mahdrl_ddm_v4"], ab["no_gateway_redundancy"]
    labs = ["ICU PDR (%)", "ICU AoI viol. (%)"]
    a = [100 * full["mean_icu_pdr"], 100 * full["icu_violations"] / full["icu_pairs"]]
    b = [100 * nogw["mean_icu_pdr"], 100 * nogw["icu_violations"] / nogw["icu_pairs"]]
    xx = np.arange(2)
    axs[2].bar(xx - 0.18, a, width=0.34, color=BLUE, label="3 ICU GWs, diversity + failover")
    axs[2].bar(xx + 0.18, b, width=0.34, color=NEUTRAL, label="single gateway, no failover")
    for i in range(2):
        axs[2].text(xx[i] - 0.18, a[i] + 1.5, f"{a[i]:.1f}", ha="center", fontsize=6.8)
        axs[2].text(xx[i] + 0.18, b[i] + 1.5, f"{b[i]:.1f}", ha="center", fontsize=6.8)
    axs[2].set_xticks(xx, labs); axs[2].set_ylim(0, 112); axs[2].legend(fontsize=6.5, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=1)
    axs[2].set_title("(c) Multi-gateway diversity (ablation)", fontsize=8.5)
    rows += [["ablation_full", "icu_pdr_pct", a[0]], ["ablation_full", "icu_viol_pct", a[1]],
             ["ablation_no_gateway_redundancy", "icu_pdr_pct", b[0]], ["ablation_no_gateway_redundancy", "icu_viol_pct", b[1]]]
    save(fig, "fig09_ris_gateway", "Gateway handovers, RIS switching and multi-gateway diversity",
         "episodes.csv; ablation_99801_99830.json (historical inference-time ablation, seeds 99801-99830)",
         rows, ["metric", "controller_or_variant", "value"])

    # SINR and failover trace
    tr = np.load(HERE / "trace_mahdrl_s0_100801_30s.npz")
    meta = json.loads((HERE / "trace_mahdrl_s0_100801_30s.json").read_text())
    icu, beds, dt = meta["icu_ward"], meta["beds"], meta["dt_s"]
    sinr = tr["sinr_db"]
    t = np.arange(1, sinr.shape[0] + 1) * dt
    fig, axs = plt.subplots(1, 3, figsize=(10.2, 2.7))
    icu_s = sinr[:, icu * beds:(icu + 1) * beds].ravel(); norm_s = np.delete(sinr, np.s_[icu * beds:(icu + 1) * beds], axis=1).ravel()
    bins = np.linspace(min(icu_s.min(), norm_s.min()), max(icu_s.max(), norm_s.max()), 40)
    axs[0].hist(norm_s, bins=bins, color=INK2, density=True, histtype="step", lw=1.6, label="normal wards (100 sensors)")
    axs[0].hist(icu_s, bins=bins, color=BLUE, density=True, histtype="step", lw=1.6, label="ICU (10 sensors)")
    axs[0].set_xlabel("SINR at the selected gateway (dB)"); axs[0].set_ylabel("density"); axs[0].legend(fontsize=6.5)
    axs[0].set_title("(a) SINR distribution, MAHDRL-DDM", fontsize=8.5)
    axs[1].plot(t, sinr[:, icu * beds:(icu + 1) * beds].min(1), color=BLUE, label="ICU min SINR")
    axs[1].plot(t, np.median(sinr[:, icu * beds:(icu + 1) * beds], 1), color=AQUA, label="ICU median SINR")
    axs[1].set_xlabel("time (s)"); axs[1].set_ylabel("dB"); axs[1].legend(fontsize=6.5)
    axs[1].set_title("(b) ICU channel quality over time", fontsize=8.5)
    axs[2].step(t, tr["gw"][:, icu], where="post", color=GREEN, label="ICU gateway mode (0 = primary, 1 = backup)")
    axs[2].step(t, tr["ris"][:, icu], where="post", color=VIOLET, label="ICU RIS code (0-4)")
    axs[2].set_xlabel("time (s)"); axs[2].set_ylim(-0.3, 5.6); axs[2].legend(fontsize=6.3, loc="upper left")
    axs[2].set_title("(c) ICU gateway and RIS decisions", fontsize=8.5)
    rows = [[float(t[i]), float(sinr[i, icu * beds:(icu + 1) * beds].min()), float(np.median(sinr[i, icu * beds:(icu + 1) * beds])),
             int(tr["gw"][i, icu]), int(tr["ris"][i, icu])] for i in range(len(t))]
    save(fig, "fig10_sinr_failover_trace", "SINR, channel quality and ICU gateway/RIS decisions (MAHDRL-DDM, seed 100801, 30 s)",
         "trace_mahdrl_s0_100801_30s.npz", rows, ["time_s", "icu_min_sinr_db", "icu_median_sinr_db", "icu_gw_mode", "icu_ris_code"],
         "Combined worst case includes a scheduled primary-gateway outage; failover itself is causal and rule-based.")


# ------------------------------------------------------------------ 24-30. energy
def fig_energy():
    t30 = np.load(HERE / "trace_mahdrl_s0_100801_30s.npz"); t300 = np.load(HERE / "trace_mahdrl_s0_100801_300s.npz")
    meta = json.loads((HERE / "trace_mahdrl_s0_100801_30s.json").read_text())
    icu, beds, dt = meta["icu_ward"], meta["beds"], meta["dt_s"]
    fig, axs = plt.subplots(1, 3, figsize=(10.2, 2.8))
    inc = t30["rf_incident_uw"].mean(0); harv = t30["harv_uw"].mean(0); cons = t30["cons_uw"].mean(0)
    pid = np.arange(1, 111)
    axs[0].scatter(pid, inc, s=8, color=YELLOW, label="incident RF (charger ON)")
    axs[0].scatter(pid, harv, s=8, color=GREEN, label="harvested DC (after duty, rectenna, PMU)")
    axs[0].scatter(pid, cons, s=8, color=RED, label="sensor consumption")
    axs[0].set_yscale("log"); axs[0].set_xlabel("patient id (101-110 = ICU, shaded)"); axs[0].set_ylabel("power (uW)")
    axs[0].axvspan(100.5, 110.5, color="#eaf2fc", lw=0); axs[0].legend(fontsize=6.3, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=1)
    axs[0].set_title("(a) Power per patient (30 s mean)", fontsize=8.5)
    bal30 = (t30["harv_uw"] - t30["cons_uw"]).sum(0) * dt * 1e-6 * 1e3
    bal300 = (t300["harv_uw"] - t300["cons_uw"]).sum(0) * dt * 1e-6 * 1e3
    axs[1].bar(pid, bal300, color=np.where(bal300 >= 0, BLUE, RED), width=0.9)
    axs[1].axhline(0, color=INK2, lw=0.8)
    axs[1].set_xlabel("patient id"); axs[1].set_ylabel("harvested - consumed (mJ)")
    axs[1].set_title("(b) Net energy per patient, 300 s", fontsize=8.5)
    bat = t300["battery_j"]; tt = np.arange(1, bat.shape[0] + 1) * dt
    cap = 50.0
    axs[2].plot(tt, 1e3 * (cap - bat[:, icu * beds:(icu + 1) * beds].mean(1)), color=BLUE, label="ICU mean")
    axs[2].plot(tt, 1e3 * (cap - np.delete(bat, np.s_[icu * beds:(icu + 1) * beds], axis=1).mean(1)), color=AQUA, label="normal-ward mean")
    axs[2].plot(tt, 1e3 * (cap - bat.min(1)), color=RED, lw=1, label="most-drawn sensor")
    axs[2].set_xlabel("time (s)"); axs[2].set_ylabel("energy below full 50 J battery (mJ)"); axs[2].legend(fontsize=6.5)
    axs[2].set_title("(c) Battery drawdown over 300 s", fontsize=8.5)
    rows = [[int(p), float(inc[i]), float(harv[i]), float(cons[i]), float(bal30[i]), float(bal300[i])] for i, p in enumerate(pid)]
    save(fig, "fig11_energy_harvesting", "RF harvesting, consumption, per-patient balance and battery state (MAHDRL-DDM, seed 100801)",
         "trace_mahdrl_s0_100801_{30,300}s.npz", rows,
         ["patient", "incident_rf_uw_30s", "harvested_dc_uw_30s", "consumption_uw_30s", "balance_mj_30s", "balance_mj_300s"])

    # neutrality 30 vs 300 and exposure
    fig, axs = plt.subplots(1, 3, figsize=(10.2, 2.7))
    rows = []
    order = [c for c in ORDER if c != "random"]
    for i, c in enumerate(order):
        v = np.array([r["all_neutral_count"] for r in sel(c)])
        axs[0].scatter(v.mean(), i, s=26, color=BLUE if c == "mahdrl-ddm" else INK2, zorder=3)
        axs[0].text(v.mean() - 0.15, i, f"{v.mean():.2f} (min {v.min():.0f})", va="center", ha="right", fontsize=6.5)
        rows.append(["neutral_30s_cwc", c, float(v.mean()), float(v.min())])
    axs[0].set_xlim(102.5, 110.5); axs[0].axvline(110, color=INK2, ls="--", lw=0.8)
    axs[0].set_yticks(range(len(order)), [LABEL[c] for c in order]); axs[0].invert_yaxis()
    axs[0].set_xlabel("energy-neutral patients of 110"); axs[0].set_title("(a) Neutral patients, 30 s", fontsize=8.5)
    v30 = np.array([r["all_neutral_count"] for r in sel("mahdrl-ddm")]); v300 = np.array([r["all_neutral_count"] for r in sel("mahdrl-ddm", dur=300.0)])
    bins = np.arange(104.5, 111.5, 1)
    axs[1].hist(v30, bins=bins, color=NEUTRAL, label=f"30 s: mean {v30.mean():.2f}, min {v30.min():.0f}")
    axs[1].hist(v300, bins=bins, color=BLUE, alpha=0.85, label=f"300 s: mean {v300.mean():.2f}, min {v300.min():.0f}")
    axs[1].set_xlabel("energy-neutral patients of 110"); axs[1].set_ylabel("episodes (n = 90)"); axs[1].legend(fontsize=6.5)
    axs[1].set_title("(b) MAHDRL-DDM: 30 s vs 300 s", fontsize=8.5)
    rows += [["neutral_mahdrl", "30s", float(v30.mean()), float(v30.min())], ["neutral_mahdrl", "300s", float(v300.mean()), float(v300.min())]]
    for i, c in enumerate(order):
        v = np.array([r["rf_exposure_max_wm2"] for r in sel(c)])
        axs[2].barh(i, v.max(), height=0.62, color=BLUE if c == "mahdrl-ddm" else NEUTRAL)
        axs[2].text(v.max() * 1.1, i, f"{v.max():.4f}", va="center", fontsize=6.3)
        rows.append(["rf_exposure_max_wm2", c, float(v.max()), float(v.mean())])
    axs[2].axvline(10, color=RED, ls="--", lw=1); axs[2].text(9.8, 7.6, "ICNIRP public\nlimit 10 W/m2", ha="right", fontsize=6.3, color=RED)
    axs[2].set_xscale("log"); axs[2].set_xlim(0.05, 20)
    axs[2].set_yticks(range(len(order)), []); axs[2].invert_yaxis()
    axs[2].set_xlabel("modelled max aggregate exposure (W/m2)"); axs[2].set_title("(c) Modelled RF exposure", fontsize=8.5)
    save(fig, "fig12_energy_neutrality_exposure", "Energy neutrality at 30 s and 300 s, and modelled RF exposure",
         "episodes.csv", rows, ["metric", "controller_or_horizon", "value", "min_or_mean"])


# ------------------------------------------------------------------ 31-32. robustness and ablation
def fig_robustness_ablation():
    rob = FINAL["robustness_11_scenarios_30s"]
    sc = list(SCEN_LABEL)
    fig, axs = plt.subplots(1, 3, figsize=(10.2, 3.2), gridspec_kw={"width_ratios": [1.2, 1, 1]})
    rows = []
    for i, s in enumerate(sc):
        v = rob[s]
        col = BLUE if s != "combined_worst_case" else INK2
        axs[0].scatter(v["mean_return"], i, color=col, s=26, zorder=3)
        axs[0].text(v["mean_return"] - 0.12, i, f"{v['mean_return']:.2f}", va="center", ha="right", fontsize=6.5)
        axs[1].scatter(100 * v["mean_icu_pdr"], i, color=col, s=26, zorder=3)
        axs[1].text(99.905, i, f"{100 * v['mean_icu_pdr']:.3f}%, viol {v['icu_violations']}/{v['icu_pairs']}", va="center", fontsize=6.3)
        axs[2].scatter(v["avg_neutral"], i, color=col, s=26, zorder=3)
        axs[2].text(v["avg_neutral"] - 0.15, i, f"{v['avg_neutral']:.2f} (min {v['min_neutral']})", va="center", ha="right", fontsize=6.3)
        rows.append([s, v["mean_return"], v["mean_icu_pdr"], v["icu_violations"], v["icu_pairs"], v["avg_neutral"], v["min_neutral"]])
    axs[0].set_yticks(range(len(sc)), [SCEN_LABEL[s] for s in sc]); axs[0].invert_yaxis(); axs[0].set_xlim(-80.6, -75.4)
    axs[0].set_xlabel("mean return (higher is better)"); axs[0].set_title("(a) Mean return by scenario", fontsize=8.5)
    for ax in axs[1:]:
        ax.set_yticks(range(len(sc)), []); ax.invert_yaxis()
    from matplotlib.ticker import FormatStrFormatter
    axs[1].set_xlim(99.90, 100.01); axs[1].xaxis.set_major_formatter(FormatStrFormatter("%.2f"))
    axs[1].set_xticks([99.96, 99.98, 100.0])
    axs[1].set_xlabel("ICU PDR (%)"); axs[1].set_title("(b) ICU delivery and AoI violations", fontsize=8.5)
    axs[2].set_xlim(106.5, 110.4); axs[2].set_xlabel("energy-neutral patients of 110 (mean)"); axs[2].set_title("(c) Energy neutrality", fontsize=8.5)
    save(fig, "fig13_robustness", "MAHDRL-DDM in all 11 scenarios (30 s, 900 patient-episodes each)",
         "FINAL_VALIDATION_100801.json (robustness_11_scenarios_30s)", rows,
         ["scenario", "mean_return", "mean_icu_pdr", "icu_violations", "icu_pairs", "avg_neutral", "min_neutral"])

    ab = json.loads((ROOT / "outputs/mahdrl-5hz-final-20261225/ablation_99801_99830.json").read_text())
    names = {"full_mahdrl_ddm_v4": "Full MAHDRL-DDM", "single_ris": "Single RIS", "fixed_ris": "Fixed RIS code",
             "dqn_without_ddpg": "DQN without DDPG", "ddpg_without_adaptive_discrete": "DDPG without DQN",
             "hybrid_without_qmix": "Without QMIX (inference)", "without_lagrangian": "Without Lagrangian (inference)",
             "without_energy_projection": "Without energy projection", "fixed_charging": "Fixed charging duty",
             "no_gateway_redundancy": "No gateway redundancy"}
    keys = ["full_mahdrl_ddm_v4", "hybrid_without_qmix", "without_lagrangian", "single_ris", "fixed_ris", "fixed_charging",
            "dqn_without_ddpg", "ddpg_without_adaptive_discrete", "without_energy_projection", "no_gateway_redundancy"]
    fig, axs = plt.subplots(1, 3, figsize=(10.2, 3.0))
    rows = []
    for i, k in enumerate(keys):
        v = ab[k]
        col = BLUE if k == "full_mahdrl_ddm_v4" else NEUTRAL
        if v["mean_return"] > -95:
            axs[0].scatter(v["mean_return"], i, color=col if k == "full_mahdrl_ddm_v4" else INK2, s=26, zorder=3)
            axs[0].text(v["mean_return"] - 0.3, i, f"{v['mean_return']:.2f}", va="center", ha="right", fontsize=6.3)
        else:
            axs[0].text(-79.0, i, f"{v['mean_return']:.1f}  (off scale)", va="center", ha="right", fontsize=6.3, color=INK2)
        axs[1].barh(i, v["icu_violations"], height=0.62, color=col)
        axs[1].text(v["icu_violations"] + 3, i, f"{v['icu_violations']}/300", va="center", fontsize=6.3)
        axs[2].barh(i, v["mean_all_neutral"], height=0.62, color=col)
        axs[2].text(v["mean_all_neutral"] + 1, i, f"{v['mean_all_neutral']:.1f}", va="center", fontsize=6.3)
        rows.append([k, v["mean_return"], v["icu_violations"], v["icu_pairs"], v["mean_icu_pdr"], v["mean_all_neutral"]])
    axs[0].set_yticks(range(len(keys)), [names[k] for k in keys]); axs[0].invert_yaxis()
    axs[0].set_xlim(-91, -78.5); axs[0].set_xlabel("mean return (higher is better)")
    axs[0].set_title("(a) Return", fontsize=8.5)
    for ax in axs[1:]:
        ax.set_yticks(range(len(keys)), []); ax.invert_yaxis()
    axs[1].set_xlabel("ICU patient-episodes with peak AoI > 0.5 s"); axs[1].set_xscale("symlog", linthresh=1); axs[1].set_xlim(0, 1500)
    axs[1].set_title("(b) ICU AoI violations", fontsize=8.5)
    axs[2].set_xlabel("energy-neutral patients of 110"); axs[2].set_xlim(0, 125); axs[2].set_title("(c) Energy neutrality", fontsize=8.5)
    for ax in axs:
        ax.set_ylim(len(keys) - 0.5, -0.5)
    save(fig, "fig14_ablation", "Ablation study (historical, inference-time switches on training seed 0, seeds 99801-99830)",
         "outputs/mahdrl-5hz-final-20261225/ablation_99801_99830.json", rows,
         ["variant", "mean_return", "icu_violations", "icu_pairs", "mean_icu_pdr", "mean_all_neutral"],
         "Run before the final channel/environment/controller changes; QMIX and Lagrangian act only in training, so their rows equal the full model.")


# ------------------------------------------------------------------ 33. independent simulation comparison
def fig_crosscheck():
    d = json.loads((ROOT / "outputs/version3-20261225/three_way_ble_97421_97450.json").read_text())
    impl = [("native_ns3_44_custom_ble_ll", "ns-3.44"), ("standalone_cpp17_ble_ll", "C++17"), ("python_ble_ll", "Python")]
    mets = [("retransmissions", "retransmissions (30 seeds)"), ("icu_harv_med_uw", "ICU median harvest (uW)"),
            ("icu_cons_med_uw", "ICU median consumption (uW)"), ("max_icu_peak_s", "max ICU peak AoI (s)")]
    fig, axs = plt.subplots(1, 4, figsize=(10.2, 2.3))
    fig.subplots_adjust(wspace=0.35)
    rows = []
    for ax, (k, lab) in zip(axs, mets):
        vals = [d[i][k] for i, _ in impl]
        ax.bar(range(3), vals, color=[AQUA, ORANGE, BLUE], width=0.6)
        for j, v in enumerate(vals):
            ax.text(j, v, f"{v:g}", ha="center", va="bottom", fontsize=6.5)
        ax.set_xticks(range(3), [n for _, n in impl], fontsize=7.5); ax.set_title(lab, fontsize=8)
        rows += [[k, n, d[i][k]] for i, n in impl]
    axs[0].set_ylabel("value")
    save(fig, "fig15_independent_simulation_crosscheck", "Three independent BLE link-layer implementations (internal stage C model, seeds 97421-97450)",
         "outputs/version3-20261225/three_way_ble_97421_97450.json", rows, ["metric", "implementation", "value"],
         "Cross-check of the earlier stage C BLE model, not of the final ble_link_v4 model.")


def main():
    fig_topology(); fig_architecture(); fig_training(); fig_controllers(); fig_communication()
    fig_ris_gateway(); fig_energy(); fig_robustness_ablation(); fig_crosscheck()
    with open(HERE / "figure_manifest.json", "w") as fh:
        json.dump(INDEX, fh, indent=2)
    print(len(INDEX), "figures")


if __name__ == "__main__":
    main()
