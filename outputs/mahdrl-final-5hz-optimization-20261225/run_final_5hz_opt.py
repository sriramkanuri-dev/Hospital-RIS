"""MAHDRL Final Exact-5-Hz Optimization Evaluation — Strictly Unseen Seeds 99901-99930."""
from __future__ import annotations

import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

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
CKPT_ROOT = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"
OUT = ROOT / "outputs/mahdrl-final-5hz-optimization-20261225"
FINAL_SEEDS = list(range(99901, 99931))
EP_DURATION_S = 30.0
WORKERS = 10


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
    a.load_state_dict(torch.load(CKPT_ROOT / f"hz5-{name}-s{seed}/final.pt", map_location="cpu", weights_only=False))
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
        s["icu_generated"] = int(np.sum(env.ble.generated[100:110]))
        s["norm_generated"] = int(np.sum(env.ble.generated[:100]))
        s["seed"] = ep_seed; s["train_seed"] = seed; s["return"] = float(total_r)
        rows.append(s)
    return label, scenario, seed, rows


def agg(rows):
    rets = [r["return"] for r in rows]
    n_ep = len(rows); viols = sum(r["icu_violations"] for r in rows); pairs = n_ep * 10
    return {
        "n_episodes": n_ep,
        "icu_generated_per_ep": int(rows[0]["icu_generated"]),
        "norm_generated_per_ep": int(rows[0]["norm_generated"]),
        "mean_return": round(float(np.mean(rets)), 4),
        "std_return": round(float(np.std(rets, ddof=1)) if n_ep > 1 else 0.0, 4),
        "icu_violations": int(viols), "icu_pairs": int(pairs),
        "icu_violation_rate_pct": round(100.0 * viols / max(1, pairs), 3),
        "mean_icu_pdr": round(float(np.mean([r["icu_pdr"] for r in rows])), 6),
        "mean_all_neutral": round(float(np.mean([r["all_neutral_count"] for r in rows])), 2),
        "min_all_neutral": int(np.min([r["all_neutral_count"] for r in rows])),
        "mean_gw_handovers": round(float(np.mean([r["total_gw_handovers"] for r in rows])), 2),
        "mean_ris_switches": round(float(np.mean([r["total_ris_switches"] for r in rows])), 2),
        "mean_duty": round(float(np.mean([r["mean_duty"] for r in rows])), 4),
        "mean_tx_dbm": round(float(np.mean([r["mean_tx_dbm"] for r in rows])), 3),
        "max_tx_dbm": round(float(np.max([r["max_tx_dbm"] for r in rows])), 3),
        "rf_exposure_max_wm2": round(float(np.max([r["rf_exposure_max_wm2"] for r in rows])), 4),
        "all_rf_compliant": bool(all(r["rf_exposure_compliant"] for r in rows)),
        "max_ledger_residual_j": float(np.max([r["max_ledger_residual_j"] for r in rows])),
        "all_conservation_ok": bool(all(r["conservation_ok"] for r in rows)),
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
    ctx = mp.get_context("spawn")
    algos = ["dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm-v4"]
    order = ["random", "fixed", "heuristic", "greedy"] + algos

    tasks_cwc = [(n, "combined_worst_case", 0) for n in ("random", "fixed", "heuristic", "greedy")]
    for n in algos:
        for s in (0, 1, 2): tasks_cwc.append((n, "combined_worst_case", s))
    print(f"[Phase A] {len(tasks_cwc)} runs on strictly unseen 99901-99930 (exact 5 Hz)...", flush=True)
    by_ctrl = {}
    with ctx.Pool(WORKERS) as pool:
        for lbl, _sc, _s, rows in pool.imap_unordered(eval_task, tasks_cwc):
            by_ctrl.setdefault(lbl, []).extend(rows)

    ctrl_summary = {k: agg(by_ctrl[k]) for k in order}
    comps = {f"mahdrl_vs_{k}": paired_stats(by_ctrl["mahdrl-ddm-v4"], by_ctrl[k]) for k in order[:-1]}
    p_items = sorted(comps.items(), key=lambda kv: kv[1]["p_value"])
    m, rmax = len(p_items), 0.0
    for idx, (k, v) in enumerate(p_items):
        adj = min(1.0, (m - idx) * v["p_value"]); rmax = max(rmax, adj)
        comps[k]["p_holm"] = rmax; comps[k]["significant_005"] = bool(rmax < 0.05)

    per_seed = {}
    for s in (0, 1, 2):
        per_seed[f"s{s}"] = agg([r for r in by_ctrl["mahdrl-ddm-v4"] if r["train_seed"] == s])

    (OUT / "eval_combined_worst_case_99901_99930.json").write_text(json.dumps({
        "config": "configs/version4/hospital_v4_5charger.json",
        "traffic": "EXACT 5.0 Hz ICU (1500) + EXACT 1.0 Hz normal (3000) = 4500 pkts/30s",
        "chargers_total": 55,
        "eval_seeds": "99901-99930 (strictly unseen independent test set)",
        "controllers": ctrl_summary,
        "mahdrl_per_seed": per_seed,
        "statistical_comparisons": comps,
    }, indent=2))
    print("\n=== EXACT 5 Hz FINAL (99901-99930) ===", flush=True)
    for k in order:
        c = ctrl_summary[k]
        print(f"  {k:18s} ret={c['mean_return']:7.2f} viol={c['icu_violations']:3d}/{c['icu_pairs']:<3d} pdr={c['mean_icu_pdr']:.4f} neut={c['mean_all_neutral']:5.1f}/110 (min {c['min_all_neutral']:3d}) ho={c['mean_gw_handovers']:5.1f} ris={c['mean_ris_switches']:5.1f}", flush=True)
    print("Per-seed MAHDRL:", {k: (v["mean_return"], v["icu_violations"], v["mean_icu_pdr"], v["mean_all_neutral"]) for k, v in per_seed.items()}, flush=True)
    print(f"Stats vs DQN: {comps['mahdrl_vs_dqn']}", flush=True)
    print(f"Stats vs DDPG: {comps['mahdrl_vs_ddpg']}", flush=True)

    tasks_sc = [("mahdrl-ddm-v4", sc, s) for sc in SCENARIOS_V4 for s in (0, 1, 2)]
    print(f"\n[Phase B] {len(tasks_sc)} scenario runs (all 3 seeds)...", flush=True)
    by_sc = {}
    with ctx.Pool(WORKERS) as pool:
        for _lbl, sc, _s, rows in pool.imap_unordered(eval_task, tasks_sc):
            by_sc.setdefault(sc, []).extend(rows)
    sc_out = {sc: {"mahdrl-ddm-v4": agg(by_sc[sc])} for sc in SCENARIOS_V4}
    (OUT / "scenario_robustness_99901_99930.json").write_text(json.dumps(sc_out, indent=2))
    for sc in SCENARIOS_V4:
        c = sc_out[sc]["mahdrl-ddm-v4"]
        print(f"  {sc:24s} ret={c['mean_return']:7.2f} viol={c['icu_violations']:3d}/{c['icu_pairs']:<3d} pdr={c['mean_icu_pdr']:.4f} neut={c['mean_all_neutral']:5.1f}/110 (min {c['min_all_neutral']:3d})", flush=True)
    print(f"\nDONE in {time.monotonic()-t0:.1f}s -> {OUT}", flush=True)


if __name__ == "__main__":
    main()
