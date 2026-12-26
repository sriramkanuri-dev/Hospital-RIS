"""Unit tests for the opt-in icu_rf_recovery_due predicate (default off)."""
from __future__ import annotations

from hospital_ns3.persistent_hospital import icu_rf_recovery_due


def test_matches_seed_97305_and_97308_rf_bursts():
    # Seed 97305 t=29.25: ap_has_station=1, d_rec=0, d_mac_failed=9, sn=0, age=0.256
    r97305 = {'ap_id': 1, 'ap_has_station': 1, 'sinr_samples_delta': 0.0}
    assert icu_rf_recovery_due(r97305, {'received': 0, 'mac_failed': 9}, True, 0.256) is True
    # Seed 97308 t=42.75: ap_has_station=1, d_rec=0, d_mac_failed=46, sn=0, age=0.406
    r97308 = {'ap_id': 2, 'ap_has_station': 1, 'sinr_samples_delta': 0.0}
    assert icu_rf_recovery_due(r97308, {'received': 0, 'mac_failed': 46}, True, 0.406) is True


def test_does_not_fire_on_healthy_or_class3_desync_links():
    base = {'ap_id': 2, 'ap_has_station': 1, 'sinr_samples_delta': 0.0}
    assert icu_rf_recovery_due(base, {'received': 1, 'mac_failed': 20}, True, 0.30) is False
    assert icu_rf_recovery_due({**base, 'ap_has_station': 0}, {'received': 0, 'mac_failed': 20}, True, 0.30) is False
    assert icu_rf_recovery_due({**base, 'sinr_samples_delta': 2.0}, {'received': 0, 'mac_failed': 20}, True, 0.30) is False
    assert icu_rf_recovery_due(base, {'received': 0, 'mac_failed': 3}, True, 0.30) is False
    assert icu_rf_recovery_due(base, {'received': 0, 'mac_failed': 20}, True, 0.10) is False
