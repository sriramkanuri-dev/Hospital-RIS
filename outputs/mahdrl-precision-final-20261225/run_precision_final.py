"""MAHDRL Final Precision Independent Evaluation — Strictly Unseen Seeds 99601-99630.

Reuses the fairly retrained checkpoints from outputs/mahdrl-constrained-final-20261225/trained/
under the exact unchanged 5-charger warm-standby-failover environment and common reward.
Applies the minimal causal precision corrections in MAHDRLDDMV4Agent:
  - RIS/GW switching hysteresis (0.60 RIS / 0.45 GW Q-margin; immediate failover on mask)
  - Causal observed-SINR TX safeguard (ICU <18 dB -> +4 dBm; normal <12 dB -> >= 0 dBm)
  - 0.48x obstruction margin on ward-mean ON-time harvest in energy-balance projection
"""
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
CKPT_ROOT = ROOT / "outputs/mahdrl-constrained-final-20261225/trained"
OUT = ROOT / "outputs/mahdrl-precision-final-20261225"
FINAL_SEEDS = list(range(99601, 99631))
EP_DURATION_S = 30.0
WORKERS = 10


def build_agent(name: str, seed: int, obs_dim: int, n_agents: int):
    if name == "random":
        return RandomController(n_agents, seed=seed)
    if name == "fixed":
        return FixedBestController(n_agents)
    if name == "heuristic":
        return AdaptivePhysicsHeuristic(n_agents)
    if name == "greedy":
        return GreedyChannelAwareController(n_agents)
    if name == "dqn":
        a = DQNAgentV4(obs_dim, n_agents, seed=seed)
    elif name == "ddpg":
        a = DDPGAgentV4(obs_dim, n_agents, seed=seed)
    elif name == "qmix":
        a = QMIXAgentV4(obs_dim, n_agents, seed=seed)
    elif name == "dueling-per-dqn":
        a = DuelingPERDQNAgentV4(obs_dim, n_agents, seed=seed)
    elif name == "mahdrl-ddm-v4":
        a = MAHDRLDDMV4Agent(obs_dim, n_agents, seed=seed, energy_projection=True, use_lagrangian=True)
    else:
        raise ValueError(name)
    ckpt = CKPT_ROOT / f"cf-{name}-s{seed}/final.pt"
    a.load_state_dict(torch.load(ckpt, map_location="cpu", weights_only=False))
    return a


def eval_task(task: tuple[str, str, int]) -> tuple[str, str, int, list[dict]]:
    label, scenario, seed = task
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG_5CH, scenario=scenario, episode_duration_s=EP_DURATION_S)
    agent = build_agent(label, seed, env.agent_obs_dim, env.n_agents)
    rows = []
    for ep_seed in FINAL_SEEDS:
        obs, info = env.reset(seed=ep_seed)
        if hasattr(agent, "prev_duty"):
            agent.prev_duty[:] = 0.85
        mask = info["action_mask"]
        total_r = 0.0
        t_inf = 0.0
        done = False
        while not done:
            t0 = time.perf_counter()
            d, c = agent.act(obs, mask, greedy=True)
            t_inf += (time.perf_counter() - t0) * 1000.0
            obs, r, term, trunc, info = env.step(d, c)
            mask = info["action_mask"]
            total_r += r
            done = term or trunc
        s = env.episode_summary()
        harv_uw = (env.ledger.stored_j + env.ledger.overflow_discarded_j) / env.duration_s * 1e6
        cons_uw = env.ledger.total_demand_j() / env.duration_s * 1e6
        s["worst_bed_deficit_uw"] = round(float(np.max(cons_uw - harv_uw)), 3)
        s["seed"] = ep_seed
        s["train_seed"] = seed
        s["return"] = float(total_r)
        s["inf_ms_per_step"] = t_inf / max(1, env.max_steps)
        rows.append(s)
    return label, scenario, seed, rows


def agg(rows: list[dict]) -> dict:
    rets = [r["return"] for r in rows]
    n_ep = len(rows)
    viols = sum(r["icu_violations"] for r in rows)
    pairs = n_ep * 10
    return {
        "n_episodes": n_ep,
        "mean_return": round(float(np.mean(rets)), 4),
        "std_return": round(float(np.std(rets, ddof=1)) if n_ep > 1 else 0.0, 4),
        "mean_icu_aoi_s": round(float(np.mean([r["icu_mean_aoi_s"] for r in rows])), 4),
        "max_icu_peak_s": round(float(np.max([r["icu_max_peak_s"] for r in rows])), 4),
        "icu_violations": int(viols),
        "icu_pairs": int(pairs),
        "icu_violation_rate_pct": round(100.0 * viols / max(1, pairs), 3),
        "mean_icu_pdr": round(float(np.mean([r["icu_pdr"] for r in rows])), 6),
        "min_icu_pdr": round(float(np.min([r["icu_pdr"] for r in rows])), 6),
        "mean_gw_handovers": round(float(np.mean([r["total_gw_handovers"] for r in rows])), 2),
        "mean_ris_switches": round(float(np.mean([r["total_ris_switches"] for r in rows])), 2),
        "mean_all_neutral": round(float(np.mean([r["all_neutral_count"] for r in rows])), 2),
        "min_all_neutral": int(np.min([r["all_neutral_count"] for r in rows])),
        "worst_bed_deficit_uw": round(float(np.max([r["worst_bed_deficit_uw"] for r in rows])), 2),
        "mean_duty": round(float(np.mean([r["mean_duty"] for r in rows])), 4),
        "mean_tx_dbm": round(float(np.mean([r["mean_tx_dbm"] for r in rows])), 3),
        "max_tx_dbm": round(float(np.max([r["max_tx_dbm"] for r in rows])), 3),
        "rf_exposure_max_wm2": round(float(np.max([r["rf_exposure_max_wm2"] for r in rows])), 4),
        "all_rf_compliant": bool(all(r["rf_exposure_compliant"] for r in rows)),
        "max_ledger_residual_j": float(np.max([r["max_ledger_residual_j"] for r in rows])),
        "all_conservation_ok": bool(all(r["conservation_ok"] for r in rows)),
        "mean_inf_ms_per_step": round(float(np.mean([r["inf_ms_per_step"] for r in rows])), 4),
    }


def paired_stats(hyb_rows: list[dict], base_rows: list[dict]) -> dict:
    def by_ep(rs):
        d = {}
        for r in rs:
            d.setdefault(r["seed"], []).append(r["return"])
        return np.array([np.mean(d[s]) for s in FINAL_SEEDS], dtype=np.float64)
    a, b = by_ep(hyb_rows), by_ep(base_rows)
    diff = a - b
    rng = np.random.default_rng(2026)
    boots = rng.choice(diff, size=(5000, len(diff)), replace=True).mean(axis=1)
    ci_l, ci_h = np.percentile(boots, [2.5, 97.5])
    sd = float(np.std(diff, ddof=1))
    d_eff = float(np.mean(diff) / sd) if sd > 1e-12 else 0.0
    if np.allclose(diff, 0.0):
        stat_v, p_v = 0.0, 1.0
    else:
        w = stats.wilcoxon(diff)
        stat_v, p_v = float(w.statistic), float(w.pvalue)
    return {
        "mean_diff": round(float(np.mean(diff)), 4),
        "ci95_low": round(float(ci_l), 4),
        "ci95_high": round(float(ci_h), 4),
        "cohens_d": round(d_eff, 4),
        "wilcoxon_stat": stat_v,
        "p_value": p_v,
    }


def main():
    t0 = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)
    ctx = mp.get_context("spawn")

    tasks_cwc = [(name, "combined_worst_case", 0) for name in ("random", "fixed", "heuristic", "greedy")]
    for name in ("dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm-v4"):
        for s in (0, 1, 2):
            tasks_cwc.append((name, "combined_worst_case", s))
    print(f"[Phase A] {len(tasks_cwc)} runs on strictly unseen 99601-99630...", flush=True)
    by_ctrl: dict[str, list[dict]] = {}
    with ctx.Pool(WORKERS) as pool:
        for label, _sc, _s, rows in pool.imap_unordered(eval_task, tasks_cwc):
            by_ctrl.setdefault(label, []).extend(rows)

    order = ["random", "fixed", "heuristic", "greedy", "dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm-v4"]
    ctrl_summary = {k: agg(by_ctrl[k]) for k in order}
    comps = {f"mahdrl_vs_{k}": paired_stats(by_ctrl["mahdrl-ddm-v4"], by_ctrl[k]) for k in order[:-1]}
    p_items = sorted(comps.items(), key=lambda kv: kv[1]["p_value"])
    m, rmax = len(p_items), 0.0
    for idx, (k, v) in enumerate(p_items):
        adj = min(1.0, (m - idx) * v["p_value"])
        rmax = max(rmax, adj)
        comps[k]["p_holm"] = rmax
        comps[k]["significant_005"] = bool(rmax < 0.05)

    (OUT / "eval_combined_worst_case_99601_99630.json").write_text(json.dumps({
        "config": "configs/version4/hospital_v4_5charger.json",
        "eval_seeds": "99601-99630 (strictly unseen independent test set)",
        "controllers": ctrl_summary,
        "statistical_comparisons": comps,
    }, indent=2))
    print("\n=== COMBINED WORST CASE (99601-99630) ===", flush=True)
    for k in order:
        c = ctrl_summary[k]
        print(f"  {k:18s} ret={c['mean_return']:7.2f} viol={c['icu_violations']:3d}/{c['icu_pairs']:<3d} pdr={c['mean_icu_pdr']:.4f} neut={c['mean_all_neutral']:5.1f}/110 (min {c['min_all_neutral']:3d}) ho={c['mean_gw_handovers']:5.1f} ris={c['mean_ris_switches']:6.1f}", flush=True)

    # All 11 robustness scenarios across ALL 3 training seeds
    tasks_sc = [("mahdrl-ddm-v4", sc, s) for sc in SCENARIOS_V4 for s in (0, 1, 2)]
    print(f"\n[Phase B] {len(tasks_sc)} scenario runs (all 3 seeds)...", flush=True)
    by_sc: dict[str, list[dict]] = {}
    with ctx.Pool(WORKERS) as pool:
        for _lbl, sc, _s, rows in pool.imap_unordered(eval_task, tasks_sc):
            by_sc.setdefault(sc, []).extend(rows)
    sc_out = {sc: {"mahdrl-ddm-v4": agg(by_sc[sc])} for sc in SCENARIOS_V4}
    (OUT / "scenario_robustness_99601_99630.json").write_text(json.dumps(sc_out, indent=2))
    for sc in SCENARIOS_V4:
        c = sc_out[sc]["mahdrl-ddm-v4"]
        print(f"  {sc:24s} ret={c['mean_return']:7.2f} viol={c['icu_violations']:3d}/{c['icu_pairs']:<3d} pdr={c['mean_icu_pdr']:.4f} neut={c['mean_all_neutral']:5.1f}/110 (min {c['min_all_neutral']:3d})", flush=True)

    print(f"\nDONE in {time.monotonic() - t0:.1f}s -> {OUT}", flush=True)


if __name__ == "__main__":
    main()
