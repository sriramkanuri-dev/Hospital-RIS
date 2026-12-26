"""Regression tests for DQN stability enhancements (Polyak soft target updates, double-Q, snapshots)."""
from __future__ import annotations

import numpy as np
import torch

from wardrl.hospital.rl_baselines import AgentConfig, DQNAgent


def _fill_buffer(agent: DQNAgent, n: int = 40) -> None:
    rng = np.random.default_rng(7)
    for _ in range(n):
        obs = rng.random((agent.config.n_agents, agent.config.obs_dim), dtype=np.float32)
        next_obs = rng.random((agent.config.n_agents, agent.config.obs_dim), dtype=np.float32)
        idx = rng.integers(0, 10, size=agent.config.n_agents)
        agent.remember(obs, idx, -0.2, next_obs, 0.0)


def test_polyak_soft_target_update_interpolates_every_step():
    cfg = AgentConfig(n_agents=2, obs_dim=4, lr=1e-3, batch_size=8,
                      target_update=50, target_tau=0.1, double_q=True, seed=0, device="cpu")
    agent = DQNAgent(cfg)
    _fill_buffer(agent)
    with torch.no_grad():
        for p in agent.target.parameters():
            p.zero_()
    agent.update()
    # After 1 update with target_tau=0.1, target must equal 0.1 * q (not 0 and not equal to q).
    for pt, p in zip(agent.target.parameters(), agent.q.parameters()):
        assert torch.allclose(pt, 0.1 * p, atol=1e-6)


def test_default_hard_target_update_unchanged():
    cfg = AgentConfig(n_agents=2, obs_dim=4, lr=1e-3, batch_size=8,
                      target_update=50, double_q=True, seed=0, device="cpu")
    assert cfg.target_tau == 0.0
    agent = DQNAgent(cfg)
    _fill_buffer(agent)
    before = [p.clone() for p in agent.target.parameters()]
    agent.update()
    for b, pt in zip(before, agent.target.parameters()):
        assert torch.equal(b, pt)


def test_double_q_stays_enabled_by_default():
    cfg = AgentConfig(n_agents=2, obs_dim=4, device="cpu")
    assert cfg.double_q is True
