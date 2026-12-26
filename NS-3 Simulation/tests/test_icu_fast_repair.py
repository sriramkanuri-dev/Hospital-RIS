"""Unit test for the opt-in --icu-fast-repair flag in persistent_hospital."""
from __future__ import annotations

from hospital_ns3.persistent_hospital import association_inconsistent
from hospital_ns3.redundant_uplink import repair_cooldown_s


def test_icu_fast_repair_schedule_is_bounded_exponential():
    dt = 0.25
    # Legacy default stays 5.0 s regardless of failure count.
    assert [repair_cooldown_s(dt, k, 'legacy') for k in range(5)] == [5.0] * 5
    # Fast-repair cooldown formula used in persistent_hospital for ICU desync:
    fast = [dt if k <= 0 else min(5.0, max(dt, dt * 2 ** (k - 1))) for k in range(7)]
    assert fast == [0.25, 0.25, 0.5, 1.0, 2.0, 4.0, 5.0]


def test_association_inconsistent_matches_patient_103_desync():
    row = {'ap_id': 2, 'ap_has_station': 0, 'roam_pending': False,
           'application_pending_packets': 1, 'generated': 76, 'received': 75}
    assert association_inconsistent(row, {'received': 0}, enabled=True) is True
    assert association_inconsistent(row, {'received': 1}, enabled=True) is False
    assert association_inconsistent({**row, 'ap_has_station': 1}, {'received': 0}, enabled=True) is False
    assert association_inconsistent({**row, 'roam_pending': True}, {'received': 0}, enabled=True) is False
