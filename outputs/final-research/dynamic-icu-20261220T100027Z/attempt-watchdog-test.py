"""A retained sample is live demand even when backpressure stops generation."""
from hospital_ns3.persistent_hospital import silent_watchdog_due


def test_unknown_to_ap_recovery_does_not_require_a_new_sample():
    # ICU patient 107 after the stalled t=4s handover, seed 97301.
    row = dict(ap_id=1, ap_has_station=0, generated=21, received=20,
               application_pending_packets=1)
    delta = dict(generated=0, received=0, sinr_samples=10)
    assert silent_watchdog_due(row, delta, True, 3, 10., 0., 5.)
    assert not silent_watchdog_due(row, {**delta, 'received': 1}, True, 3, 10., 0., 5.)
    assert not silent_watchdog_due(row, delta, False, 3, 10., 0., 5.)
    assert not silent_watchdog_due(row, delta, True, 0, 10., 0., 5.)
    assert not silent_watchdog_due(row, delta, True, 3, 10., 8., 5.)


def test_idle_patient_and_working_association_are_not_restarted():
    delta = dict(generated=0, received=0, sinr_samples=10)
    assert not silent_watchdog_due(dict(ap_id=1, ap_has_station=0, generated=20, received=20),
                                   delta, True, 3, 10., 0., 5.)
    assert not silent_watchdog_due(dict(ap_id=1, ap_has_station=1, generated=21, received=20,
                                       application_pending_packets=1),
                                   delta, True, 3, 10., 0., 5.)
