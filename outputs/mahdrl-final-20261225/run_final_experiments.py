"""MAHDRL Final Optimized Training & Strictly Independent Evaluation (99001-99030).

Preserves all original task-387 outputs in outputs/version4-20261225/.
Uses 10 parallel CPU workers across 16 cores for fast, reproducible execution.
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

OUT = ROOT / "outputs/mahdrl-final-20261225"
TRAIN_OUT = OUT / "trained"
EPISODES = 150
EP_DURATION_S = 30.0
TRAIN_SEEDS = [0, 1, 2]
FINAL_EVAL_SEEDS = list(range(99001, 99031))  # Strictly reserved independent test set
BATCH_SIZE = 64
WORKERS = 10


def make_agent(algo: str, obs_dim: int, n_agents: int, seed: int):
    if algo == "dqn":
        return DQNAgentV4(obs_dim, n_agents, seed=seed, batch_size=BATCH_SIZE)
    if algo == "ddpg":
        return DDPGAgentV4(obs_dim, n_agents, seed=seed, batch_size=BATCH_SIZE)
    if algo == "qmix":
        return QMIXAgentV4(obs_dim, n_agents, seed=seed, batch_size=BATCH_SIZE)
    if algo == "dueling-per-dqn":
        return DuelingPERDQNAgentV4(obs_dim, n_agents, seed=seed, batch_size=BATCH_SIZE)
    if algo == "mahdrl-ddm-v4":
        return MAHDRLDDMV4Agent(obs_dim, n_agents, seed=seed, batch_size=BATCH_SIZE, energy_projection=True)
    raise ValueError(f"Unknown trainable algo: {algo}")


def train_worker(task: tuple[str, int]) -> dict:
    algo, seed = task
    torch.set_num_threads(1)
    env = HospitalV4Env(scenario="combined_worst_case", episode_duration_s=EP_DURATION_S)
    agent = make_agent(algo, env.agent_obs_dim, env.n_agents, seed)
    run_dir = TRAIN_OUT / f"final-{algo}-s{seed}"
    run_dir.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / "train-log.jsonl"
    if log_path.exists():
        log_path.unlink()

    t0 = time.monotonic()
    total_steps = 0
    eps_decay = max(1, int(0.40 * EPISODES * env.max_steps))
    ep_rewards: list[float] = []

    for ep in range(EPISODES):
        obs, info = env.reset(seed=seed * 100_003 + ep + 1)
        mask = info["action_mask"]
        ep_r = 0.0
        upd_metrics: list[dict] = []
        for _ in range(env.max_steps):
            eps = max(0.05, 1.0 - 0.95 * (total_steps / eps_decay))
            disc, cont = agent.act(obs, mask, greedy=False, eps=eps)
            nobs, r, term, trunc, ninfo = env.step(disc, cont)
            nmask = ninfo["action_mask"]
            agent.remember(obs, disc, cont, r, nobs, float(term or trunc), mask, nmask)
            obs, mask = nobs, nmask
            ep_r += r
            total_steps += 1
            if total_steps % 4 == 0:
                m = agent.update()
                if m is not None:
                    upd_metrics.append(m)
            if term or trunc:
                break
        ep_rewards.append(ep_r)
        rec = {"episode": ep, "step": total_steps, "reward": round(ep_r, 4)}
        if upd_metrics:
            for k in upd_metrics[0]:
                rec[k] = round(float(np.mean([u[k] for u in upd_metrics])), 6)
        with log_path.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        if (ep + 1) % 10 == 0:
            torch.save(agent.state_dict(), run_dir / f"ep-{ep+1:04d}.pt")

    torch.save(agent.state_dict(), run_dir / "final.pt")
    wall_s = round(time.monotonic() - t0, 2)
    print(f"[FINAL TRAIN DONE] {algo}-s{seed} final10={np.mean(ep_rewards[-10:]):.2f} wall={wall_s}s", flush=True)
    return {
        "algo": algo, "seed": seed, "episodes": EPISODES, "steps": total_steps, "wall_s": wall_s,
        "train_rewards": [round(x, 4) for x in ep_rewards],
        "final10_reward": round(float(np.mean(ep_rewards[-10:])), 4),
    }


def eval_controller(ctrl, env: HospitalV4Env, seeds: list[int]) -> list[dict]:
    rows = []
    for s in seeds:
        obs, info = env.reset(seed=int(s))
        mask = info["action_mask"]
        tot_r, t_inf, steps, done = 0.0, 0.0, 0, False
        while not done:
            ti = time.perf_counter()
            disc, cont = ctrl.act(obs, mask, greedy=True)
            t_inf += (time.perf_counter() - ti)
            obs, r, term, trunc, info = env.step(disc, cont)
            mask = info["action_mask"]
            tot_r += r
            steps += 1
            done = term or trunc
        summ = env.episode_summary()
        summ["seed"] = int(s)
        summ["return"] = round(tot_r, 4)
        summ["inference_ms_per_step"] = round(1000.0 * t_inf / max(1, steps), 4)
        rows.append(summ)
    return rows


def aggregate_rows(rows: list[dict]) -> dict:
    rets = np.array([r["return"] for r in rows], dtype=np.float64)
    return {
        "n_episodes": len(rows),
        "mean_return": round(float(rets.mean()), 4),
        "std_return": round(float(rets.std(ddof=1)) if len(rets) > 1 else 0.0, 4),
        "mean_icu_aoi_s": round(float(np.mean([r["icu_mean_aoi_s"] for r in rows])), 4),
        "max_icu_peak_s": round(float(np.max([r["icu_max_peak_s"] for r in rows])), 4),
        "icu_violations": int(np.sum([r["icu_violations"] for r in rows])),
        "icu_pairs": int(10 * len(rows)),
        "icu_violation_rate_pct": round(100.0 * sum(r["icu_violations"] for r in rows) / max(1, 10 * len(rows)), 3),
        "mean_icu_pdr": round(float(np.mean([r["icu_pdr"] for r in rows])), 6),
        "min_icu_pdr": round(float(np.min([r["icu_pdr"] for r in rows])), 6),
        "mean_gw_handovers": round(float(np.mean([r["total_gw_handovers"] for r in rows])), 2),
        "mean_ris_switches": round(float(np.mean([r["total_ris_switches"] for r in rows])), 2),
        "icu_cons_med_uw": round(float(np.median([r["icu_cons_med_uw"] for r in rows])), 2),
        "icu_harv_med_uw": round(float(np.median([r["icu_harv_med_uw"] for r in rows])), 2),
        "mean_all_neutral": round(float(np.mean([r["all_neutral_count"] for r in rows])), 2),
        "mean_duty": round(float(np.mean([r["mean_duty"] for r in rows])), 4),
        "mean_tx_dbm": round(float(np.mean([r["mean_tx_dbm"] for r in rows])), 3),
        "max_tx_dbm": round(float(np.max([r["max_tx_dbm"] for r in rows])), 3),
        "max_ledger_residual_j": float(np.max([r["max_ledger_residual_j"] for r in rows])),
        "all_conservation_ok": bool(all(r["conservation_ok"] for r in rows)),
        "mean_inf_ms_per_step": round(float(np.mean([r["inference_ms_per_step"] for r in rows])), 4),
    }


def eval_scenario_worker(sc: str) -> tuple[str, dict]:
    torch.set_num_threads(1)
    env = HospitalV4Env(scenario=sc, episode_duration_s=EP_DURATION_S)
    ddm = make_agent("mahdrl-ddm-v4", env.agent_obs_dim, env.n_agents, 0)
    ddm.load_state_dict(torch.load(TRAIN_OUT / "final-mahdrl-ddm-v4-s0" / "final.pt", weights_only=True))
    res = {
        "fixed": aggregate_rows(eval_controller(FixedBestController(11), env, FINAL_EVAL_SEEDS)),
        "heuristic": aggregate_rows(eval_controller(AdaptivePhysicsHeuristic(11), env, FINAL_EVAL_SEEDS)),
        "greedy": aggregate_rows(eval_controller(GreedyChannelAwareController(11), env, FINAL_EVAL_SEEDS)),
        "mahdrl-ddm-v4": aggregate_rows(eval_controller(ddm, env, FINAL_EVAL_SEEDS)),
    }
    print(f"[FINAL SCEN {sc:22s}] fixed={res['fixed']['mean_return']:7.2f} heur={res['heuristic']['mean_return']:7.2f} ddm={res['mahdrl-ddm-v4']['mean_return']:7.2f} pdr={res['mahdrl-ddm-v4']['mean_icu_pdr']:.4f} neut={res['mahdrl-ddm-v4']['mean_all_neutral']:.1f}", flush=True)
    return sc, res


def eval_ablation_worker(spec: tuple[str, dict, dict]) -> tuple[str, dict]:
    name, env_kw, ag_kw = spec
    torch.set_num_threads(1)
    env = HospitalV4Env(scenario="combined_worst_case", episode_duration_s=EP_DURATION_S, **env_kw)
    ag = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=0, batch_size=BATCH_SIZE, **ag_kw)
    sd = torch.load(TRAIN_OUT / "final-mahdrl-ddm-v4-s0" / "final.pt", weights_only=True)
    ag.dqn.load_state_dict(sd["dqn"])
    ag.actor.load_state_dict(sd["actor"])
    ag.ddpg_critic.load_state_dict(sd["ddpg_critic"])
    if ag.mixer is not None and "mixer" in sd:
        ag.mixer.load_state_dict(sd["mixer"])
    agg = aggregate_rows(eval_controller(ag, env, FINAL_EVAL_SEEDS))
    print(f"[FINAL ABL  {name:30s}] ret={agg['mean_return']:7.2f} viol={agg['icu_violations']:3d}/300 pdr={agg['mean_icu_pdr']:.4f} neut={agg['mean_all_neutral']:.1f}/110", flush=True)
    return name, agg


def paired_stats(a: np.ndarray, b: np.ndarray, seed: int = 2026) -> dict:
    diff = a - b
    mean_d = float(diff.mean())
    std_d = float(diff.std(ddof=1)) if len(diff) > 1 else 0.0
    cohen_d = mean_d / std_d if std_d > 1e-12 else 0.0
    rng = np.random.default_rng(seed)
    boots = np.array([rng.choice(diff, size=len(diff), replace=True).mean() for _ in range(2000)])
    ci_lo, ci_hi = float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))
    try:
        res = stats.wilcoxon(diff, alternative="two-sided") if not np.allclose(diff, 0.0) else None
        stat_w, p_val = (float(res.statistic), float(res.pvalue)) if res else (0.0, 1.0)
    except Exception:
        stat_w, p_val = 0.0, 1.0
    return {"mean_diff": round(mean_d, 4), "ci95_low": round(ci_lo, 4), "ci95_high": round(ci_hi, 4),
            "cohens_d": round(cohen_d, 4), "wilcoxon_stat": round(stat_w, 2), "p_value": p_val}


def holm_bonferroni(p_vals: list[float]) -> list[float]:
    m = len(p_vals)
    order = np.argsort(p_vals)
    adj = np.zeros(m, dtype=np.float64)
    rmax = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, p_vals[idx] * (m - rank))
        rmax = max(rmax, val)
        adj[idx] = rmax
    return [float(x) for x in adj]


def main() -> None:
    TRAIN_OUT.mkdir(parents=True, exist_ok=True)
    t_all = time.monotonic()

    (OUT / "preregistered_final_protocol.json").write_text(json.dumps({
        "date": "2026-12-25",
        "training_seeds": TRAIN_SEEDS,
        "episodes_per_seed": EPISODES,
        "final_eval_seeds": f"{FINAL_EVAL_SEEDS[0]}-{FINAL_EVAL_SEEDS[-1]} (n=30, strictly independent)",
        "fixes_applied": [
            "Instantaneous ON-time RF power for Schottky rectenna efficiency (energy_ledger_v4.py)",
            "Energy-aware minimum feasible charging duty projection (mahdrl_ddm_v4.py)",
            "Huber critic loss + 0.1 reward scaling + pre/post-clip grad norm logging (mahdrl_ddm_v4.py)",
            "Deadline-aware ICU stale-packet replacement + AFH retry frequency diversity (ble_link_v4.py)",
        ],
    }, indent=2) + "\n")

    algos = ["dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm-v4"]
    tasks = [(a, s) for a in algos for s in TRAIN_SEEDS]

    print(f"=== PHASE 1: Retraining {len(tasks)} runs ({WORKERS} parallel workers) ===", flush=True)
    with mp.Pool(processes=WORKERS) as pool:
        train_results = pool.map(train_worker, tasks)
    (OUT / "training_summary.json").write_text(json.dumps(train_results, indent=2) + "\n")

    print("=== PHASE 2: Independent 30-seed evaluation (99001-99030) ===", flush=True)
    env_wc = HospitalV4Env(scenario="combined_worst_case", episode_duration_s=EP_DURATION_S)
    eval_main: dict[str, dict] = {}
    per_seed_rets: dict[str, np.ndarray] = {}

    for name, ctrl in {
        "random": RandomController(11, seed=42),
        "fixed": FixedBestController(11),
        "heuristic": AdaptivePhysicsHeuristic(11),
        "greedy": GreedyChannelAwareController(11),
    }.items():
        rows = eval_controller(ctrl, env_wc, FINAL_EVAL_SEEDS)
        eval_main[name] = aggregate_rows(rows)
        per_seed_rets[name] = np.array([r["return"] for r in rows], dtype=np.float64)
        a = eval_main[name]
        print(f"[FINAL EVAL {name:16s}] ret={a['mean_return']:7.2f} viol={a['icu_violations']:2d}/{a['icu_pairs']} ({a['icu_violation_rate_pct']:4.1f}%) pdr={a['mean_icu_pdr']:.4f} neut={a['mean_all_neutral']:.1f}/110 ho={a['mean_gw_handovers']:.1f}", flush=True)

    for algo in algos:
        all_rows, seed_rets = [], []
        for s in TRAIN_SEEDS:
            ag = make_agent(algo, env_wc.agent_obs_dim, env_wc.n_agents, s)
            ag.load_state_dict(torch.load(TRAIN_OUT / f"final-{algo}-s{s}" / "final.pt", weights_only=True))
            rows = eval_controller(ag, env_wc, FINAL_EVAL_SEEDS)
            all_rows.extend(rows)
            seed_rets.append([r["return"] for r in rows])
        eval_main[algo] = aggregate_rows(all_rows)
        per_seed_rets[algo] = np.mean(np.array(seed_rets, dtype=np.float64), axis=0)
        a = eval_main[algo]
        print(f"[FINAL EVAL {algo:16s}] ret={a['mean_return']:7.2f} viol={a['icu_violations']:2d}/{a['icu_pairs']} ({a['icu_violation_rate_pct']:4.1f}%) pdr={a['mean_icu_pdr']:.4f} neut={a['mean_all_neutral']:.1f}/110 ho={a['mean_gw_handovers']:.1f} duty={a['mean_duty']:.3f} tx={a['mean_tx_dbm']:+.2f}dBm", flush=True)

    comp = ["random", "fixed", "heuristic", "greedy", "dqn", "ddpg", "qmix", "dueling-per-dqn"]
    stat_rows, p_list = {}, []
    for c in comp:
        st = paired_stats(per_seed_rets["mahdrl-ddm-v4"], per_seed_rets[c])
        stat_rows[f"mahdrl_vs_{c}"] = st
        p_list.append(st["p_value"])
    for c, pa in zip(comp, holm_bonferroni(p_list)):
        stat_rows[f"mahdrl_vs_{c}"]["p_holm"] = pa
        stat_rows[f"mahdrl_vs_{c}"]["significant_005"] = bool(pa < 0.05)

    (OUT / "eval_combined_worst_case_99001_99030.json").write_text(json.dumps({
        "eval_seeds": "99001-99030 (strictly independent)",
        "controllers": eval_main,
        "statistical_comparisons": stat_rows,
    }, indent=2) + "\n")

    print("=== PHASE 3: Parallel 11-scenario robustness (99001-99030) ===", flush=True)
    with mp.Pool(processes=WORKERS) as pool:
        rob = dict(pool.map(eval_scenario_worker, list(SCENARIOS_V4)))
    (OUT / "scenario_robustness_99001_99030.json").write_text(json.dumps(rob, indent=2) + "\n")

    print("=== PHASE 4: Parallel 9-configuration ablation (99001-99030) ===", flush=True)
    abl_specs = [
        ("full_mahdrl_ddm_v4", {}, {"energy_projection": True}),
        ("without_energy_projection", {}, {"energy_projection": False}),
        ("dqn_without_ddpg", {}, {"use_ddpg": False, "energy_projection": False}),
        ("ddpg_without_adaptive_discrete", {}, {"use_adaptive_discrete": False, "energy_projection": True}),
        ("hybrid_without_qmix", {}, {"use_qmix": False, "energy_projection": True}),
        ("single_ris", {"dual_ris": False}, {"energy_projection": True}),
        ("fixed_ris", {"fixed_ris": True}, {"energy_projection": True}),
        ("fixed_charging", {"fixed_charging": True}, {"energy_projection": True}),
        ("no_gateway_redundancy", {"gateway_redundancy": False}, {"energy_projection": True}),
    ]
    with mp.Pool(processes=min(WORKERS, len(abl_specs))) as pool:
        abl = dict(pool.map(eval_ablation_worker, abl_specs))
    (OUT / "ablation_99001_99030.json").write_text(json.dumps(abl, indent=2) + "\n")
    print(f"=== FINAL OPTIMIZED RUN DONE in {time.monotonic() - t_all:.1f}s ===", flush=True)


if __name__ == "__main__":
    main()
