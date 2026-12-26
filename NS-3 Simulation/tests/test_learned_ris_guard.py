"""Opt-in feasibility guard for learned shared-RIS phases (--learned-ris-guard)."""
import numpy as np

from hospital_ns3.persistent_hospital import guarded_learned_ris_code

# 3 codes x 2 patients x 2 APs
FEASIBLE = np.array([
    [[True, False], [False, True]],      # code 0: both patients covered
    [[True, False], [False, False]],     # code 1: patient 1 loses every AP
    [[False, False], [True, True]],      # code 2: patient 0 loses every AP
])


def test_feasible_learned_phase_is_applied():
    assert guarded_learned_ris_code(0, FEASIBLE, [True, True], safe_code=2, stalled=[False, False]) == (0, 'accepted')


def test_phase_that_strands_a_patient_is_replaced_by_the_safe_phase():
    assert guarded_learned_ris_code(1, FEASIBLE, [True, True], safe_code=0, stalled=[False, False]) == (0, 'rejected')


def test_disabled_ap_is_not_counted_as_coverage():
    # code 0 covers patient 1 only through AP 1; with AP 1 down it strands patient 1.
    assert guarded_learned_ris_code(0, FEASIBLE, [True, False], safe_code=1, stalled=[False, False]) == (1, 'rejected')


def test_stalled_patient_triggers_immediate_recovery_even_for_a_feasible_request():
    assert guarded_learned_ris_code(0, FEASIBLE, [True, True], safe_code=2, stalled=[False, True]) == (2, 'recovery')


def test_out_of_range_request_falls_back_safely():
    assert guarded_learned_ris_code(9, FEASIBLE, [True, True], safe_code=0, stalled=[False, False]) == (0, 'rejected')
