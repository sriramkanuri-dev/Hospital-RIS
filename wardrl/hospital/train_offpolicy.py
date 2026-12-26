"""Off-policy trainer for DQN, QMIX, DDPG and the proposed MAHDRL-DDM variant.

One process, one seed. Periodic checkpoints include networks, optimisers, replay
buffer, RNG states and the environment position, so ``--resume`` continues
exactly. Greedy evaluation runs on held-out seeds. Hierarchical PPO keeps its own
trainer (``wardrl.hospital.train``); this module never touches PPO checkpoints.

Example (smoke): python -m wardrl.hospital.train_offpolicy --algo qmix --steps 200 --output outputs/x
Full-scale runs are not launched by this project without explicit authorisation.
"""
from __future__ import annotations

import argparse
import json
import pickle
import random
import time
from pathlib import Path

import numpy as np
import torch

from .gym_env import HospitalGymEnv
from .mahdrl_hybrid import MAHDRLDDMAgent
from .rl_baselines import AgentConfig, DDPGAgent, DQNAgent, QMIXAgent
from .settings import HospitalSettings

ALGOS = {"dqn": DQNAgent, "qmix": QMIXAgent, "ddpg": DDPGAgent, "mahdrl-ddm": MAHDRLDDMAgent}
ROOT = Path(__file__).resolve().parents[2]
REWARD_PROFILES = ("primary", "freshness", "joint", "curriculum-joint")
EPSILON_DECAY_FRACTION = .2


def reward_flags(profile):
    """Same mapping as persistent_hospital --reward-profile (and PPO's experiment='curriculum' + joint_control)."""
    return {"freshness": profile in {"freshness", "curriculum-joint"}, "joint": profile in {"joint", "curriculum-joint"}}


NS3_SRC = Path(__file__).resolve().parents[2] / "NS-3 Simulation" / "src"


def _ns3_path():
    import sys
    if str(NS3_SRC) not in sys.path:
        sys.path.insert(0, str(NS3_SRC))


def episode_seed(args, episode):
    """Training-episode seed; never 0 because the ns-3 binary rejects seed 0."""
    return args.seed * 100_003 + episode + 1


def make_env(args, settings=None):
    if args.env == "ns3":
        _ns3_path()
        from hospital_ns3.gym_ns3 import Ns3HospitalGymEnv
        # Issue 06 flags already set --reward-profile=curriculum-joint; a later flag overrides it.
        return Ns3HospitalGymEnv(config=args.config, duration=args.episode_s, ris_policy=args.ris_policy,
                                 extra_flags=(f"--reward-profile={args.reward_profile}",),
                                 output_dir=Path(args.output) / "ns3-episodes")
    if settings is None:
        settings = HospitalSettings.load(args.config) if args.config else None
    return HospitalGymEnv(settings, max_steps=args.max_steps,
                          action_mode="continuous" if args.algo == "ddpg" else "discrete",
                          ris_switch_penalty=args.ris_switch_penalty,
                          assoc_switch_penalty=args.assoc_switch_penalty,
                          ris_min_rssi_dbm=args.ris_min_rssi_dbm,
                          **reward_flags(args.reward_profile))


def agent_config(args, n_agents, obs_dim):
    decay = args.epsilon_decay_steps
    if decay is None:
        decay = max(1, int(EPSILON_DECAY_FRACTION * args.steps))
    extra = {k: v for k, v in (("lr", args.lr), ("buffer_capacity", args.buffer_capacity),
                               ("target_tau", args.target_tau), ("mixer_norm", args.mixer_norm)) if v is not None}
    return AgentConfig(n_agents=n_agents, obs_dim=obs_dim, seed=args.seed, device=args.device,
                       batch_size=args.batch_size, epsilon_decay_steps=decay, **extra)


def _act(agent, env, obs, greedy):
    if isinstance(agent, MAHDRLDDMAgent):
        index, cont = agent.act(obs, greedy=greedy)
        return agent.ward_actions(env, index, cont), (index, cont)
    if isinstance(agent, DDPGAgent):
        action = agent.act(obs, greedy=greedy)       # float (wards, 2); both envs accept the continuous contract
        return action, (action,)
    vector, index = agent.act(obs, greedy=greedy)
    return vector, (index,)


def evaluate(agent, env, seeds):
    scores = []
    for seed in seeds:
        obs, _ = env.reset(seed=int(seed))
        total, done = 0., False
        while not done:
            action, _ = _act(agent, env, obs, greedy=True)
            obs, reward, terminated, truncated, _ = env.step(action)
            total += reward
            done = terminated or truncated
        scores.append(total)
    return float(np.mean(scores)), scores


def _state_path(output):
    return Path(output) / "trainer-state.pkl"


def save_all(agent, output, extra):
    output = Path(output)
    agent.save(output / "agent.pt")
    with open(_state_path(output).with_suffix(".tmp"), "wb") as stream:
        pickle.dump({"buffer": agent.buffer.items, "position": agent.buffer.position,
                     "buffer_rng": agent.buffer.rng.bit_generator.state, "agent_rng": agent.rng.bit_generator.state,
                     "torch_rng": torch.get_rng_state(), "numpy_rng": np.random.get_state(),
                     "python_rng": random.getstate(), **extra}, stream)
    _state_path(output).with_suffix(".tmp").replace(_state_path(output))


def load_all(agent, output):
    agent.load(Path(output) / "agent.pt")
    with open(_state_path(output), "rb") as stream:     # locally written by save_all only
        state = pickle.load(stream)
    agent.buffer.items, agent.buffer.position = state["buffer"], state["position"]
    agent.buffer.rng.bit_generator.state = state["buffer_rng"]
    agent.rng.bit_generator.state = state["agent_rng"]
    torch.set_rng_state(state["torch_rng"]); np.random.set_state(state["numpy_rng"]); random.setstate(state["python_rng"])
    return state


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--algo", choices=ALGOS, required=True)
    ap.add_argument("--env", choices=("python", "ns3"), default="python")
    ap.add_argument("--config", help="hospital settings JSON (default: the 110-patient Issue 06 config for both envs)")
    ap.add_argument("--output", required=True, help="new output directory (never a historical one)")
    ap.add_argument("--steps", type=int, required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--device", default="auto")
    ap.add_argument("--max-steps", type=int, default=200, help="Python env episode length")
    ap.add_argument("--episode-s", type=float, default=60., help="ns-3 episode duration")
    ap.add_argument("--ris-policy", default="controller", help="ns-3 RIS policy (controller lets the agent act)")
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--checkpoint-every", type=int, default=1000)
    ap.add_argument("--eval-seeds", default="", help="comma-separated held-out seeds for greedy evaluation")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--reward-profile", choices=REWARD_PROFILES, default="curriculum-joint",
                    help="training reward (default matches the PPO checkpoint and the ns-3 Issue 06 evaluation)")
    ap.add_argument("--epsilon-decay-steps", type=int,
                    help=f"exploration decay length (default {EPSILON_DECAY_FRACTION:.0%} of --steps)")
    ap.add_argument("--lr", type=float, help="learning rate (default AgentConfig.lr)")
    ap.add_argument("--buffer-capacity", type=int, help="replay capacity (default AgentConfig.buffer_capacity)")
    ap.add_argument("--target-tau", type=float,
                    help="Polyak soft target update rate for DQN/QMIX (default 0.0 = hard updates)")
    ap.add_argument("--mixer-norm", choices=("none", "softmax"), default="none",
                    help="QMixer hypernetwork normalization: 'none' (legacy) or 'softmax' (bounded gain <= 1)")
    ap.add_argument("--ris-switch-penalty", type=float, default=0.0,
                    help="opt-in per-ward RIS code-change penalty in Python env reward (default 0.0)")
    ap.add_argument("--assoc-switch-penalty", type=float, default=0.0,
                    help="opt-in per-ward AP-association mode change penalty in Python env reward (default 0.0)")
    ap.add_argument("--ris-min-rssi-dbm", type=float, default=None,
                    help="opt-in joint RIS coverage-mask floor (dBm); unsafe codes fall back to coverage_code()")
    ap.add_argument("--snapshot-every-episodes", type=int, default=0,
                    help="if >0, save agent snapshots every N completed episodes under output/snapshots/")
    return ap


def reconcile_log_on_resume(log_path: Path, resume_step: int, resume_episode: int) -> int:
    """Drop post-checkpoint log records on --resume so episodes are never duplicated.

    Returns the number of dropped trailing/overlapping records.
    """
    if not log_path.exists():
        return 0
    kept = []
    dropped = 0
    for line in log_path.read_text().splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if int(rec.get("step", -1)) <= int(resume_step) and int(rec.get("episode", -1)) < int(resume_episode):
            kept.append(line)
        else:
            dropped += 1
    if dropped:
        tmp = log_path.with_suffix(".jsonl.tmp")
        tmp.write_text(("\n".join(kept) + "\n") if kept else "")
        tmp.replace(log_path)
    return dropped


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.config is None:            # same 110-patient hospital for Python-env training and ns-3 evaluation
        _ns3_path()
        from hospital_ns3.gym_ns3 import DEFAULT_CONFIG
        args.config = str(DEFAULT_CONFIG)
    output = Path(args.output)
    if output.exists() and any(output.iterdir()) and not args.resume:
        ap.error(f"{output} is not empty; use a new directory or --resume")
    output.mkdir(parents=True, exist_ok=True)
    if args.resume and args.epsilon_decay_steps is None and _state_path(output).exists():
        with open(_state_path(output), "rb") as stream:     # locally written by save_all only
            saved = pickle.load(stream).get("args", {})
        args.epsilon_decay_steps = saved.get("epsilon_decay_steps")   # keep the run's original schedule
    if args.device == "cpu":
        import os
        n_threads = int(os.environ.get("OMP_NUM_THREADS", "1"))
        torch.set_num_threads(max(1, n_threads))
    env = make_env(args)
    agent = ALGOS[args.algo](agent_config(args, env.n_agents, env.agent_obs_dim))
    args.epsilon_decay_steps = agent.config.epsilon_decay_steps        # saved effective value
    step, episode, log = 0, 0, output / "train-log.jsonl"
    if args.resume:
        state = load_all(agent, output)
        step, episode = state["step"], state["episode"]
        reconcile_log_on_resume(log, step, episode)
    obs, _ = env.reset(seed=episode_seed(args, episode))
    episode_reward, started, due = 0., time.monotonic(), False
    ep_losses = {}
    try:
        while step < args.steps:
            action, memory = _act(agent, env, obs, greedy=False)
            next_obs, reward, terminated, truncated, _ = env.step(action)
            agent.remember(obs, *memory, reward, next_obs, terminated)
            loss = agent.update()
            if loss is not None:
                if not np.isfinite(np.ravel(loss)).all():
                    raise FloatingPointError(f"non-finite loss at step {step}")
                if isinstance(loss, (tuple, list)) and len(loss) == 2:
                    ep_losses.setdefault("critic_loss", []).append(float(loss[0]))
                    ep_losses.setdefault("actor_loss", []).append(float(loss[1]))
                elif args.algo == "qmix":
                    ep_losses.setdefault("mixer_loss", []).append(float(loss))
                else:
                    ep_losses.setdefault("td_loss", []).append(float(loss))
            obs, episode_reward, step = next_obs, episode_reward + reward, step + 1
            if terminated or truncated:
                rec = {"step": step, "episode": episode, "reward": episode_reward,
                       "updates": agent.updates, "wall_s": time.monotonic() - started,
                       "epsilon": (float(agent.epsilon) if hasattr(agent, "epsilon") else None),
                       "lr": float(agent.config.lr)}
                for lk, vals in ep_losses.items():
                    rec[lk] = float(np.mean(vals)) if vals else None
                # Keep mean_loss for backward compat on single-loss algos only.
                if "td_loss" in rec:
                    rec["mean_loss"] = rec["td_loss"]
                elif "mixer_loss" in rec:
                    rec["mean_loss"] = rec["mixer_loss"]
                with log.open("a") as stream:
                    stream.write(json.dumps(rec) + "\n")
                ep_losses.clear()
                episode += 1; episode_reward = 0.
                if args.snapshot_every_episodes > 0 and episode % args.snapshot_every_episodes == 0:
                    agent.save(output / "snapshots" / f"ep-{episode:04d}-step-{step}.pt")
                obs, _ = env.reset(seed=episode_seed(args, episode))
            due = due or step % args.checkpoint_every == 0
            at_boundary = terminated or truncated
            if (due and at_boundary) or step == args.steps:
                # Checkpoints wait for an episode boundary so --resume continues exactly; a final
                # mid-episode save resumes at the next episode (the partial episode is not replayed).
                save_all(agent, output, {"step": step, "episode": episode + (0 if at_boundary else 1),
                                         "args": vars(args)})
                due = False
        summary = {"algo": args.algo, "env": args.env, "config": args.config, "reward_profile": args.reward_profile,
                   "epsilon_decay_steps": agent.config.epsilon_decay_steps, "n_agents": env.n_agents, "obs_dim": env.agent_obs_dim, "steps": step, "updates": agent.updates,
                   "device": str(agent.device), "wall_s": time.monotonic() - started,
                   "note": "no performance claim without full training and matched evaluation"}
        if args.eval_seeds:
            seeds = [int(s) for s in args.eval_seeds.split(",") if s]
            summary["eval_mean_return"], summary["eval_returns"] = evaluate(agent, env, seeds)
        (output / "summary.json").write_text(json.dumps(summary, indent=1))
        print(json.dumps(summary))
        return summary
    finally:
        if hasattr(env, "close"):
            env.close()


if __name__ == "__main__":
    main()
