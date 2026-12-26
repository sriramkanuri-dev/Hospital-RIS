"""MAHDRL Final Corrected 5 Hz ICU / 1 Hz Normal Workload — Fair Retrain & Eval.

1. Fair retraining: ALL 5 learning algorithms (dqn, ddpg, qmix, dueling-per-dqn,
   mahdrl-ddm-v4) x 3 training seeds (0, 1, 2) x 150 episodes = 15 runs in the
   exact-5-Hz ICU / exact-1-Hz normal environment (1,500 ICU + 3,000 normal = 4,500
   pkts per 30s episode; 5 chargers/ward x 11 wards = 55 total ward-local chargers;
   warm-standby failover active equally for all 9 controllers).
2. Strict independent evaluation on fresh unseen seeds 99801-99830 (n=30).
3. All 11 robustness scenarios across ALL 3 training seeds (n=900 pairs/scenario).
4. All 10 ablation configurations.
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
OUT = ROOT / "outputs/mahdrl-5hz-final-20261225"
TRAIN_OUT = OUT / "trained"
EPISODES = 150
EP_DURATION_S = 30.0
TRAIN_SEEDS = [0, 1, 2]
FINAL_SEEDS = list(range(99801, 99831))
BATCH_SIZE = 64
WORKERS = 10


def make_agent(algo: str, obs_dim: int, n_agents: int, seed: int, abl: dict | None = None):
    if algo == "dqn": return DQNAgentV4(obs_dim, n_agents, seed=seed, batch_size=BATCH_SIZE)
    if algo == "ddpg": return DDPGAgentV4(obs_dim, n_agents, seed=seed, batch_size=BATCH_SIZE)
    if algo == "qmix": return QMIXAgentV4(obs_dim, n_agents, seed=seed, batch_size=BATCH_SIZE)
    if algo == "dueling-per-dqn": return DuelingPERDQNAgentV4(obs_dim, n_agents, seed=seed, batch_size=BATCH_SIZE)
    if algo == "mahdrl-ddm-v4":
        kw = dict(energy_projection=True, use_lagrangian=True, batch_size=BATCH_SIZE)
        if abl: kw.update(abl)
        return MAHDRLDDMV4Agent(obs_dim, n_agents, seed=seed, **kw)
    raise ValueError(algo)


def train_worker(task: tuple[str, int]) -> dict:
    algo, seed = task
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG_5CH, scenario="combined_worst_case", episode_duration_s=EP_DURATION_S)
    agent = make_agent(algo, env.agent_obs_dim, env.n_agents, seed)
    run_dir = TRAIN_OUT / f"hz5-{algo}-s{seed}"
    run_dir.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / "train-log.jsonl"
    if log_path.exists(): log_path.unlink()

    t0 = time.monotonic()
    total_steps = 0
    eps_decay = max(1, int(0.40 * EPISODES * env.max_steps))
    ep_rewards: list[float] = []
    last_metrics: dict = {}

    for ep in range(EPISODES):
        obs, info = env.reset(seed=seed * 100_003 + ep + 1)
        if hasattr(agent, "prev_duty"): agent.prev_duty[:] = 0.85
        mask = info["action_mask"]
        ep_r = 0.0; upd_list: list[dict] = []
        for _ in range(env.max_steps):
            eps = max(0.05, 1.0 - 0.95 * (total_steps / eps_decay))
            disc, cont = agent.act(obs, mask, greedy=False, eps=eps)
            nobs, r, term, trunc, ninfo = env.step(disc, cont)
            nmask = ninfo["action_mask"]
            if algo == "mahdrl-ddm-v4":
                agent.remember(
                    obs, disc, cont, r, nobs, term or trunc, mask, nmask,
                    icu_viol=float(ninfo.get("icu_viol", 0)),
                    energy_deficit=float(np.mean(np.maximum(0.0, env.last_cons_uw - env.last_harv_uw) / 500.0)),
                )
            else:
                agent.remember(obs, disc, cont, r, nobs, term or trunc, mask, nmask)
            if total_steps >= BATCH_SIZE:
                m = agent.update()
                if m: upd_list.append(m)
            obs, mask = nobs, nmask; ep_r += r; total_steps += 1
        ep_rewards.append(float(ep_r))
        rec = {"ep": ep + 1, "reward": round(float(ep_r), 4), "eps": round(float(eps), 4)}
        if upd_list:
            for k in upd_list[-1]: rec[k] = round(float(np.mean([u[k] for u in upd_list])), 6)
            last_metrics = {k: rec[k] for k in upd_list[-1]}
        with log_path.open("a") as fh: fh.write(json.dumps(rec) + "\n")
        if (ep + 1) % 10 == 0: torch.save(agent.state_dict(), run_dir / f"ep-{ep + 1:04d}.pt")
    torch.save(agent.state_dict(), run_dir / "final.pt")
    return {
        "algo": algo, "seed": seed, "episodes": EPISODES,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "mean_last_20": round(float(np.mean(ep_rewards[-20:])), 4),
        "best_ep_reward": round(float(np.max(ep_rewards)), 4),
        "icu_gen_last_ep": int(np.sum(env.ble.generated[100:110])),
        "norm_gen_last_ep": int(np.sum(env.ble.generated[:100])),
        "last_metrics": last_metrics,
    }


def eval_task(task: tuple[str, str, int, dict | None]):
    label, scenario, seed, abl = task
    torch.set_num_threads(1)
    env_kw, agent_abl = {}, None
    if abl:
        for k, v in abl.items():
            if k in ("dual_ris", "fixed_ris", "fixed_charging", "gateway_redundancy"): env_kw[k] = v
            else:
                agent_abl = agent_abl or {}
                agent_abl[k] = v
    env = HospitalV4Env(config_path=CFG_5CH, scenario=scenario, episode_duration_s=EP_DURATION_S, **env_kw)
    if label == "random": agent = RandomController(env.n_agents, seed=seed)
    elif label == "fixed": agent = FixedBestController(env.n_agents)
    elif label == "heuristic": agent = AdaptivePhysicsHeuristic(env.n_agents)
    elif label == "greedy": agent = GreedyChannelAwareController(env.n_agents)
    else:
        base_algo = label if abl is None else "mahdrl-ddm-v4"
        agent = make_agent(base_algo, env.agent_obs_dim, env.n_agents, seed, agent_abl)
        agent.load_state_dict(torch.load(TRAIN_OUT / f"hz5-{base_algo}-s{seed}/final.pt", map_location="cpu", weights_only=False))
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
        s["norm_pdr"] = round(int(np.sum(env.ble.received[:100])) / max(1, s["norm_generated"]), 6)
        s["seed"] = ep_seed; s["train_seed"] = seed; s["return"] = float(total_r)
        rows.append(s)
    return label, scenario, seed, rows


def agg(rows: list[dict]) -> dict:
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
        "mean_norm_pdr": round(float(np.mean([r["norm_pdr"] for r in rows])), 6),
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
    OUT.mkdir(parents=True, exist_ok=True); TRAIN_OUT.mkdir(parents=True, exist_ok=True)
    ctx = mp.get_context("spawn")
    algos = ["dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm-v4"]

    print(f"[Phase 1] Fair 5 Hz retraining: 15 runs x {EPISODES} ep (1500 ICU + 3000 norm = 4500 pkts/ep)...", flush=True)
    summaries = []
    with ctx.Pool(WORKERS) as pool:
        for res in pool.imap_unordered(train_worker, [(a, s) for a in algos for s in TRAIN_SEEDS]):
            summaries.append(res)
            print(f"  trained {res['algo']:16s} s{res['seed']} mean20={res['mean_last_20']:7.2f} icu={res['icu_gen_last_ep']} norm={res['norm_gen_last_ep']} ({res['elapsed_s']:.1f}s)", flush=True)
    (OUT / "training_summary_5hz.json").write_text(json.dumps(summaries, indent=2))

    tasks_cwc = [(n, "combined_worst_case", 0, None) for n in ("random", "fixed", "heuristic", "greedy")]
    for n in algos:
        for s in TRAIN_SEEDS: tasks_cwc.append((n, "combined_worst_case", s, None))
    print(f"\n[Phase 2] Evaluating {len(tasks_cwc)} runs on strictly unseen 99801-99830...", flush=True)
    by_ctrl = {}
    with ctx.Pool(WORKERS) as pool:
        for lbl, _sc, _s, rows in pool.imap_unordered(eval_task, tasks_cwc):
            by_ctrl.setdefault(lbl, []).extend(rows)
    order = ["random", "fixed", "heuristic", "greedy"] + algos
    ctrl_summary = {k: agg(by_ctrl[k]) for k in order}
    comps = {f"mahdrl_vs_{k}": paired_stats(by_ctrl["mahdrl-ddm-v4"], by_ctrl[k]) for k in order[:-1]}
    p_items = sorted(comps.items(), key=lambda kv: kv[1]["p_value"])
    m, rmax = len(p_items), 0.0
    for idx, (k, v) in enumerate(p_items):
        adj = min(1.0, (m - idx) * v["p_value"]); rmax = max(rmax, adj)
        comps[k]["p_holm"] = rmax; comps[k]["significant_005"] = bool(rmax < 0.05)

    (OUT / "eval_combined_worst_case_99801_99830.json").write_text(json.dumps({
        "config": "configs/version4/hospital_v4_5charger.json",
        "traffic": "EXACT 5.0 Hz ICU (1500 pkts/30s) + EXACT 1.0 Hz normal (3000 pkts/30s) = 4500 pkts/30s",
        "chargers_total": 55,
        "chargers_per_ward": 5,
        "eval_seeds": "99801-99830 (strictly unseen independent test set)",
        "controllers": ctrl_summary,
        "statistical_comparisons": comps,
    }, indent=2))
    print("\n=== EXACT 5 Hz COMBINED WORST CASE (99801-99830) ===", flush=True)
    for k in order:
        c = ctrl_summary[k]
        print(f"  {k:18s} ret={c['mean_return']:7.2f} viol={c['icu_violations']:3d}/{c['icu_pairs']:<3d} pdr={c['mean_icu_pdr']:.4f} neut={c['mean_all_neutral']:5.1f}/110 (min {c['min_all_neutral']:3d}) ho={c['mean_gw_handovers']:5.1f} ris={c['mean_ris_switches']:5.1f} pkts={c['icu_generated_per_ep']}+{c['norm_generated_per_ep']}", flush=True)

    tasks_sc = [("mahdrl-ddm-v4", sc, s, None) for sc in SCENARIOS_V4 for s in TRAIN_SEEDS]
    print(f"\n[Phase 3] Evaluating {len(tasks_sc)} scenario runs (all 3 seeds)...", flush=True)
    by_sc = {}
    with ctx.Pool(WORKERS) as pool:
        for _lbl, sc, _s, rows in pool.imap_unordered(eval_task, tasks_sc):
            by_sc.setdefault(sc, []).extend(rows)
    sc_out = {sc: {"mahdrl-ddm-v4": agg(by_sc[sc])} for sc in SCENARIOS_V4}
    (OUT / "scenario_robustness_99801_99830.json").write_text(json.dumps(sc_out, indent=2))
    for sc in SCENARIOS_V4:
        c = sc_out[sc]["mahdrl-ddm-v4"]
        print(f"  {sc:24s} ret={c['mean_return']:7.2f} viol={c['icu_violations']:3d}/{c['icu_pairs']:<3d} pdr={c['mean_icu_pdr']:.4f} neut={c['mean_all_neutral']:5.1f}/110 (min {c['min_all_neutral']:3d})", flush=True)

    abls = {
        "full_mahdrl_ddm_v4": {},
        "without_lagrangian": {"use_lagrangian": False},
        "without_energy_projection": {"energy_projection": False},
        "dqn_without_ddpg": {"use_ddpg": False},
        "ddpg_without_adaptive_discrete": {"use_adaptive_discrete": False},
        "hybrid_without_qmix": {"use_qmix": False},
        "single_ris": {"dual_ris": False},
        "fixed_ris": {"fixed_ris": True},
        "fixed_charging": {"fixed_charging": True},
        "no_gateway_redundancy": {"gateway_redundancy": False},
    }
    ab_out = {}
    print(f"\n[Phase 4] Evaluating {len(abls)} ablation configs...", flush=True)
    with ctx.Pool(WORKERS) as pool:
        for lbl, _sc, _s, rows in pool.imap_unordered(eval_task, [(n, "combined_worst_case", 0, kw) for n, kw in abls.items()]):
            ab_out[lbl] = agg(rows)
            c = ab_out[lbl]
            print(f"  {lbl:32s} ret={c['mean_return']:7.2f} viol={c['icu_violations']:3d}/{c['icu_pairs']:<3d} pdr={c['mean_icu_pdr']:.4f} neut={c['mean_all_neutral']:5.1f}/110", flush=True)
    (OUT / "ablation_99801_99830.json").write_text(json.dumps(ab_out, indent=2))
    print(f"\nALL 4 PHASES COMPLETE in {time.monotonic() - t0:.1f}s -> {OUT}", flush=True)


if __name__ == "__main__":
    main()
