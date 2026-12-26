"""Generate coordinate-derived Ward 11 topology & RF charging map + 99701-99730 eval."""
from __future__ import annotations

import json
import math
import multiprocessing as mp
import sys
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import torch
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wardrl.version4 import (
    AdaptivePhysicsHeuristic,
    DDPGAgentV4,
    DQNAgentV4,
    DuelingPERDQNAgentV4,
    FixedBestController,
    GreedyChannelAwareController,
    HospitalV4Env,
    MAHDRLDDMV4Agent,
    QMIXAgentV4,
    RandomController,
    SCENARIOS_V4,
)

CFG_5CH = ROOT / "configs/version4/hospital_v4_5charger.json"
CKPT_ROOT = ROOT / "outputs/mahdrl-constrained-final-20261225/trained"
OUT = ROOT / "outputs/mahdrl-system-audit-20261225"
FIG = OUT / "figures"
FINAL_SEEDS = list(range(99701, 99731))
EP_DURATION_S = 30.0
WORKERS = 10


def plot_topology():
    FIG.mkdir(parents=True, exist_ok=True)
    env = HospitalV4Env(config_path=CFG_5CH, scenario="stationary", episode_duration_s=5.0)
    env.reset(seed=1)
    ch = env.channel
    beds = ch.base_bed_pos

    # Compute aggregate power density field across ward floor (z = 0.9 m bed height)
    xs = np.linspace(0.0, 12.0, 121)
    ys = np.linspace(0.0, 6.0, 61)
    gx, gy = np.meshgrid(xs, ys)
    s_field = np.zeros_like(gx)
    for c_pos in ch.charger_pos:
        d = np.sqrt((gx - c_pos[0]) ** 2 + (gy - c_pos[1]) ** 2 + (0.9 - c_pos[2]) ** 2)
        d = np.maximum(d, 0.75)
        s_field += 0.90 * ch.eirp_w / (4.0 * math.pi * d * d)

    fig, ax = plt.subplots(figsize=(9.5, 4.8))
    im = ax.imshow(s_field, extent=[0, 12, 0, 6], origin="lower", cmap="YlOrRd", alpha=0.65, aspect="equal")
    plt.colorbar(im, ax=ax, label="Aggregate RF Power Density @ duty=0.90 (W/m²)")
    ax.scatter(beds[:, 0], beds[:, 1], s=110, c="#1f77b4", edgecolors="white", zorder=5, label="ICU Beds (P101–P110)")
    for i, b in enumerate(beds):
        ax.text(b[0], b[1] + 0.25, f"P{101+i}", ha="center", va="bottom", fontsize=7.5, fontweight="bold")
    ax.scatter(ch.charger_pos[:, 0], ch.charger_pos[:, 1], s=100, marker="^", c="black", zorder=6, label="RF Chargers (CHG0–CHG4, z=1.9 m)")
    ax.scatter([ch.gw_primary[0]], [ch.gw_primary[1]], s=140, marker="s", c="green", zorder=6, label="Primary BLE GW (z=2.8 m)")
    ax.scatter([ch.gw_backup[0]], [ch.gw_backup[1]], s=140, marker="s", c="purple", zorder=6, label="Backup BLE GW (z=2.8 m)")
    ax.plot([4.0, 8.0], [0.1, 0.1], color="cyan", linewidth=5, label="RIS Panels (2x512, 2-bit)")
    ax.plot([4.0, 8.0], [5.9, 5.9], color="cyan", linewidth=5)
    ax.set_xlim(0, 12); ax.set_ylim(0, 6)
    ax.set_xlabel("Ward X Position (m)"); ax.set_ylabel("Ward Y Position (m)")
    ax.set_title("Ward 11 ICU Actual Implemented Topology & Aggregate RF Power Density Map")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=3, fontsize=8)
    for ext in ("png", "svg", "pdf"):
        fig.savefig(FIG / f"fig_ward11_topology_and_rf.{ext}", dpi=220, bbox_inches="tight")
    plt.close(fig)


def build_agent(name: str, seed: int, obs_dim: int, n_agents: int):
    if name == "random": return RandomController(n_agents, seed=seed)
    if name == "fixed": return FixedBestController(n_agents)
    if name == "heuristic": return AdaptivePhysicsHeuristic(n_agents)
    if name == "greedy": return GreedyChannelAwareController(n_agents)
    if name == "dqn": a = DQNAgentV4(obs_dim, n_agents, seed=seed)
    elif name == "ddpg": a = DDPGAgentV4(obs_dim, n_agents, seed=seed)
    elif name == "qmix": a = QMIXAgentV4(obs_dim, n_agents, seed=seed)
    elif name == "dueling-per-dqn": a = DuelingPERDQNAgentV4(obs_dim, n_agents, seed=seed)
    elif name == "mahdrl-ddm-v4": a = MAHDRLDDMV4Agent(obs_dim, n_agents, seed=seed, energy_projection=True, use_lagrangian=True)
    else: raise ValueError(name)
    a.load_state_dict(torch.load(CKPT_ROOT / f"cf-{name}-s{seed}/final.pt", map_location="cpu", weights_only=False))
    return a


def eval_task(task):
    label, scenario, seed = task
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG_5CH, scenario=scenario, episode_duration_s=EP_DURATION_S)
    agent = build_agent(label, seed, env.agent_obs_dim, env.n_agents)
    rows = []
    for ep_seed in FINAL_SEEDS:
        obs, info = env.reset(seed=ep_seed)
        if hasattr(agent, "prev_duty"): agent.prev_duty[:] = 0.85
        mask = info["action_mask"]; total_r = 0.0; done = False
        while not done:
            d, c = agent.act(obs, mask, greedy=True)
            obs, r, term, trunc, info = env.step(d, c)
            mask = info["action_mask"]; total_r += r; done = term or trunc
        s = env.episode_summary()
        s["seed"] = ep_seed; s["train_seed"] = seed; s["return"] = float(total_r)
        rows.append(s)
    return label, scenario, seed, rows


def agg(rows):
    rets = [r["return"] for r in rows]
    n_ep = len(rows); viols = sum(r["icu_violations"] for r in rows); pairs = n_ep * 10
    return {
        "n_episodes": n_ep,
        "mean_return": round(float(np.mean(rets)), 4),
        "std_return": round(float(np.std(rets, ddof=1)) if n_ep > 1 else 0.0, 4),
        "icu_violations": int(viols), "icu_pairs": int(pairs),
        "icu_violation_rate_pct": round(100.0 * viols / max(1, pairs), 3),
        "mean_icu_pdr": round(float(np.mean([r["icu_pdr"] for r in rows])), 6),
        "mean_all_neutral": round(float(np.mean([r["all_neutral_count"] for r in rows])), 2),
        "min_all_neutral": int(np.min([r["all_neutral_count"] for r in rows])),
        "mean_gw_handovers": round(float(np.mean([r["total_gw_handovers"] for r in rows])), 2),
        "mean_ris_switches": round(float(np.mean([r["total_ris_switches"] for r in rows])), 2),
        "max_ledger_residual_j": float(np.max([r["max_ledger_residual_j"] for r in rows])),
        "rf_exposure_max_wm2": round(float(np.max([r["rf_exposure_max_wm2"] for r in rows])), 4),
    }


def paired_stats(hyb_rows, base_rows):
    def by_ep(rs):
        d = {}
        for r in rs: d.setdefault(r["seed"], []).append(r["return"])
        return np.array([np.mean(d[s]) for s in FINAL_SEEDS], dtype=np.float64)
    diff = by_ep(hyb_rows) - by_ep(base_rows)
    rng = np.random.default_rng(2026)
    ci_l, ci_h = np.percentile(rng.choice(diff, size=(5000, len(diff)), replace=True).mean(axis=1), [2.5, 97.5])
    sd = float(np.std(diff, ddof=1))
    d_eff = float(np.mean(diff) / sd) if sd > 1e-12 else 0.0
    w = stats.wilcoxon(diff) if not np.allclose(diff, 0.0) else None
    return {"mean_diff": round(float(np.mean(diff)), 4), "ci95_low": round(float(ci_l), 4),
            "ci95_high": round(float(ci_h), 4), "cohens_d": round(d_eff, 4),
            "p_value": float(w.pvalue) if w else 1.0}


def main():
    t0 = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)
    plot_topology()
    print("Saved coordinate-derived topology map -> figures/fig_ward11_topology_and_rf.*", flush=True)

    ctx = mp.get_context("spawn")
    tasks = [(n, "combined_worst_case", 0) for n in ("random", "fixed", "heuristic", "greedy")]
    for n in ("dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm-v4"):
        for s in (0, 1, 2):
            tasks.append((n, "combined_worst_case", s))
    by_ctrl = {}
    with ctx.Pool(WORKERS) as pool:
        for lbl, _sc, _s, rows in pool.imap_unordered(eval_task, tasks):
            by_ctrl.setdefault(lbl, []).extend(rows)
    order = ["random", "fixed", "heuristic", "greedy", "dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm-v4"]
    ctrl_summary = {k: agg(by_ctrl[k]) for k in order}
    comps = {f"mahdrl_vs_{k}": paired_stats(by_ctrl["mahdrl-ddm-v4"], by_ctrl[k]) for k in order[:-1]}
    p_items = sorted(comps.items(), key=lambda kv: kv[1]["p_value"])
    m, rmax = len(p_items), 0.0
    for idx, (k, v) in enumerate(p_items):
        adj = min(1.0, (m - idx) * v["p_value"]); rmax = max(rmax, adj)
        comps[k]["p_holm"] = rmax; comps[k]["significant_005"] = bool(rmax < 0.05)

    (OUT / "eval_combined_worst_case_99701_99730.json").write_text(json.dumps({
        "config": "configs/version4/hospital_v4_5charger.json",
        "eval_seeds": "99701-99730 (strictly unseen independent test set)",
        "controllers": ctrl_summary,
        "statistical_comparisons": comps,
    }, indent=2))
    print("\n=== COMBINED WORST CASE (99701-99730) ===", flush=True)
    for k in order:
        c = ctrl_summary[k]
        print(f"  {k:18s} ret={c['mean_return']:7.2f} viol={c['icu_violations']:3d}/{c['icu_pairs']:<3d} pdr={c['mean_icu_pdr']:.4f} neut={c['mean_all_neutral']:5.1f}/110 (min {c['min_all_neutral']:3d}) ho={c['mean_gw_handovers']:5.1f} ris={c['mean_ris_switches']:5.1f}", flush=True)
    print(f"DONE in {time.monotonic()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
