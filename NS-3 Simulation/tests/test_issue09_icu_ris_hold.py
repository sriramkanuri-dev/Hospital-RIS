"""Issue 09 opt-in ICU shared-RIS phase hold (``--issue09-icu-ris-hold``)."""
import numpy as np

from hospital_ns3.persistent_hospital import icu_ris_hold_due

GAINS = np.array([[1e-6, 1e-9], [1e-9, 1e-6]])  # 2 stations x 2 APs, both feasible at 1e-7
ARGS = dict(dt=.25, applied_gains=GAINS, active_aps=[True, True], min_gain=1e-7)


def test_hold_when_every_station_is_measured_healthy_and_feasible():
    assert icu_ris_hold_due([.05, .1], [.0, .2], [.2, .2], **ARGS)


def test_measured_stall_or_stale_decode_releases_hold():
    assert not icu_ris_hold_due([.05, .25], [.0, .0], [.2, .2], **ARGS)   # server AoI too high
    assert not icu_ris_hold_due([.05, .1], [.0, .5], [.2, .2], **ARGS)    # no decode for > period + dt


def test_predicted_infeasibility_or_no_active_ap_releases_hold():
    bad = GAINS.copy(); bad[1] = 1e-9
    assert not icu_ris_hold_due([.05, .1], [0., 0.], [.2, .2], .25, bad, [True, True], 1e-7)
    assert not icu_ris_hold_due([.05, .1], [0., 0.], [.2, .2], .25, GAINS, [False, False], 1e-7)
    # AP1 disabled: station 1 only feasible via AP1 -> release.
    assert not icu_ris_hold_due([.05, .1], [0., 0.], [.2, .2], .25, GAINS, [True, False], 1e-7)
    assert not icu_ris_hold_due([], [], [], **ARGS)
