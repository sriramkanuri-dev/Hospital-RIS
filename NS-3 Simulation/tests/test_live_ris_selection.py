import numpy as np
from hospital_ns3.persistent_hospital import live_minimax_ris_code


def test_live_phase_changes_when_the_weak_patient_or_active_ap_changes():
    gains = np.array([[[10., 1.], [1., 10.]], [[4., 3.], [4., 3.]]])
    assert live_minimax_ris_code(gains, [True, True], 0) == 0
    assert live_minimax_ris_code(gains, [True, False], 0) == 1
    shadow = np.array([[1., .01], [1., .01]])
    assert live_minimax_ris_code(gains * shadow, [True, True], 0) == 1
    assert live_minimax_ris_code(gains, [False, False], 1) == 1
