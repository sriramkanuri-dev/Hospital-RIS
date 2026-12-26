"""Failure-first tests for Round 1 continuous energy-balance duty projection."""
from __future__ import annotations

import numpy as np

from wardrl.version4 import HospitalV4Env, IndependentEnergyLedgerV4


def _import_helper():
    from wardrl.version4.mahdrl_ddm_v4 import compute_minimum_feasible_duty
    return compute_minimum_feasible_duty


def test_nearly_full_battery_with_negative_balance_still_projects():
    fn = _import_helper()
    # batt_min = 0.9999 (nearly full!), cons=210 uW, on_time_harv=300 uW -> min_duty=0.70
    duty, infeasible = fn(
        raw_duty=0.20,
        cons_uw=210.0,
        on_time_harv_uw=300.0,
        prev_duty=0.50,
        min_bound=0.10,
        max_bound=0.90,
        smooth_alpha=1.0,  # disable smoothing for exact analytical check
    )
    assert abs(duty - 0.70) < 1e-6
    assert infeasible is False


def test_insufficient_charging_power_saturates_and_flags_infeasible():
    fn = _import_helper()
    duty, infeasible = fn(
        raw_duty=0.30,
        cons_uw=210.0,
        on_time_harv_uw=180.0,  # even at duty=0.90 -> 162 uW < 210 uW
        prev_duty=0.80,
        min_bound=0.10,
        max_bound=0.90,
        smooth_alpha=1.0,
    )
    assert abs(duty - 0.90) < 1e-6
    assert infeasible is True


def test_zero_available_charging_power_safe_and_infeasible():
    fn = _import_helper()
    duty, infeasible = fn(
        raw_duty=0.40,
        cons_uw=200.0,
        on_time_harv_uw=0.0,
        prev_duty=0.50,
        min_bound=0.10,
        max_bound=0.90,
        smooth_alpha=1.0,
    )
    assert np.isfinite(duty)
    assert 0.10 <= duty <= 0.90
    assert infeasible is True


def test_feasible_minimum_duty_allows_adaptive_actor_above_floor():
    fn = _import_helper()
    # min_duty = 150/300 = 0.50; actor chooses 0.65 (>0.50, <0.90) -> preserved!
    duty, infeasible = fn(
        raw_duty=0.65,
        cons_uw=150.0,
        on_time_harv_uw=300.0,
        prev_duty=0.65,
        min_bound=0.10,
        max_bound=0.90,
        smooth_alpha=1.0,
    )
    assert abs(duty - 0.65) < 1e-6
    assert infeasible is False


def test_duty_smoothing_damps_oscillations():
    fn = _import_helper()
    d1, _ = fn(raw_duty=0.10, cons_uw=100.0, on_time_harv_uw=500.0, prev_duty=0.90, smooth_alpha=0.5)
    # Smoothed step cannot instantly slam from 0.90 to 0.20 in one step
    assert 0.40 <= d1 <= 0.70


def test_energy_ledger_conservation_with_instantaneous_rectenna():
    ledger = IndependentEnergyLedgerV4(n_patients=4, initial_j=50.0, capacity_j=50.0)
    p_rf = np.array([0.0, 2e-4, 5e-4, 1e-3])
    duty = np.array([0.5, 0.7, 0.85, 0.9])
    ledger.record_harvest(p_rf, duty, dt_s=0.25)
    z = np.zeros(4)
    ledger.record_consumption(np.full(4, 1e-5), z, z, z, z, np.full(4, 2e-5), np.full(4, 1e-7))
    audit = ledger.audit_conservation()
    assert audit["conservation_ok"] is True
    assert audit["max_residual_j"] <= 1e-9
