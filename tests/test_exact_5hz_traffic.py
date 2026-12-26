"""Failure-first regression tests for exact 5 Hz ICU / 1 Hz normal packet generation."""
from __future__ import annotations

from pathlib import Path
import numpy as np

from wardrl.version4 import HospitalV4Env

CFG_5CH = Path(__file__).resolve().parents[1] / "configs/version4/hospital_v4_5charger.json"


def _run_episode(duration_s: float) -> HospitalV4Env:
    env = HospitalV4Env(config_path=CFG_5CH, scenario="stationary", episode_duration_s=duration_s)
    env.reset(seed=123)
    disc = np.full(env.n_agents, 2 * 2 + 0, dtype=np.int64)
    cont = np.tile(np.array([0.90, 0.0], dtype=np.float32), (env.n_agents, 1))
    done = False
    while not done:
        _o, _r, t, tr, _i = env.step(disc, cont)
        done = t or tr
    return env


def test_exact_5hz_icu_and_1hz_normal_30s():
    env = _run_episode(30.0)
    icu_gen = env.ble.generated[100:110]
    norm_gen = env.ble.generated[:100]
    # Exact [0, 30.0) interval: 5 Hz -> 150 pkts/ICU patient, 1 Hz -> 30 pkts/normal patient
    assert np.all(icu_gen == 150), f"Expected 150 ICU pkts/patient in 30s (5 Hz), got {icu_gen.tolist()}"
    assert int(np.sum(icu_gen)) == 1500
    assert np.all(norm_gen == 30), f"Expected 30 normal pkts/patient in 30s (1 Hz), got min={norm_gen.min()}, max={norm_gen.max()}"
    assert int(np.sum(norm_gen)) == 3000
    assert int(np.sum(env.ble.generated)) == 4500


def test_exact_traffic_counts_1s_10s_60s():
    for dur, exp_icu, exp_norm in [(1.0, 5, 1), (10.0, 50, 10), (60.0, 300, 60)]:
        env = _run_episode(dur)
        assert np.all(env.ble.generated[100:110] == exp_icu), f"dur={dur}: got {env.ble.generated[100:110].tolist()}"
        assert np.all(env.ble.generated[:100] == exp_norm), f"dur={dur}: got norm min={env.ble.generated[:100].min()}"


def test_runtime_charger_inventory_55_total():
    env = HospitalV4Env(config_path=CFG_5CH, scenario="stationary", episode_duration_s=5.0)
    # 5 overhead chargers replicated per ward across all 11 wards = 55 total ward-local chargers
    assert env.channel.n_wards == 11
    assert len(env.channel.charger_pos) == 5
    assert env.channel.n_wards * len(env.channel.charger_pos) == 55
