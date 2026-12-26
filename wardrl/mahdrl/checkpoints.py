"""Controller registry and loader for the frozen final checkpoints.

The nine controller configurations of the final study are listed in ``CONTROLLERS``.
Learned controllers load ``final.pt`` from ``FINAL_CHECKPOINT_ROOT`` exactly as the
final validation did (``outputs/mahdrl-final-gap0093-20261225/run_final_100801.py``).
Checkpoint folders keep their historical names (``hz5-<algo>-s<seed>``, and
``mahdrl-ddm-v4`` for the hybrid); the public name of the hybrid is ``mahdrl-ddm``.
Checkpoints are only read, never written.
"""
from __future__ import annotations

from pathlib import Path

import torch

from .baselines import AdaptivePhysicsHeuristic, FixedBestController, GreedyChannelAwareController, RandomController
from .config import ROOT
from .ddpg import DDPGAgent
from .dqn import DQNAgent, DuelingPERDQNAgent
from .hybrid import FINAL_HYBRID_KWARGS, MAHDRLDDMAgent
from .qmix import QMIXAgent

FINAL_CHECKPOINT_ROOT = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"
TRAIN_SEEDS = (0, 1, 2)

BASELINES = ("random", "fixed", "heuristic", "greedy")
LEARNED = ("dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm")
CONTROLLERS = BASELINES + LEARNED

#: Historical names accepted on input and the checkpoint-folder name for each public name.
ALIASES = {"mahdrl-ddm-v4": "mahdrl-ddm", "mahdrl": "mahdrl-ddm"}
CHECKPOINT_NAME = {"dqn": "dqn", "ddpg": "ddpg", "qmix": "qmix", "dueling-per-dqn": "dueling-per-dqn", "mahdrl-ddm": "mahdrl-ddm-v4"}

#: Historical PPO checkpoints (hierarchical PPO controller of the earlier Wi-Fi hospital study).
HISTORICAL_PPO_CHECKPOINTS = {
    "ppo_10000_update_best": ROOT / "outputs/guided-experiments-10000/icu-110-candidate/best.pt",
    "ppo_10000_update_final": ROOT / "outputs/guided-experiments-10000/icu-110-candidate/update-00010000.pt",
    "ppo_500_update_candidate": ROOT / "outputs/guided-experiments-10000/icu-110-candidate/candidates/full-actions-lr1e-4-seed42301/update-00000500.pt",
    **{f"ppo_500_update_{arm}_best": ROOT / f"outputs/guided-experiments-500/{arm}/best.pt"
       for arm in ("control", "curriculum", "freshness", "guided")},
}


def canonical_name(name: str) -> str:
    name = ALIASES.get(name, name)
    if name not in CONTROLLERS:
        raise ValueError(f"unknown controller {name!r}; choose from {', '.join(CONTROLLERS)}")
    return name


def checkpoint_path(name: str, train_seed: int, root: Path = FINAL_CHECKPOINT_ROOT, file: str = "final.pt") -> Path:
    name = canonical_name(name)
    if name not in LEARNED:
        raise ValueError(f"{name} has no checkpoint")
    return Path(root) / f"hz5-{CHECKPOINT_NAME[name]}-s{train_seed}" / file


def new_agent(name: str, obs_dim: int, n_agents: int, seed: int = 0, **agent_kwargs):
    """Construct an untrained agent with the final-study constructor arguments."""
    name = canonical_name(name)
    if name == "random":
        return RandomController(n_agents, seed=seed)
    if name == "fixed":
        return FixedBestController(n_agents)
    if name == "heuristic":
        return AdaptivePhysicsHeuristic(n_agents)
    if name == "greedy":
        return GreedyChannelAwareController(n_agents)
    if name == "dqn":
        return DQNAgent(obs_dim, n_agents, seed=seed, **agent_kwargs)
    if name == "ddpg":
        return DDPGAgent(obs_dim, n_agents, seed=seed, **agent_kwargs)
    if name == "qmix":
        return QMIXAgent(obs_dim, n_agents, seed=seed, **agent_kwargs)
    if name == "dueling-per-dqn":
        return DuelingPERDQNAgent(obs_dim, n_agents, seed=seed, **agent_kwargs)
    kw = dict(FINAL_HYBRID_KWARGS)
    kw.update(agent_kwargs)
    return MAHDRLDDMAgent(obs_dim, n_agents, seed=seed, **kw)


def load_controller(name: str, train_seed: int, obs_dim: int, n_agents: int, root: Path = FINAL_CHECKPOINT_ROOT,
                    file: str = "final.pt", **agent_kwargs):
    """Build a controller and, for learned ones, load its frozen weights (CPU)."""
    agent = new_agent(name, obs_dim, n_agents, seed=train_seed, **agent_kwargs)
    if canonical_name(name) in LEARNED:
        state = torch.load(checkpoint_path(name, train_seed, root, file), map_location="cpu", weights_only=False)
        agent.load_state_dict(state)
    return agent
