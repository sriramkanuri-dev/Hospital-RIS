"""Failure-first regression tests for joint dual-RIS coverage-aware action masking."""
from __future__ import annotations

import numpy as np

from wardrl.hospital.gym_env import HospitalGymEnv
from wardrl.hospital.radio import safe_ris_codes
from wardrl.hospital.settings import HospitalSettings


def test_ward11_dual512_mask_rejects_p101_and_p106_null_codes():
    settings = HospitalSettings.load("configs/version2/hospital_v2_dual512.json")
    sim = settings.simulation(seed=97324)
    w11 = sim.topology.wards[-1]
    radio = sim.radios[w11.id]

    safe_m78 = safe_ris_codes(radio, min_rssi_dbm=-78.0)
    # Empirically failing codes in native ns-3: code 15 (p101 at -80.14 dBm), code 13 (p106 at -80.42 dBm)
    assert 15 not in safe_m78
    assert 13 not in safe_m78
    # Code 9 is the max-min dual-RIS optimum (-71.11 dBm worst bed)
    assert 9 in safe_m78
    assert radio.coverage_code() == 9

    safe_m75 = safe_ris_codes(radio, min_rssi_dbm=-75.0)
    assert safe_m75 == [9]


def test_safe_ris_codes_never_empty_even_with_impossible_threshold():
    settings = HospitalSettings.load("configs/version2/hospital_v2_dual512.json")
    sim = settings.simulation(seed=97324)
    radio = sim.radios[sim.topology.wards[-1].id]
    safe = safe_ris_codes(radio, min_rssi_dbm=-10.0)
    assert safe == [radio.coverage_code()]


def test_gym_env_ris_min_rssi_mask_overrides_unsafe_codes():
    settings = HospitalSettings.load("configs/version2/hospital_v2_dual512.json")
    env_unmasked = HospitalGymEnv(settings, max_steps=5, action_mode="discrete", ris_min_rssi_dbm=None)
    env_masked = HospitalGymEnv(settings, max_steps=5, action_mode="discrete", ris_min_rssi_dbm=-75.0)
    env_unmasked.reset(seed=911)
    env_masked.reset(seed=911)

    # Request unsafe code 15 (p101 null) on Ward 11 (last ward)
    a = np.zeros((env_masked.n_agents, 4), dtype=np.int64)
    a[-1, 0] = 15
    _, _, _, _, info_u = env_unmasked.step(a)
    _, _, _, _, info_m = env_masked.step(a)
    assert info_u["ris_masked_overrides"] == 0
    assert info_m["ris_masked_overrides"] >= 1
    assert env_masked._last_ris_codes[env_masked.ward_ids[-1]] == 9

    # Request safe code 9 on Ward 11 -> no override on Ward 11
    a_safe = a.copy()
    a_safe[-1, 0] = 9
    _, _, _, _, info_s = env_masked.step(a_safe)
    assert env_masked._last_ris_codes[env_masked.ward_ids[-1]] == 9
    assert info_s["ris_masked_overrides"] == info_m["ris_masked_overrides"] - 1
