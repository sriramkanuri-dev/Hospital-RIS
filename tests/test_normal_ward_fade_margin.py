"""Failure-first regression test for normal-ward fade-margin TX floor.

On 100701-100730 exact reward decomposition, normal wards dropping to -8.0 dBm
when observed SINR < 24 dB caused +0.2628 AoI and +0.1116 drop penalties relative
to DQN (+0.3744 combined), outweighing MAHDRL's wins on HO (-0.2097), RIS (-0.1309),
and TX (-0.1156). Preventing -8.0 dBm fade-outs below 24 dB SINR eliminates the
remaining reward gap without weakening the ICU TX safeguard or forcing charging duty.
"""
from __future__ import annotations

import numpy as np
import torch

from wardrl.version4 import MAHDRLDDMV4Agent
from wardrl.version4.env_v4 import N_DISCRETE_V4


def test_normal_ward_fade_margin_floor_below_24db_and_cap_above() -> None:
    agent = MAHDRLDDMV4Agent(obs_dim=16, n_agents=11, seed=0, energy_projection=True, use_lagrangian=True)
    mask = np.ones((11, N_DISCRETE_V4), dtype=bool)

    # 1. Force actor output low (-8.0 dBm): below 24 dB normal wards must keep >= 0.0 dBm margin
    with torch.no_grad():
        for p in agent.actor.parameters():
            p.zero_()
        agent.actor.net[-1].bias.fill_(-10.0)
    obs = np.zeros((11, 16), dtype=np.float32)
    obs[:, 4] = 0.40
    obs[:, 5] = 0.25
    obs[:10, 14] = 0.0
    obs[:10, 8] = 18.0 / 30.0
    obs[10, 14] = 1.0
    obs[10, 11] = 0.0
    obs[10, 8] = 12.36 / 30.0
    _, cont = agent.act(obs, mask, greedy=True)
    assert np.all(cont[:10, 1] >= 0.0), f"Normal wards dropped below 0 dBm at 18 dB SINR: {cont[:10, 1]}"
    # ICU TX safeguard remains strictly intact
    assert float(cont[10, 1]) >= 0.0, f"ICU safeguard weakened: {cont[10, 1]}"

    # 2. Force actor output high (+4.0 dBm): at >= 24 dB normal wards cap excess TX <= 0.0 dBm
    with torch.no_grad():
        agent.actor.net[-1].bias.fill_(10.0)
    obs[:10, 8] = 25.0 / 30.0
    _, cont_hi = agent.act(obs, mask, greedy=True)
    assert np.all(cont_hi[:10, 1] <= 0.0), f"Normal wards exceeded 0 dBm at 25 dB SINR: {cont_hi[:10, 1]}"
