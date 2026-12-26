"""Tests ensuring ICU TX safeguard prevents cross-seed under-powering (like s1 -0.67 dBm)."""
from __future__ import annotations

import numpy as np

from wardrl.version4 import MAHDRLDDMV4Agent


def test_icu_tx_safeguard_at_moderate_sinr():
    agent = MAHDRLDDMV4Agent(obs_dim=16, n_agents=11, seed=1, energy_projection=True)
    obs = np.zeros((11, 16), dtype=np.float32)
    obs[:, 4] = 0.6
    obs[:, 5] = 0.3
    obs[:, 8] = 8.0 / 30.0   # 8 dB min SINR (< 10 dB 3-GW fade-margin guard)
    obs[10, 14] = 1.0        # Ward 11 ICU
    mask = np.ones((11, 10), dtype=bool)
    _d, cont = agent.act(obs, mask, greedy=True)
    assert float(cont[10, 1]) >= 4.0 - 1e-6, "ICU must hold +4 dBm fade margin below 10 dB min SINR"
    assert float(cont[10, 1]) <= 4.0 + 1e-6
