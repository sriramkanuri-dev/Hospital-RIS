"""Feasibility, physics, and energy-causality tests for Version 3."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from wardrl.version3 import HospitalV3Env, protocol_feasibility_comparison


def test_v3_protocol_feasibility_selects_energy_neutral_ble():
    cmp = protocol_feasibility_comparison()
    assert cmp["power_density_wm2"] < 10.0  # ICNIRP limit
    assert not cmp["protocols"]["A_wifi_v2_ref"]["neutral"]
    assert cmp["protocols"]["B_ble_5_3_nrf52840_class"]["neutral"]
    assert cmp["protocols"]["C_ieee_802_15_4_nrf52840_class"]["neutral"]
    assert cmp["protocols"]["D_hybrid_ble_primary_wifi_backup"]["neutral"]


def test_v3_env_110_patients_energy_conservation_and_neutrality():
    env = HospitalV3Env()
    assert env.n_agents == 11
    assert env.n_patients == 110
    assert env.unit_modulus_error < 1e-12

    obs, _ = env.reset(seed=97331)
    assert obs.shape == (11, 12)
    # Execute optimal RIS code 2, primary gw, duty 0.90 -> index = 2*6 + 0*3 + 2 = 14
    act = np.full(env.n_agents, 14, dtype=np.int64)
    done = False
    while not done:
        obs, reward, term, trunc, info = env.step(act)
        assert np.isfinite(reward)
        assert info["max_tx_dbm"] <= 17.0
        assert info["ledger_residual_j"] < 1e-12
        done = term or trunc

    summ = env.episode_summary()
    assert summ["icu_violations"] == 0
    assert summ["icu_neutral_count"] == 10
    assert summ["all_neutral_count"] == 110
    assert summ["icu_pdr"] >= 0.995


def test_v3_core_has_no_esp32_dependency():
    src = Path("wardrl/version3/sim.py").read_text().lower()
    assert "esp32" not in src
