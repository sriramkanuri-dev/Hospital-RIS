"""Regression tests for QMixer softmax normalization and Polyak target updates."""
from __future__ import annotations

import numpy as np
import torch

from wardrl.hospital.rl_baselines import AgentConfig, QMIXAgent, QMixer


def test_qmixer_softmax_is_monotonic_and_gain_bounded():
    torch.manual_seed(0)
    n_agents, state_dim = 11, 11 * 16
    legacy = QMixer(n_agents, state_dim, embed=32, norm="none")
    fixed = QMixer(n_agents, state_dim, embed=32, norm="softmax")
    fixed.load_state_dict(legacy.state_dict())
    # Scale hypernetwork weights up 20x to emulate runaway growth seen in v2-qmix-s1/s2.
    with torch.no_grad():
        for m in (legacy, fixed):
            m.hyper_w1.weight.mul_(20.0)
            m.hyper_w2.weight.mul_(20.0)
    state = torch.randn(4, state_dim)
    q = torch.full((4, n_agents), 50.0, requires_grad=True)
    # Check monotonicity on fixed softmax mixer: dQ_tot / dQ_i >= 0 everywhere.
    out_fixed = fixed(q, state)
    out_fixed.sum().backward()
    assert torch.all(q.grad >= 0.0)
    # Check gain bound: softmax convex weights keep output O(q), not O(1000 * q).
    with torch.no_grad():
        out_legacy = legacy(q.detach(), state)
        assert float(out_legacy.abs().mean()) > 500.0
        assert float(out_fixed.detach().abs().mean()) < 100.0


def test_qmix_polyak_updates_both_q_and_mixer():
    cfg = AgentConfig(n_agents=2, obs_dim=4, lr=1e-3, batch_size=8,
                      target_update=50, target_tau=0.1, mixer_norm="softmax", seed=0, device="cpu")
    agent = QMIXAgent(cfg)
    rng = np.random.default_rng(3)
    for _ in range(20):
        obs = rng.random((2, 4), dtype=np.float32)
        nobs = rng.random((2, 4), dtype=np.float32)
        agent.remember(obs, rng.integers(0, 10, size=2), -0.2, nobs, 0.0)
    with torch.no_grad():
        for p in agent.target.parameters():
            p.zero_()
        for p in agent.target_mixer.parameters():
            p.zero_()
    agent.update()
    for pt, p in zip(agent.target.parameters(), agent.q.parameters()):
        assert torch.allclose(pt, 0.1 * p, atol=1e-6)
    for pt, p in zip(agent.target_mixer.parameters(), agent.mixer.parameters()):
        assert torch.allclose(pt, 0.1 * p, atol=1e-6)
