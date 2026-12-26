"""Training loop of the final study (5 learned controllers x 3 seeds x 150 episodes).

Same procedure as ``train_worker`` in ``outputs/mahdrl-5hz-final-20261225/run_5hz_final.py``,
which produced the frozen checkpoints: 30 s ``combined_worst_case`` episodes, epsilon
decaying from 1.0 to 0.05 over the first 40% of steps, updates once the replay buffer
holds one batch (64), a checkpoint every 10 episodes and ``final.pt`` at the end.

Training writes only into a new, empty folder. It never touches the frozen checkpoints.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import torch

from .checkpoints import CHECKPOINT_NAME, FINAL_CHECKPOINT_ROOT, LEARNED, canonical_name, new_agent
from .config import CANONICAL_CONFIG
from .environment import HospitalEnv
from .evaluation import assert_writable_output

EPISODES = 150
EPISODE_DURATION_S = 30.0
BATCH_SIZE = 64
CHECKPOINT_EVERY = 10


def train(algo: str, seed: int, out_dir: str | Path, episodes: int = EPISODES,
          episode_duration_s: float = EPISODE_DURATION_S, config_path: str | Path = CANONICAL_CONFIG) -> dict:
    algo = canonical_name(algo)
    if algo not in LEARNED:
        raise ValueError(f"{algo} is not a learned controller")
    out = assert_writable_output(Path(out_dir))
    if out.resolve() == FINAL_CHECKPOINT_ROOT.resolve() or FINAL_CHECKPOINT_ROOT.resolve() in out.resolve().parents:
        raise PermissionError("refusing to train into the frozen checkpoint folder")
    run_dir = out / f"hz5-{CHECKPOINT_NAME[algo]}-s{seed}"
    if run_dir.exists() and any(run_dir.iterdir()):
        raise FileExistsError(f"{run_dir} is not empty; choose a new output folder")
    run_dir.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    env = HospitalEnv(config_path=config_path, scenario="combined_worst_case", episode_duration_s=episode_duration_s)
    agent = new_agent(algo, env.agent_obs_dim, env.n_agents, seed=seed, batch_size=BATCH_SIZE)
    log_path = run_dir / "train-log.jsonl"

    t0 = time.monotonic()
    total_steps = 0
    eps_decay = max(1, int(0.40 * episodes * env.max_steps))
    ep_rewards: list[float] = []
    last_metrics: dict = {}
    eps = 1.0
    for ep in range(episodes):
        obs, info = env.reset(seed=seed * 100_003 + ep + 1)
        if hasattr(agent, "prev_duty"):
            agent.prev_duty[:] = 0.85
        mask = info["action_mask"]
        ep_r, upd_list = 0.0, []
        for _ in range(env.max_steps):
            eps = max(0.05, 1.0 - 0.95 * (total_steps / eps_decay))
            disc, cont = agent.act(obs, mask, greedy=False, eps=eps)
            nobs, r, term, trunc, ninfo = env.step(disc, cont)
            nmask = ninfo["action_mask"]
            if algo == "mahdrl-ddm":
                agent.remember(
                    obs, disc, cont, r, nobs, term or trunc, mask, nmask,
                    icu_viol=float(ninfo.get("icu_viol", 0)),
                    energy_deficit=float(np.mean(np.maximum(0.0, env.last_cons_uw - env.last_harv_uw) / 500.0)),
                )
            else:
                agent.remember(obs, disc, cont, r, nobs, term or trunc, mask, nmask)
            if total_steps >= BATCH_SIZE:
                m = agent.update()
                if m:
                    upd_list.append(m)
            obs, mask = nobs, nmask
            ep_r += r
            total_steps += 1
        ep_rewards.append(float(ep_r))
        rec = {"ep": ep + 1, "reward": round(float(ep_r), 4), "eps": round(float(eps), 4)}
        if upd_list:
            for k in upd_list[-1]:
                rec[k] = round(float(np.mean([u[k] for u in upd_list])), 6)
            last_metrics = {k: rec[k] for k in upd_list[-1]}
        with log_path.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
        if (ep + 1) % CHECKPOINT_EVERY == 0:
            torch.save(agent.state_dict(), run_dir / f"ep-{ep + 1:04d}.pt")
    torch.save(agent.state_dict(), run_dir / "final.pt")
    return {
        "algo": algo, "seed": seed, "episodes": episodes,
        "elapsed_s": round(time.monotonic() - t0, 2),
        "mean_last_20": round(float(np.mean(ep_rewards[-20:])), 4),
        "best_ep_reward": round(float(np.max(ep_rewards)), 4),
        "icu_gen_last_ep": int(np.sum(env.ble.generated[100:110])),
        "norm_gen_last_ep": int(np.sum(env.ble.generated[:100])),
        "last_metrics": last_metrics,
    }


def plan(algos=LEARNED, seeds=(0, 1, 2), episodes: int = EPISODES) -> dict:
    """What a training run would do, without running it (used by ``mahdrl train --dry-run``)."""
    env = HospitalEnv(episode_duration_s=EPISODE_DURATION_S)
    steps = episodes * env.max_steps
    return {
        "algorithms": [canonical_name(a) for a in algos], "seeds": list(seeds), "episodes": episodes,
        "episode_duration_s": EPISODE_DURATION_S, "steps_per_run": steps,
        "epsilon": "1.0 -> 0.05 over first 40% of steps", "batch_size": BATCH_SIZE,
        "checkpoint_every_episodes": CHECKPOINT_EVERY, "config": str(CANONICAL_CONFIG),
        "measured_wall_time_per_run_s": "about 280-340 s per run on this laptop (training_summary_5hz.json)",
    }
