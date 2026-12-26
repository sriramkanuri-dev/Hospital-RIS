"""Issue 03 Approved Fixes Validation (14 dB guard + z=1.75 m charger height).

1. Historical check: 100321 (P109), 100323 (P110, both MAHDRL & Fixed), 100324 (P102) at 300s.
2. Independent 30s check: all 9 controllers + all 11 scenarios (all 3 seeds) on 100401-100430.
3. Independent 300s check: Fixed + MAHDRL (all 3 seeds) on combined_worst_case (100401-100430).
"""
from __future__ import annotations

import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

import numpy as np
import torch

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

CFG = ROOT / "configs/version4/hospital_v4_5charger.json"
CK = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"
OUT = ROOT / "outputs/mahdrl-issue03-approved-20261225"
FINAL_SEEDS = list(range(100401, 100431))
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


def run_one(args: tuple[str, str, int, int, float]) -> dict:
    name, sc, ts, es, dur = args
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG, scenario=sc, episode_duration_s=dur)
    a = build_agent(name, ts, env.agent_obs_dim, env.n_agents)
    obs, info = env.reset(seed=es)
    if hasattr(a, "prev_duty"): a.prev_duty[:] = 0.85
    mask = info["action_mask"]; total_r = 0.0; done = False
    min_batt = float(np.min(env.ledger.battery_j))
    while not done:
        d, c = a.act(obs, mask, greedy=True)
        obs, r, t, tr, info = env.step(d, c)
        mask = info["action_mask"]; total_r += r
        min_batt = min(min_batt, float(np.min(env.ledger.battery_j)))
        done = t or tr
    s = env.episode_summary()
    s.update({"ctrl": name, "sc": sc, "ts": ts, "es": es, "dur": dur, "return": float(total_r),
              "min_batt_j": round(min_batt, 5), "unserved_j": float(np.sum(env.ledger.unserved_demand_j))})
    return s


def agg(rows: list[dict]) -> dict:
    n_ep = len(rows); neuts = [r["all_neutral_count"] for r in rows]
    return {
        "n_episodes": n_ep,
        "mean_return": round(float(np.mean([r["return"] for r in rows])), 4),
        "avg_neutral": round(float(np.mean(neuts)), 2),
        "min_neutral": int(np.min(neuts)),
        "neg_obs": int(sum(110 - x for x in neuts)),
        "icu_violations": int(sum(r["icu_violations"] for r in rows)),
        "icu_pairs": n_ep * 10,
        "max_icu_peak_s": round(float(np.max([r["icu_max_peak_s"] for r in rows])), 4),
        "mean_icu_pdr": round(float(np.mean([r["icu_pdr"] for r in rows])), 6),
        "min_batt_j": round(float(np.min([r["min_batt_j"] for r in rows])), 5),
        "total_unserved_j": float(np.sum([r["unserved_j"] for r in rows])),
        "max_ledger_residual_j": float(np.max([r["max_ledger_residual_j"] for r in rows])),
        "rf_exposure_max_wm2": round(float(np.max([r["rf_exposure_max_wm2"] for r in rows])), 4),
        "all_rf_compliant": bool(all(r["rf_exposure_compliant"] for r in rows)),
    }


def main():
    t0 = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)
    ctx = mp.get_context("spawn")

    # 1. Historical deficit draws (100321, 100323, 100324) at 300s
    hist_tasks = [("fixed", "combined_worst_case", 0, 100323, 300.0)]
    for ts in (0, 1, 2):
        for es in (100321, 100323, 100324):
            hist_tasks.append(("mahdrl-ddm-v4", "combined_worst_case", ts, es, 300.0))
    with ctx.Pool(WORKERS) as pool:
        hist_res = list(pool.imap_unordered(run_one, hist_tasks))
    hist_summary = agg(hist_res)
    print(f"[1. Historical 10 draws @ 300s] min_n={hist_summary['min_neutral']}/110 avg_n={hist_summary['avg_neutral']:.2f} neg={hist_summary['neg_obs']} viol={hist_summary['icu_violations']} pdr={hist_summary['mean_icu_pdr']:.5f}", flush=True)

    # 2. Independent 300s CWC (100401-100430: Fixed + MAHDRL all 3 seeds)
    t300 = [("fixed", "combined_worst_case", 0, es, 300.0) for es in FINAL_SEEDS]
    t300 += [("mahdrl-ddm-v4", "combined_worst_case", ts, es, 300.0) for ts in (0, 1, 2) for es in FINAL_SEEDS]
    with ctx.Pool(WORKERS) as pool:
        r300 = list(pool.imap_unordered(run_one, t300))
    res300 = {
        "fixed": agg([r for r in r300 if r["ctrl"] == "fixed"]),
        "mahdrl-ddm-v4": agg([r for r in r300 if r["ctrl"] == "mahdrl-ddm-v4"]),
    }
    print(f"[2. Independent 300s CWC (100401-100430)]", flush=True)
    for k, v in res300.items():
        print(f"  {k:16s} ret={v['mean_return']:8.2f} min_n={v['min_neutral']}/110 avg_n={v['avg_neutral']:.2f} neg={v['neg_obs']} viol={v['icu_violations']} pdr={v['mean_icu_pdr']:.5f} rf={v['rf_exposure_max_wm2']}", flush=True)

    # 3. Independent 30s CWC (all 9 controllers) + 11 scenarios (MAHDRL all 3 seeds)
    algos = ["dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm-v4"]
    order = ["random", "fixed", "heuristic", "greedy"] + algos
    t30_cwc = [(n, "combined_worst_case", 0, es, 30.0) for n in ("random", "fixed", "heuristic", "greedy") for es in FINAL_SEEDS]
    t30_cwc += [(n, "combined_worst_case", ts, es, 30.0) for n in algos for ts in (0, 1, 2) for es in FINAL_SEEDS]
    t30_sc = [("mahdrl-ddm-v4", sc, ts, es, 30.0) for sc in SCENARIOS_V4 for ts in (0, 1, 2) for es in FINAL_SEEDS]
    with ctx.Pool(WORKERS) as pool:
        r30_cwc = list(pool.imap_unordered(run_one, t30_cwc))
        r30_sc = list(pool.imap_unordered(run_one, t30_sc))
    res30_cwc = {k: agg([r for r in r30_cwc if r["ctrl"] == k]) for k in order}
    res30_sc = {sc: agg([r for r in r30_sc if r["sc"] == sc]) for sc in SCENARIOS_V4}
    print(f"[3. Independent 30s CWC (100401-100430)]", flush=True)
    for k in order:
        v = res30_cwc[k]
        print(f"  {k:16s} ret={v['mean_return']:7.2f} min_n={v['min_neutral']}/110 avg_n={v['avg_neutral']:.2f} neg={v['neg_obs']} viol={v['icu_violations']} pdr={v['mean_icu_pdr']:.5f}", flush=True)

    (OUT / "ISSUE03_APPROVED_VALIDATION.json").write_text(json.dumps({
        "approved_fixes": ["ICU TX safeguard 25 dB -> 14 dB", "Charger mounting height 1.90 m -> 1.75 m (55 chargers, <=4 W EIRP)"],
        "eval_seeds": "100401-100430 (strictly unseen)",
        "historical_10_draws_300s": hist_summary,
        "independent_300s_cwc": res300,
        "independent_30s_cwc": res30_cwc,
        "independent_30s_scenarios": res30_sc,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }, indent=2))
    print(f"\nDONE in {time.monotonic()-t0:.1f}s -> {OUT}/ISSUE03_APPROVED_VALIDATION.json", flush=True)


if __name__ == "__main__":
    main()
