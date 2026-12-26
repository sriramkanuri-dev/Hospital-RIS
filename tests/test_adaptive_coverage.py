"""Failure-first tests for adaptive dual-RIS coverage protection with hysteresis."""
from __future__ import annotations

from pathlib import Path

from wardrl.hospital.adaptive_coverage import AdaptiveCoverageGuard
from wardrl.hospital.settings import HospitalSettings

CFG_PATH = "configs/version2/hospital_v2_dual512.json"


def test_adaptive_guard_retains_multiple_codes_when_healthy_and_tightens_on_risk():
    settings = HospitalSettings.load(CFG_PATH)
    sim = settings.simulation(seed=97331)
    radio = sim.radios[sim.topology.wards[-1].id]
    guard = AdaptiveCoverageGuard(radio, base_min_rssi_dbm=-78.0, hysteresis_db=1.5)

    healthy = guard.feasible_codes(mac_fail_rate=0.0, max_aoi_s=0.10)
    assert len(healthy) >= 3  # retains multiple feasible choices
    assert 9 in healthy
    for bad in (10, 13, 15):
        assert bad not in healthy

    # High freshness risk tightens threshold toward max-min code 9
    risky = guard.feasible_codes(mac_fail_rate=0.5, max_aoi_s=0.45)
    assert 9 in risky
    assert len(risky) <= len(healthy)
    assert guard.effective_threshold(0.5, 0.45) > guard.effective_threshold(0.0, 0.10)


def test_adaptive_guard_emergency_recovery_and_fallback_logging():
    settings = HospitalSettings.load(CFG_PATH)
    sim = settings.simulation(seed=97331)
    radio = sim.radios[sim.topology.wards[-1].id]
    guard = AdaptiveCoverageGuard(radio, base_min_rssi_dbm=-78.0, emergency_aoi_s=0.30)

    # Unsafe null code 15 -> falls back to coverage_code 9
    d1 = guard.guard(proposed_code=15, mac_fail_rate=0.0, max_aoi_s=0.10)
    assert d1.code == 9 and d1.intervened and d1.fallback_used
    assert d1.reason == "coverage_code_fallback"

    # Emergency AoI triggers immediate recovery even from otherwise feasible code 6
    d2 = guard.guard(proposed_code=6, mac_fail_rate=0.0, max_aoi_s=0.35)
    assert d2.code == 9 and d2.intervened and d2.fallback_used
    assert d2.reason == "emergency_aoi_recovery"

    # Hardware independence check
    src = Path("wardrl/hospital/adaptive_coverage.py").read_text().lower()
    assert "esp32" not in src
