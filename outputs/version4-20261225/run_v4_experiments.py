"""MAHDRL Version 4 — Full multi-seed training, 30-seed eval, stats & ablations."""
from __future__ import annotations

import csv
import json
import math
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

OUT = ROOT / "outputs/version4-20261225"
TRAIN_OUT = OUT / "trained"
EPISODES = 150
EP_DURATION_S = 30.0
TRAIN_SEEDS = [0, 1, 2]
EVAL_SEEDS = list(range(98001, 98031))
BATCH_SIZE = 64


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
        return MAHDRLDDMV4Agent(obs_dim, n_agents, seed=seed, batch_size=BATCH_SIZE)
    raise ValueError(f"Unknown trainable algo: {algo}")


def train_worker(task: tuple[str, int]) -> dict:
    algo, seed = task
    torch.set_num_threads(1)
    env = HospitalV4Env(scenario="combined_worst_case", episode_duration_s=EP_DURATION_S)
    agent = make_agent(algo, env.agent_obs_dim, env.n_agents, seed)
    run_dir = TRAIN_OUT / f"v4-{algo}-s{seed}"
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
    print(f"[TRAIN DONE] v4-{algo}-s{seed} final10={np.mean(ep_rewards[-10:]):.2f} wall={wall_s}s", flush=True)
    return {
        "algo": algo,
        "seed": seed,
        "episodes": EPISODES,
        "steps": total_steps,
        "wall_s": wall_s,
        "train_rewards": [round(x, 4) for x in ep_rewards],
        "final10_reward": round(float(np.mean(ep_rewards[-10:])), 4),
    }


def eval_controller(ctrl, env: HospitalV4Env, seeds: list[int]) -> list[dict]:
    rows = []
    for s in seeds:
        obs, info = env.reset(seed=int(s))
        mask = info["action_mask"]
        tot_r = 0.0
        t_inf = 0.0
        steps = 0
        done = False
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


def paired_stats(a: np.ndarray, b: np.ndarray, seed: int = 2026) -> dict:
    diff = a - b
    mean_d = float(diff.mean())
    std_d = float(diff.std(ddof=1)) if len(diff) > 1 else 0.0
    cohen_d = mean_d / std_d if std_d > 1e-12 else 0.0
    rng = np.random.default_rng(seed)
    boots = np.array([rng.choice(diff, size=len(diff), replace=True).mean() for _ in range(2000)])
    ci_lo, ci_hi = float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))
    try:
        if np.allclose(diff, 0.0):
            stat_w, p_val = 0.0, 1.0
        else:
            res = stats.wilcoxon(diff, alternative="two-sided")
            stat_w, p_val = float(res.statistic), float(res.pvalue)
    except Exception:
        stat_w, p_val = 0.0, 1.0
    return {
        "mean_diff": round(mean_d, 4),
        "ci95_low": round(ci_lo, 4),
        "ci95_high": round(ci_hi, 4),
        "cohens_d": round(cohen_d, 4),
        "wilcoxon_stat": round(stat_w, 2),
        "p_value": p_val,
    }


def holm_bonferroni(p_vals: list[float]) -> list[float]:
    m = len(p_vals)
    order = np.argsort(p_vals)
    adj = np.zeros(m, dtype=np.float64)
    running_max = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, p_vals[idx] * (m - rank))
        running_max = max(running_max, val)
        adj[idx] = running_max
    return [float(x) for x in adj]


def main() -> None:
    TRAIN_OUT.mkdir(parents=True, exist_ok=True)
    t_all = time.monotonic()

    algos = ["dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm-v4"]
    tasks = [(a, s) for a in algos for s in TRAIN_SEEDS]

    print(f"=== PHASE 1: Training {len(tasks)} runs ({len(algos)} algos x {len(TRAIN_SEEDS)} seeds) ===", flush=True)
    with mp.Pool(processes=6) as pool:
        train_results = pool.map(train_worker, tasks)
    (OUT / "training_summary.json").write_text(json.dumps(train_results, indent=2) + "\n")

    print("=== PHASE 2: 30-seed unseen evaluation on combined_worst_case (98001-98030) ===", flush=True)
    env_wc = HospitalV4Env(scenario="combined_worst_case", episode_duration_s=EP_DURATION_S)
    eval_main: dict[str, dict] = {}
    per_seed_returns: dict[str, np.ndarray] = {}

    non_learn = {
        "random": RandomController(env_wc.n_agents, seed=42),
        "fixed": FixedBestController(env_wc.n_agents),
        "heuristic": AdaptivePhysicsHeuristic(env_wc.n_agents),
        "greedy": GreedyChannelAwareController(env_wc.n_agents),
    }
    for name, ctrl in non_learn.items():
        rows = eval_controller(ctrl, env_wc, EVAL_SEEDS)
        eval_main[name] = {"aggregate": aggregate_rows(rows), "per_seed": rows}
        per_seed_returns[name] = np.array([r["return"] for r in rows], dtype=np.float64)
        a = eval_main[name]["aggregate"]
        print(f"[EVAL {name:16s}] ret={a['mean_return']:7.2f} viol={a['icu_violations']:3d}/300 pdr={a['mean_icu_pdr']:.4f} neut={a['mean_all_neutral']:.1f}/110 ho={a['mean_gw_handovers']:.1f}", flush=True)

    for algo in algos:
        all_rows = []
        seed_mean_rets = []
        for s in TRAIN_SEEDS:
            ag = make_agent(algo, env_wc.agent_obs_dim, env_wc.n_agents, s)
            ag.load_state_dict(torch.load(TRAIN_OUT / f"v4-{algo}-s{s}" / "final.pt", weights_only=True))
            rows = eval_controller(ag, env_wc, EVAL_SEEDS)
            all_rows.extend(rows)
            seed_mean_rets.append([r["return"] for r in rows])
        eval_main[algo] = {"aggregate": aggregate_rows(all_rows), "per_seed_seed0": all_rows[:30]}
        # Mean across 3 training seeds per unseen eval seed -> n=30 paired samples
        per_seed_returns[algo] = np.mean(np.array(seed_mean_rets, dtype=np.float64), axis=0)
        a = eval_main[algo]["aggregate"]
        print(f"[EVAL {algo:16s}] ret={a['mean_return']:7.2f} viol={a['icu_violations']:3d}/900 pdr={a['mean_icu_pdr']:.4f} neut={a['mean_all_neutral']:.1f}/110 ho={a['mean_gw_handovers']:.1f}", flush=True)

    # Statistical comparisons: MAHDRL-DDM-V4 vs all other 8 controllers
    stat_rows = {}
    p_list = []
    comp_names = ["random", "fixed", "heuristic", "greedy", "dqn", "ddpg", "qmix", "dueling-per-dqn"]
    for cname in comp_names:
        st = paired_stats(per_seed_returns["mahdrl-ddm-v4"], per_seed_returns[cname])
        stat_rows[f"mahdrl_v4_vs_{cname}"] = st
        p_list.append(st["p_value"])
    p_adj = holm_bonferroni(p_list)
    for cname, pa in zip(comp_names, p_adj):
        stat_rows[f"mahdrl_v4_vs_{cname}"]["p_holm"] = pa
        stat_rows[f"mahdrl_v4_vs_{cname}"]["significant_005"] = bool(pa < 0.05)

    (OUT / "eval_combined_worst_case_30seeds.json").write_text(json.dumps({
        "eval_seeds": f"{EVAL_SEEDS[0]}-{EVAL_SEEDS[-1]}",
        "controllers": {k: v["aggregate"] for k, v in eval_main.items()},
        "statistical_comparisons": stat_rows,
    }, indent=2) + "\n")

    print("=== PHASE 3: Cross-scenario robustness (all 11 scenarios, n=30 unseen seeds) ===", flush=True)
    # Use seed 0 trained MAHDRL-DDM-V4 for fast 11-scenario matrix vs Fixed & Heuristic
    best_ddm = make_agent("mahdrl-ddm-v4", env_wc.agent_obs_dim, env_wc.n_agents, 0)
    best_ddm.load_state_dict(torch.load(TRAIN_OUT / "v4-mahdrl-ddm-v4-s0" / "final.pt", weights_only=True))
    robust: dict[str, dict] = {}
    for sc in SCENARIOS_V4:
        env_sc = HospitalV4Env(scenario=sc, episode_duration_s=EP_DURATION_S)
        robust[sc] = {
            "fixed": aggregate_rows(eval_controller(FixedBestController(11), env_sc, EVAL_SEEDS)),
            "heuristic": aggregate_rows(eval_controller(AdaptivePhysicsHeuristic(11), env_sc, EVAL_SEEDS)),
            "greedy": aggregate_rows(eval_controller(GreedyChannelAwareController(11), env_sc, EVAL_SEEDS)),
            "mahdrl-ddm-v4": aggregate_rows(eval_controller(best_ddm, env_sc, EVAL_SEEDS)),
        }
        print(f"[SCEN {sc:22s}] fixed={robust[sc]['fixed']['mean_return']:7.2f} heur={robust[sc]['heuristic']['mean_return']:7.2f} ddm={robust[sc]['mahdrl-ddm-v4']['mean_return']:7.2f}", flush=True)
    (OUT / "scenario_robustness_30seeds.json").write_text(json.dumps(robust, indent=2) + "\n")

    print("=== PHASE 4: 8-configuration Ablation Study on combined_worst_case (98001-98030) ===", flush=True)
    ablation_defs = [
        ("full_mahdrl_ddm_v4", {}, {}),
        ("dqn_without_ddpg", {}, {"use_ddpg": False}),
        ("ddpg_without_adaptive_discrete", {}, {"use_adaptive_discrete": False}),
        ("hybrid_without_qmix", {}, {"use_qmix": False}),
        ("single_ris", {"dual_ris": False}, {}),
        ("fixed_ris", {"fixed_ris": True}, {}),
        ("fixed_charging", {"fixed_charging": True}, {}),
        ("no_gateway_redundancy", {"gateway_redundancy": False}, {}),
    ]
    ablations: dict[str, dict] = {}
    for name, env_kw, ag_kw in ablation_defs:
        env_ab = HospitalV4Env(scenario="combined_worst_case", episode_duration_s=EP_DURATION_S, **env_kw)
        ag_ab = MAHDRLDDMV4Agent(env_ab.agent_obs_dim, env_ab.n_agents, seed=0, batch_size=BATCH_SIZE, **ag_kw)
        if not ag_kw:
            # Reuse trained full MAHDRL-DDM-V4 weights
            ag_ab.load_state_dict(torch.load(TRAIN_OUT / "v4-mahdrl-ddm-v4-s0" / "final.pt", weights_only=True))
        else:
            # Load matching sub-modules from trained checkpoint
            sd = torch.load(TRAIN_OUT / "v4-mahdrl-ddm-v4-s0" / "final.pt", weights_only=True)
            ag_ab.dqn.load_state_dict(sd["dqn"])
            ag_ab.actor.load_state_dict(sd["actor"])
            ag_ab.ddpg_critic.load_state_dict(sd["ddpg_critic"])
            if ag_ab.mixer is not None and "mixer" in sd:
                ag_ab.mixer.load_state_dict(sd["mixer"])
        rows = eval_controller(ag_ab, env_ab, EVAL_SEEDS)
        ablations[name] = aggregate_rows(rows)
        print(f"[ABL  {name:30s}] ret={ablations[name]['mean_return']:7.2f} viol={ablations[name]['icu_violations']:3d}/300 pdr={ablations[name]['mean_icu_pdr']:.4f} neut={ablations[name]['mean_all_neutral']:.1f}/110", flush=True)
    (OUT / "ablation_30seeds.json").write_text(json.dumps(ablations, indent=2) + "\n")

    print(f"=== ALL DONE in {time.monotonic() - t_all:.1f}s ===", flush=True)


if __name__ == "__main__":
    main()
