"""Tests for adaptive Lagrangian constrained hybrid MAHDRL-DDM layer."""
from __future__ import annotations

import numpy as np
import torch

from wardrl.version4 import MAHDRLDDMV4Agent


def test_lagrangian_multipliers_adapt_and_persist():
    agent = MAHDRLDDMV4Agent(obs_dim=16, n_agents=11, seed=7, batch_size=8, use_lagrangian=True)
    obs = np.zeros((11, 16), dtype=np.float32)
    mask = np.ones((11, 10), dtype=bool)
    disc = np.zeros(11, dtype=np.int64)
    cont = np.tile(np.array([0.8, 0.0], dtype=np.float32), (11, 1))

    l_icu_0 = agent.lambda_icu
    l_eng_0 = agent.lambda_energy
    # Push transitions with non-zero ICU violation and energy deficit costs
    for _ in range(16):
        agent.remember(obs, disc, cont, -1.0, obs, False, mask, mask, icu_viol=1.0, energy_deficit=0.5)
    metrics = agent.update()
    assert metrics is not None
    assert agent.lambda_icu > l_icu_0, "lambda_icu must increase when ICU violations occur"
    assert agent.lambda_energy > l_eng_0, "lambda_energy must increase when energy deficit occurs"
    assert "lambda_icu" in metrics and "lambda_energy" in metrics

    # Verify persistence through state_dict / load_state_dict
    sd = agent.state_dict()
    agent2 = MAHDRLDDMV4Agent(obs_dim=16, n_agents=11, seed=99, batch_size=8, use_lagrangian=True)
    agent2.load_state_dict(sd)
    assert abs(agent2.lambda_icu - agent.lambda_icu) < 1e-9
    assert abs(agent2.lambda_energy - agent.lambda_energy) < 1e-9


def test_lagrangian_disabled_leaves_multipliers_zero():
    agent = MAHDRLDDMV4Agent(obs_dim=16, n_agents=11, seed=3, batch_size=8, use_lagrangian=False)
    obs = np.zeros((11, 16), dtype=np.float32)
    mask = np.ones((11, 10), dtype=bool)
    disc = np.zeros(11, dtype=np.int64)
    cont = np.tile(np.array([0.8, 0.0], dtype=np.float32), (11, 1))
    for _ in range(16):
        agent.remember(obs, disc, cont, -1.0, obs, False, mask, mask, icu_viol=1.0, energy_deficit=0.5)
    agent.update()
    assert agent.lambda_icu == 0.0
    assert agent.lambda_energy == 0.0
