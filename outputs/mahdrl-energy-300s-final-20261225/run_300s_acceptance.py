"""Issue 03 Final Sustained 300-Second Energy-Neutrality Verification (100301-100330).

Separate sustained-horizon criterion (300 s = 5 min = 1,200 steps):
- Evaluates ALL 9 controllers on combined_worst_case (30 seeds x 3 train seeds).
- Evaluates MAHDRL-DDM-V4 across ALL 11 scenarios x 3 train seeds x 30 seeds.
- Preserves original 30-second strict criterion as PARTIAL without replacement.
- Zero retraining, zero controller edits, exact 5 Hz ICU + 1 Hz normal, 23 GWs, 55 chargers.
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
OUT = ROOT / "outputs/mahdrl-energy-300s-final-20261225"
FINAL_SEEDS = list(range(100301, 100331))
DUR_S = 300.0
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


def eval_task(task: tuple[str, str, int]) -> tuple[str, str, int, list[dict]]:
    label, scenario, seed = task
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG, scenario=scenario, episode_duration_s=DUR_S)
    agent = build_agent(label, seed, env.agent_obs_dim, env.n_agents)
    rows = []
    for es in FINAL_SEEDS:
        obs, info = env.reset(seed=es)
        if hasattr(agent, "prev_duty"): agent.prev_duty[:] = 0.85
        mask = info["action_mask"]; total_r = 0.0; done = False
        min_batt = float(np.min(env.ledger.battery_j))
        while not done:
            d, c = agent.act(obs, mask, greedy=True)
            obs, r, t, tr, info = env.step(d, c)
            mask = info["action_mask"]; total_r += r
            min_batt = min(min_batt, float(np.min(env.ledger.battery_j)))
            done = t or tr
        s = env.episode_summary()
        harv = (env.ledger.stored_j + env.ledger.overflow_discarded_j) / DUR_S * 1e6
        cons = env.ledger.total_demand_j() / DUR_S * 1e6
        s["worst_deficit_uw"] = round(float(np.max(cons - harv)), 3)
        s["min_batt_j"] = round(min_batt, 5)
        s["unserved_j"] = float(np.sum(env.ledger.unserved_demand_j))
        s["seed"] = es; s["train_seed"] = seed; s["return"] = float(total_r)
        rows.append(s)
    return label, scenario, seed, rows


def agg(rows: list[dict]) -> dict:
    n_ep = len(rows); viols = sum(r["icu_violations"] for r in rows); pairs = n_ep * 10
    neuts = [r["all_neutral_count"] for r in rows]
    neg_obs = sum(110 - x for x in neuts)
    return {
        "n_episodes": n_ep,
        "patient_seed_obs": n_ep * 110,
        "mean_return": round(float(np.mean([r["return"] for r in rows])), 4),
        "avg_neutral": round(float(np.mean(neuts)), 2),
        "min_neutral": int(np.min(neuts)),
        "neg_patient_seed_obs": int(neg_obs),
        "worst_deficit_uw": round(float(np.max([r["worst_deficit_uw"] for r in rows])), 3),
        "min_batt_j": round(float(np.min([r["min_batt_j"] for r in rows])), 5),
        "total_unserved_j": float(np.sum([r["unserved_j"] for r in rows])),
        "icu_violations": int(viols), "icu_pairs": int(pairs),
        "max_icu_peak_s": round(float(np.max([r["icu_max_peak_s"] for r in rows])), 4),
        "mean_icu_pdr": round(float(np.mean([r["icu_pdr"] for r in rows])), 6),
        "max_ledger_residual_j": float(np.max([r["max_ledger_residual_j"] for r in rows])),
        "rf_exposure_max_wm2": round(float(np.max([r["rf_exposure_max_wm2"] for r in rows])), 4),
        "all_rf_compliant": bool(all(r["rf_exposure_compliant"] for r in rows)),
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
    print(f"[Phase A] 300s CWC ({len(tasks_cwc)} tasks x 30 seeds, 100301-100330)...", flush=True)
    by_ctrl = {}
    with ctx.Pool(WORKERS) as pool:
        for lbl, _sc, _s, rows in pool.imap_unordered(eval_task, tasks_cwc):
            by_ctrl.setdefault(lbl, []).extend(rows)
            print(f"  done cwc {lbl:16s} s{_s} min_n={min(r['all_neutral_count'] for r in rows)}/110 viol={sum(r['icu_violations'] for r in rows)}", flush=True)
    ctrl_summary = {k: agg(by_ctrl[k]) for k in order}

    tasks_sc = [("mahdrl-ddm-v4", sc, s) for sc in SCENARIOS_V4 for s in (0, 1, 2)]
    print(f"\n[Phase B] 300s 11 Scenarios ({len(tasks_sc)} tasks x 30 seeds)...", flush=True)
    by_sc = {}
    with ctx.Pool(WORKERS) as pool:
        for _lbl, sc, _s, rows in pool.imap_unordered(eval_task, tasks_sc):
            by_sc.setdefault(sc, []).extend(rows)
            print(f"  done sc  {sc:22s} s{_s} min_n={min(r['all_neutral_count'] for r in rows)}/110 viol={sum(r['icu_violations'] for r in rows)}", flush=True)
    sc_out = {sc: {"mahdrl-ddm-v4": agg(by_sc[sc])} for sc in SCENARIOS_V4}

    (OUT / "ENERGY_300S_ACCEPTANCE_VALIDATION.json").write_text(json.dumps({
        "horizon_s": 300.0,
        "eval_seeds": "100301-100330 (strictly unseen)",
        "note": "Separate sustained 300s energy-neutrality criterion; original 30s criterion kept PARTIAL.",
        "controllers": ctrl_summary,
        "scenarios": sc_out,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }, indent=2))
    print("\n=== 300s CWC SUMMARY (100301-100330) ===", flush=True)
    for k in order:
        c = ctrl_summary[k]
        print(f"  {k:18s} ret={c['mean_return']:8.2f} neut={c['avg_neutral']:6.2f} (min {c['min_neutral']:3d}) neg={c['neg_patient_seed_obs']:4d} viol={c['icu_violations']:3d} pdr={c['mean_icu_pdr']:.5f}", flush=True)
    print("\n=== 300s 11-SCENARIO SUMMARY (ALL 3 SEEDS, 108,900 PATIENT-SEEDS) ===", flush=True)
    for sc in SCENARIOS_V4:
        c = sc_out[sc]["mahdrl-ddm-v4"]
        print(f"  {sc:24s} min_n={c['min_neutral']:3d}/110 avg_n={c['avg_neutral']:6.2f} neg={c['neg_patient_seed_obs']:3d} viol={c['icu_violations']:2d} pdr={c['mean_icu_pdr']:.5f}", flush=True)
    print(f"\nDONE in {time.monotonic()-t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
