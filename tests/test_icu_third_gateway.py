"""Failure-first regression tests for the configured 3rd ICU BLE gateway (Issue 01)."""
from __future__ import annotations

from pathlib import Path
import numpy as np

from wardrl.version4 import HospitalV4Env

CFG_5CH = Path(__file__).resolve().parents[1] / "configs/version4/hospital_v4_5charger.json"


def test_configured_icu_third_gateway_is_instantiated():
    env = HospitalV4Env(config_path=CFG_5CH, scenario="stationary", episode_duration_s=5.0)
    ch = env.channel
    expected_icu_gws = int(env.cfg["topology"]["icu_gateways"])
    expected_normal_gws = int(env.cfg["topology"]["normal_gateways_per_ward"])
    assert expected_icu_gws == 3
    assert expected_normal_gws == 2
    assert hasattr(ch, "gw_icu_aux") and ch.gw_icu_aux is not None, (
        "Config declares icu_gateways=3 but 3rd ICU gateway (gw_icu_aux) is NOT instantiated!"
    )
    assert ch.n_total_gateways == 10 * expected_normal_gws + 1 * expected_icu_gws == 23
    # 3rd ICU gateway must sit strictly inside Ward 11 (12 x 6 x 3 m)
    gx, gy, gz = ch.gw_icu_aux
    assert 0.0 <= gx <= 12.0 and 0.0 <= gy <= 6.0 and 0.0 <= gz <= 3.0


def test_third_icu_gateway_provides_diversity_during_primary_outage():
    env = HospitalV4Env(config_path=CFG_5CH, scenario="gateway_failure", episode_duration_s=10.0)
    env.reset(seed=100001)
    assert hasattr(env.channel, "icu_aux_sinr_db") or hasattr(env.channel, "gw_icu_aux")
    disc = np.full(env.n_agents, 2 * 2 + 0, dtype=np.int64)
    cont = np.tile(np.array([0.90, 4.0], dtype=np.float32), (env.n_agents, 1))
    min_icu_sinr = 999.0
    for _ in range(env.max_steps):
        _o, _r, _t, _tr, info = env.step(disc, cont)
        if not info["pri_gw_up"]:
            aux = getattr(env, "last_icu_aux_sinr_db", None)
            assert aux is not None, "Missing causal 3rd ICU gateway SINR during primary outage!"
            min_icu_sinr = min(min_icu_sinr, float(np.min(np.maximum(env.last_sinr_db[env.icu_ward], aux))))
    assert min_icu_sinr > -30.0
