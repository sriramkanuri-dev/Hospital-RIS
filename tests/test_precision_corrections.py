"""Tests for final precision corrections (normal-ward low-SINR TX guard & hysteresis)."""
from __future__ import annotations

import numpy as np

from wardrl.version4 import MAHDRLDDMV4Agent


def test_normal_ward_low_sinr_tx_safeguard():
    agent = MAHDRLDDMV4Agent(obs_dim=16, n_agents=11, seed=0, energy_projection=True)
    obs = np.zeros((11, 16), dtype=np.float32)
    obs[:, 4] = 0.5   # harvested power > 0
    obs[:, 5] = 0.3   # consumption power > 0
    obs[:, 8] = 8.0 / 30.0  # low min SINR = 8 dB (< 12 dB)
    obs[10, 14] = 1.0       # Ward 11 ICU
    mask = np.ones((11, 10), dtype=bool)
    _disc, cont = agent.act(obs, mask, greedy=True)
    assert float(cont[10, 1]) >= 4.0 - 1e-6, "ICU at 8 dB SINR must escalate to +4 dBm"
    assert np.all(cont[:10, 1] >= 0.0 - 1e-6), "Normal wards at 8 dB SINR must escalate to >= 0 dBm"
    assert np.all(cont[:, 1] <= 4.0 + 1e-6), "All TX powers must stay within nRF52840 +4 dBm cap"
