"""Unit tests for the standalone BLE 5.3 Link-Layer discrete-event simulator."""
from __future__ import annotations

from wardrl.version3.ble_ll import simulate_ble_ll_episode


def test_ble_ll_afh_zero_wpt_collisions_and_energy_neutrality():
    r = simulate_ble_ll_episode(seed=97361)
    assert r["native_ns3_ble"] is False  # honest label
    assert r["wpt_channel_collisions"] == 0
    assert r["max_tx_dbm"] <= 17.0
    assert r["ledger_residual_j"] < 1e-12
    assert r["icu_violations"] == 0
    assert r["icu_neutral_count"] == 10
    assert r["all_neutral_count"] == 110
    assert r["icu_pdr"] >= 0.999
