"""Final Precision Validation on strictly unseen seeds 100701-100730.
- 30 s combined_worst_case: all 9 controllers (3 training seeds for learning algorithms)
- Holm-Bonferroni paired comparisons (n = 30, alpha = 0.05)
- 300 s sustained combined_worst_case: MAHDRL-DDM-V4 (3 training seeds x 30 eval seeds = 9,900 obs)
- All 11 robustness scenarios (30 s, MAHDRL-DDM-V4, 3 training seeds x 30 eval seeds = 990 eps)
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
)
from wardrl.version4.env_v4 import SCENARIOS_V4

CFG = ROOT / "configs/version4/hospital_v4_5charger.json"
CK = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"
OUT = ROOT / "outputs/mahdrl-final-precision-20261225"
FINAL_SEEDS = list(range(100701, 100731))
WORKERS = 12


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
    a.load_state_dict(torch.load(CK / f"hz5-{name}-s{seed}/final.pt", map_location="cpu", weights_only=False))
    return a


def run_one(args: tuple[str, int, int, float, str]) -> dict:
    name, ts, es, dur, scen = args
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG, scenario=scen, episode_duration_s=dur)
    a = build_agent(name, ts, env.agent_obs_dim, env.n_agents)
    obs, info = env.reset(seed=es)
    if hasattr(a, "prev_duty"): a.prev_duty[:] = 0.85
    mask = info["action_mask"]; total_r = 0.0; done = False
    while not done:
        d, c = a.act(obs, mask, greedy=True)
        obs, r, t, tr, info = env.step(d, c)
        mask = info["action_mask"]; total_r += r; done = t or tr
    s = env.episode_summary()
    s.update({
        "ctrl": name, "ts": ts, "es": es, "dur": dur, "scen": scen, "return": float(total_r),
        "unserved_j": float(np.sum(env.ledger.unserved_demand_j)),
    })
    return s


def agg(rows: list[dict]) -> dict:
    neuts = [r["all_neutral_count"] for r in rows]
    return {
        "n_episodes": len(rows),
        "mean_return": round(float(np.mean([r["return"] for r in rows])), 4),
        "std_return": round(float(np.std([r["return"] for r in rows], ddof=1)) if len(rows) > 1 else 0.0, 4),
        "avg_neutral": round(float(np.mean(neuts)), 2),
        "min_neutral": int(np.min(neuts)),
        "neg_obs": int(sum(110 - x for x in neuts)),
        "icu_violations": int(sum(r["icu_violations"] for r in rows)),
        "icu_pairs": len(rows) * 10,
        "mean_icu_pdr": round(float(np.mean([r["icu_pdr"] for r in rows])), 6),
        "mean_gw_handovers": round(float(np.mean([r["total_gw_handovers"] for r in rows])), 2),
        "mean_ris_switches": round(float(np.mean([r["total_ris_switches"] for r in rows])), 2),
        "total_unserved_j": float(np.sum([r["unserved_j"] for r in rows])),
        "max_ledger_residual_j": float(np.max([r["max_ledger_residual_j"] for r in rows])),
        "rf_exposure_max_wm2": round(float(np.max([r["rf_exposure_max_wm2"] for r in rows])), 4),
    }


def paired_stats(hyb_rows: list[dict], base_rows: list[dict]) -> dict:
    def by_ep(rs):
        d = {}
        for r in rs: d.setdefault(r["es"], []).append(r["return"])
        return np.array([np.mean(d[s]) for s in FINAL_SEEDS], dtype=np.float64)
    diff = by_ep(hyb_rows) - by_ep(base_rows)
    rng = np.random.default_rng(2026)
    ci_l, ci_h = np.percentile(rng.choice(diff, size=(5000, len(diff)), replace=True).mean(axis=1), [2.5, 97.5])
    sd = float(np.std(diff, ddof=1))
    d_eff = float(np.mean(diff) / sd) if sd > 1e-12 else 0.0
    w = stats.wilcoxon(diff) if not np.allclose(diff, 0.0) else None
    return {
        "mean_diff": round(float(np.mean(diff)), 4),
        "ci95_low": round(float(ci_l), 4),
        "ci95_high": round(float(ci_h), 4),
        "cohens_d": round(d_eff, 4),
        "p_value": float(w.pvalue) if w else 1.0,
    }


def main():
    t0 = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)
    ctx = mp.get_context("spawn")
    algos = ["dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm-v4"]
    order = ["random", "fixed", "heuristic", "greedy"] + algos

    t30 = [(n, 0, es, 30.0, "combined_worst_case") for n in ("random", "fixed", "heuristic", "greedy") for es in FINAL_SEEDS]
    t30 += [(n, ts, es, 30.0, "combined_worst_case") for n in algos for ts in (0, 1, 2) for es in FINAL_SEEDS]
    t300 = [("mahdrl-ddm-v4", ts, es, 300.0, "combined_worst_case") for ts in (0, 1, 2) for es in FINAL_SEEDS]
    t_rob = [("mahdrl-ddm-v4", ts, es, 30.0, sc) for sc in SCENARIOS_V4 if sc != "combined_worst_case" for ts in (0, 1, 2) for es in FINAL_SEEDS]

    with ctx.Pool(WORKERS) as pool:
        r30 = list(pool.imap_unordered(run_one, t30))
        r300 = list(pool.imap_unordered(run_one, t300))
        r_rob = list(pool.imap_unordered(run_one, t_rob))

    by_ctrl = {k: [r for r in r30 if r["ctrl"] == k] for k in order}
    ctrl_sum = {k: agg(by_ctrl[k]) for k in order}
    comps = {f"mahdrl_vs_{k}": paired_stats(by_ctrl["mahdrl-ddm-v4"], by_ctrl[k]) for k in order[:-1]}
    p_items = sorted(comps.items(), key=lambda kv: kv[1]["p_value"])
    m, rmax = len(p_items), 0.0
    for idx, (k, v) in enumerate(p_items):
        adj = min(1.0, (m - idx) * v["p_value"]); rmax = max(rmax, adj)
        comps[k]["p_holm"] = rmax; comps[k]["significant_005"] = bool(rmax < 0.05)

    sum300 = agg(r300)
    rob_sum = {"combined_worst_case": ctrl_sum["mahdrl-ddm-v4"]}
    for sc in SCENARIOS_V4:
        if sc != "combined_worst_case":
            rob_sum[sc] = agg([r for r in r_rob if r["scen"] == sc])

    out_path = OUT / "FINAL_PRECISION_VALIDATION_100701.json"
    out_path.write_text(json.dumps({
        "eval_seeds": "100701-100730 (strictly unseen)",
        "controllers_30s": ctrl_sum,
        "statistical_comparisons_30s": comps,
        "mahdrl_300s": sum300,
        "robustness_11_scenarios_30s": rob_sum,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }, indent=2))

    print("\n=== 30s COMBINED WORST CASE (100701-100730) ===", flush=True)
    for k in order:
        c = ctrl_sum[k]
        print(f"  {k:16s} ret={c['mean_return']:7.3f} viol={c['icu_violations']:2d} pdr={c['mean_icu_pdr']:.5f} neut={c['avg_neutral']:6.2f} (min {c['min_neutral']:3d}) ho={c['mean_gw_handovers']:5.1f} ris={c['mean_ris_switches']:5.1f}", flush=True)
    print("\n=== HOLM-BONFERRONI vs MAHDRL-DDM-V4 ===", flush=True)
    for k, v in comps.items():
        print(f"  {k:28s} diff={v['mean_diff']:+7.3f} CI=[{v['ci95_low']:+6.3f},{v['ci95_high']:+6.3f}] d={v['cohens_d']:+6.2f} p_holm={v['p_holm']:.2e} sig={v['significant_005']}", flush=True)
    print("\n=== 300s MAHDRL-DDM-V4 (100701-100730, 9,900 PATIENT-SEEDS) ===", flush=True)
    print(json.dumps(sum300, indent=2), flush=True)
    print("\n=== 11 ROBUSTNESS SCENARIOS (30s, MAHDRL-DDM-V4, 100701-100730) ===", flush=True)
    for sc in SCENARIOS_V4:
        r = rob_sum[sc]
        print(f"  {sc:28s} viol={r['icu_violations']:2d}/{r['icu_pairs']} pdr={r['mean_icu_pdr']:.5f} neut={r['avg_neutral']:6.2f} (min {r['min_neutral']:3d}, neg={r['neg_obs']:3d})", flush=True)


if __name__ == "__main__":
    main()
