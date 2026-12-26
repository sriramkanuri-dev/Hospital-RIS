"""Independent ICU AoI Validation with 3rd ICU GW on strictly unseen 100101-100130."""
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

CFG_5CH = ROOT / "configs/version4/hospital_v4_5charger.json"
CKPT_ROOT = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"
OUT = ROOT / "outputs/mahdrl-icu-aoi-gateway-correction-20261225"
FINAL_SEEDS = list(range(100101, 100131))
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
        s["seed"] = ep_seed; s["train_seed"] = seed; s["return"] = float(total_r)
        rows.append(s)
    return label, scenario, seed, rows


def agg(rows):
    rets = [r["return"] for r in rows]
    n_ep = len(rows); viols = sum(r["icu_violations"] for r in rows); pairs = n_ep * 10
    return {
        "n_episodes": n_ep,
        "mean_return": round(float(np.mean(rets)), 4),
        "icu_violations": int(viols), "icu_pairs": int(pairs),
        "icu_violation_rate_pct": round(100.0 * viols / max(1, pairs), 3),
        "max_icu_peak_s": round(float(np.max([r["icu_max_peak_s"] for r in rows])), 4),
        "mean_icu_pdr": round(float(np.mean([r["icu_pdr"] for r in rows])), 6),
        "mean_all_neutral": round(float(np.mean([r["all_neutral_count"] for r in rows])), 2),
        "min_all_neutral": int(np.min([r["all_neutral_count"] for r in rows])),
        "mean_gw_handovers": round(float(np.mean([r["total_gw_handovers"] for r in rows])), 2),
        "mean_ris_switches": round(float(np.mean([r["total_ris_switches"] for r in rows])), 2),
        "max_ledger_residual_j": float(np.max([r["max_ledger_residual_j"] for r in rows])),
        "rf_exposure_max_wm2": round(float(np.max([r["rf_exposure_max_wm2"] for r in rows])), 4),
    }


def main():
    t0 = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)
    ctx = mp.get_context("spawn")
    algos = ["dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm-v4"]
    order = ["random", "fixed", "heuristic", "greedy"] + algos

    tasks_cwc = [(n, "combined_worst_case", 0) for n in ("random", "fixed", "heuristic", "greedy")]
    for n in algos:
        for s in (0, 1, 2): tasks_cwc.append((n, "combined_worst_case", s))
    by_ctrl = {}
    with ctx.Pool(WORKERS) as pool:
        for lbl, _sc, _s, rows in pool.imap_unordered(eval_task, tasks_cwc):
            by_ctrl.setdefault(lbl, []).extend(rows)
    ctrl_summary = {k: agg(by_ctrl[k]) for k in order}

    tasks_sc = [("mahdrl-ddm-v4", sc, s) for sc in SCENARIOS_V4 for s in (0, 1, 2)]
    by_sc = {}
    with ctx.Pool(WORKERS) as pool:
        for _lbl, sc, _s, rows in pool.imap_unordered(eval_task, tasks_sc):
            by_sc.setdefault(sc, []).extend(rows)
    sc_out = {sc: {"mahdrl-ddm-v4": agg(by_sc[sc])} for sc in SCENARIOS_V4}

    (OUT / "ICU_AOI_INDEPENDENT_VALIDATION.json").write_text(json.dumps({
        "eval_seeds": "100101-100130 (strictly unseen independent test set)",
        "total_hospital_gateways": 23,
        "icu_gateways": 3,
        "normal_gateways_per_ward": 2,
        "gw_icu_aux_xyz": [3.9, 3.0, 2.8],
        "controllers": ctrl_summary,
        "scenarios": sc_out,
    }, indent=2))
    print("\n=== COMBINED WORST CASE (100101-100130, 3 ICU GWs = 23 TOTAL, EXACT 5 Hz) ===", flush=True)
    for k in order:
        c = ctrl_summary[k]
        print(f"  {k:18s} ret={c['mean_return']:7.2f} viol={c['icu_violations']:3d}/{c['icu_pairs']:<3d} maxAoI={c['max_icu_peak_s']:.3f} pdr={c['mean_icu_pdr']:.4f} neut={c['mean_all_neutral']:5.1f}/110 ho={c['mean_gw_handovers']:5.1f}", flush=True)
    print("\n=== 11 SCENARIOS (ALL 3 SEEDS) ===", flush=True)
    for sc in SCENARIOS_V4:
        c = sc_out[sc]["mahdrl-ddm-v4"]
        print(f"  {sc:24s} viol={c['icu_violations']:3d}/{c['icu_pairs']:<3d} maxAoI={c['max_icu_peak_s']:.3f} pdr={c['mean_icu_pdr']:.4f} neut={c['mean_all_neutral']:5.1f}/110", flush=True)
    print(f"DONE in {time.monotonic()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
