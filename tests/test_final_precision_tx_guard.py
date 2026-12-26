"""Failure-first regression tests for the minimal causal TX safeguard in MAHDRL-DDM-V4.

Root causes diagnosed on 100601-100630:
1. Single 300 s ICU AoI violation (P107, ts=1, es=100616, step=456, t=114.25 s, AoI=0.75 s):
   During primary gateway outage (obs_pri_up=0) with fluctuating SINR (12.36 dB -> 0.73 dB),
   the actor drove ICU TX power to -8.0 dBm because no floor existed when sinr_min_db >= 10 dB.
2. Normal-ward excess TX penalty (+0.3249 vs DQN):
   On healthy normal-ward links (sinr_min_db >= 12 dB), the actor transmitted above 0.0 dBm
   (mean +1.62 dBm vs DQN 0.00 dBm) without reliability benefit.
"""
from __future__ import annotations

import numpy as np
import torch

from wardrl.version4 import MAHDRLDDMV4Agent
from wardrl.version4.env_v4 import N_DISCRETE_V4


def _make_agent_and_mask() -> tuple[MAHDRLDDMV4Agent, np.ndarray]:
    agent = MAHDRLDDMV4Agent(obs_dim=16, n_agents=11, seed=0, energy_projection=True, use_lagrangian=True)
    # Bias actor deterministically low or high depending on test
    mask = np.ones((11, N_DISCRETE_V4), dtype=bool)
    return agent, mask


def test_icu_fade_margin_floor_prevents_minus8_dbm_during_outage_or_moderate_sinr() -> None:
    agent, mask = _make_agent_and_mask()
    with torch.no_grad():
        for p in agent.actor.parameters():
            p.zero_()
        # Force actor output toward -8.0 dBm (low end of tanh)
        agent.actor.net[-1].bias.fill_(-10.0)

    obs = np.zeros((11, 16), dtype=np.float32)
    obs[:, 4] = 0.40  # harvested power norm
    obs[:, 5] = 0.25  # consumption power norm
    # ICU ward (index 10): primary down (obs[11]=0), SINR = 12.36 dB (exact step 455 condition)
    obs[10, 14] = 1.0
    obs[10, 11] = 0.0
    obs[10, 8] = 12.36 / 30.0
    _, cont = agent.act(obs, mask, greedy=True)
    assert float(cont[10, 1]) >= 0.0, f"ICU dropped below 0 dBm during outage at 12.36 dB: {cont[10, 1]}"

    # Also protect ICU when primary is up but SINR < 20 dB (fade margin)
    obs[10, 11] = 1.0
    obs[10, 8] = 16.0 / 30.0
    _, cont2 = agent.act(obs, mask, greedy=True)
    assert float(cont2[10, 1]) >= 0.0, f"ICU dropped below 0 dBm at 16 dB SINR: {cont2[10, 1]}"


def test_normal_ward_caps_excess_positive_tx_when_link_healthy() -> None:
    agent, mask = _make_agent_and_mask()
    with torch.no_grad():
        for p in agent.actor.parameters():
            p.zero_()
        # Force actor output toward +4.0 dBm (high end of tanh)
        agent.actor.net[-1].bias.fill_(10.0)

    obs = np.zeros((11, 16), dtype=np.float32)
    obs[:, 4] = 0.40
    obs[:, 5] = 0.25
    # Normal wards (0..9): healthy link SINR = 15.0 dB (>= 12.0 dB)
    obs[:10, 14] = 0.0
    obs[:10, 8] = 15.0 / 30.0
    # ICU ward healthy at 22 dB
    obs[10, 14] = 1.0
    obs[10, 11] = 1.0
    obs[10, 8] = 22.0 / 30.0
    _, cont = agent.act(obs, mask, greedy=True)
    assert np.all(cont[:10, 1] <= 0.0), f"Normal wards exceeded 0 dBm on 15 dB healthy link: {cont[:10, 1]}"
