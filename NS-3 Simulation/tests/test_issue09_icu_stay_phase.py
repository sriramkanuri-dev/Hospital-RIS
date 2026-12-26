"""Issue 09 opt-in stay-maximising ICU phase selection."""
import numpy as np

from hospital_ns3.persistent_hospital import stay_maximizing_ris_code

# 3 codes x 2 patients x 2 APs; patient 0 is on AP 0, patient 1 on AP 1
FEASIBLE = np.array([
    [[True, True], [True, False]],      # code 0: all feasible, patient 1 must move (1 stays)
    [[True, False], [False, True]],     # code 1: all feasible, both stay (2 stay)
    [[False, False], [True, True]],     # code 2: patient 0 infeasible -> not a candidate
])
MASK = np.array([[True, False], [False, True]])
WORST = np.array([5., 1., 9.])


def test_prefers_the_feasible_phase_with_fewest_forced_moves():
    assert stay_maximizing_ris_code(FEASIBLE, [True, True], MASK, WORST, applied_code=0) == 1


def test_never_selects_a_phase_that_strands_a_patient():
    assert stay_maximizing_ris_code(FEASIBLE, [True, True], MASK, WORST, applied_code=2) == 1


def test_tie_keeps_the_applied_phase():
    tie = FEASIBLE.copy(); tie[0] = tie[1]
    assert stay_maximizing_ris_code(tie, [True, True], MASK, WORST, applied_code=0) == 0


def test_no_feasible_phase_returns_none():
    none = np.zeros_like(FEASIBLE)
    assert stay_maximizing_ris_code(none, [True, True], MASK, WORST, applied_code=0) is None


def test_down_ap_does_not_count_as_staying():
    # with AP 1 down, code 1 strands patient 1; only code 0 remains feasible
    assert stay_maximizing_ris_code(FEASIBLE, [True, False], MASK, WORST, applied_code=1) == 0
