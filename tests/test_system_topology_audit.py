"""System topology, component count, RIS, RF charger, and conservation audit tests."""
from __future__ import annotations

from pathlib import Path
import numpy as np

from wardrl.version4 import HospitalV4Env

CFG_5CH = Path(__file__).resolve().parents[1] / "configs/version4/hospital_v4_5charger.json"


def test_canonical_topology_counts_and_geometry():
    env = HospitalV4Env(config_path=CFG_5CH, scenario="stationary", episode_duration_s=5.0)
    obs, _info = env.reset(seed=42)
    ch = env.channel
    assert ch.n_wards == 11
    assert ch.beds == 10
    assert env.n_patients == 110
    assert ch.icu_ward == 10
    assert ch.n_panels == 2
    assert ch.n_elem == 512
    assert ch.n_panels * ch.n_elem == 1024
    assert ch.unit_modulus_error == 0.0
    assert ch.eta_r <= 0.85
    assert len(ch.charger_pos) == 5
    # Verify every bed coordinate lies strictly inside 12 m x 6 m x 3 m ward
    assert np.all(ch.bed_pos[:, :, 0] >= 0.0) and np.all(ch.bed_pos[:, :, 0] <= 12.0)
    assert np.all(ch.bed_pos[:, :, 1] >= 0.0) and np.all(ch.bed_pos[:, :, 1] <= 6.0)
    assert np.all(ch.bed_pos[:, :, 2] >= 0.0) and np.all(ch.bed_pos[:, :, 2] <= 3.0)
    assert obs.shape == (11, 16)


def test_rf_exposure_and_energy_conservation_under_5chargers():
    env = HospitalV4Env(config_path=CFG_5CH, scenario="stationary", episode_duration_s=5.0)
    obs, info = env.reset(seed=7)
    disc = np.full(env.n_agents, 2 * 2 + 0, dtype=np.int64)
    cont = np.tile(np.array([0.90, 0.0], dtype=np.float32), (env.n_agents, 1))
    done = False
    while not done:
        obs, _r, t, tr, info = env.step(disc, cont)
        done = t or tr
    summ = env.episode_summary()
    assert summ["conservation_ok"] is True
    assert summ["max_ledger_residual_j"] <= 1e-9
    assert summ["rf_exposure_compliant"] is True
    assert summ["rf_exposure_max_wm2"] < 1.0
    assert summ["max_tx_dbm"] <= 4.0 + 1e-6
