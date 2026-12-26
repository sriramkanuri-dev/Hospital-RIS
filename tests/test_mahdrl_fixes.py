"""Failure-first regression tests for MAHDRL physics & hybrid-RL fixes."""
from __future__ import annotations

import numpy as np
import torch

from wardrl.version4 import (
    HospitalV4Env,
    IndependentEnergyLedgerV4,
    MAHDRLDDMV4Agent,
    rectenna_efficiency_from_power_w,
)


def test_rectenna_uses_instantaneous_on_time_power_not_averaged():
    """A duty-cycled RF charger transmits peak P_rf during ON time, not P_rf * duty.

    With duty=0.5, harvested energy MUST equal exactly 0.5x the duty=1.0 energy.
    """
    p_rf = np.array([4.0e-4], dtype=np.float64)  # -4 dBm instantaneous peak
    l1 = IndependentEnergyLedgerV4(n_patients=1, initial_j=10.0, capacity_j=50.0)
    l2 = IndependentEnergyLedgerV4(n_patients=1, initial_j=10.0, capacity_j=50.0)
    e_full = l1.record_harvest(p_rf, np.array([1.0]), dt_s=1.0)
    e_half = l2.record_harvest(p_rf, np.array([0.5]), dt_s=1.0)
    ratio = float(e_half[0] / e_full[0])
    assert abs(ratio - 0.5) < 1e-12, f"Expected linear duty scaling 0.5, got {ratio:.6f}"
    # Double check conservation holds
    assert l1.audit_conservation()["conservation_ok"] is True
    assert l2.audit_conservation()["conservation_ok"] is True


def test_ddpg_critic_logs_pre_and_post_clip_grad_norms():
    env = HospitalV4Env(scenario="combined_worst_case", episode_duration_s=5.0)
    agent = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=7, batch_size=8)
    obs, info = env.reset(seed=7)
    mask = info["action_mask"]
    m = None
    for _ in range(12):
        d, c = agent.act(obs, mask, greedy=False, eps=0.2)
        nobs, r, _, trunc, ninfo = env.step(d, c)
        agent.remember(obs, d, c, r, nobs, float(trunc), mask, ninfo["action_mask"])
        m = agent.update()
        obs, mask = nobs, ninfo["action_mask"]
        if trunc:
            obs, info = env.reset(seed=8)
            mask = info["action_mask"]
    assert m is not None
    assert "ddpg_critic_grad_norm_post_clip" in m
    assert m["ddpg_critic_grad_norm_post_clip"] <= 10.0 + 1e-5
    assert "ddpg_critic_grad_norm" in m


def test_energy_aware_duty_projection_prevents_undercharging():
    env = HospitalV4Env(scenario="stationary", episode_duration_s=5.0)
    agent = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=3, batch_size=8, energy_projection=True)
    obs, info = env.reset(seed=911)
    mask = info["action_mask"]
    # Step once to populate harvest/consumption observations
    d0, c0 = agent.act(obs, mask, greedy=True)
    obs, _, _, _, info = env.step(d0, c0)
    _, cont = agent.act(obs, info["action_mask"], greedy=True)
    # Every ward with low battery headroom / deficit must receive non-collapsed duty >= 0.70
    assert float(np.mean(cont[:, 0])) >= 0.70 - 1e-6
