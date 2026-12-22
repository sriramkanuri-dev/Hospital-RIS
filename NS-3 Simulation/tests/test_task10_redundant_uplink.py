"""Task 10 regressions: patient-41 association stall and redundant-uplink building blocks."""
import json
from pathlib import Path
import pytest
from hospital_ns3.redundant_uplink import (Deduplicator, FailoverConfig, FailoverState, pair_ris_code,
                                           repair_cooldown_s, select_secondary_ap)
from hospital_ns3.persistent_hospital import association_inconsistent

T9 = Path(__file__).resolve().parents[2] / 'outputs/final-research/remaining-issues-resolution/task9-icu-mbb-20261220T233936Z'


def test_legacy_cooldown_is_unchanged():
    for failures in (0, 1, 5):
        assert repair_cooldown_s(.25, failures, 'legacy') == 5.0
    assert repair_cooldown_s(2.0, 3, 'legacy') == 8.0
    with pytest.raises(ValueError):
        repair_cooldown_s(.25, 1, 'bogus')


def test_escalating_cooldown_is_bounded_exponential():
    seq = [repair_cooldown_s(.25, n, 'escalating') for n in range(0, 6)]
    assert seq == [5.0, 1.0, 2.0, 4.0, 5.0, 5.0]


def test_patient41_stall_is_repaired_within_two_seconds_of_second_attempt():
    """Replays the stored ghost-association ticks (seed 97303, E_all, patient 41, 53.0-58.25 s).

    The station was associated to an AP that had no record of it with one packet pending.
    Legacy repair retried 5.0 s after the failed first repair (stall 5.25 s); escalating
    retries after 1.0 s. The decision logic is replayed on the recorded observations only;
    whether the second attempt succeeds in ns-3 is not claimed here.
    """
    path = T9 / 'E_all-97303.patients.jsonl'
    if not path.is_file():
        pytest.skip('Task 9 raw trace not present')
    rows = [json.loads(l) for l in open(path) if '"patient_id":41,' in l]
    rows = [r for r in rows if 52.9 <= r['time_s'] <= 58.3]

    def replay(mode):
        ticks, failures, last, actions = 0, 0, -float('inf'), []
        prev = None
        for r in rows:
            d = dict(received=0)
            row = dict(r, generated=r['generated_total'], received=r['received_total'])
            bad = association_inconsistent(row, d, True)
            ticks = ticks + 1 if bad else 0
            if r['ap_has_station'] == 1:
                failures = 0
            if ticks >= 2 and r['time_s'] - last >= repair_cooldown_s(.25, failures, mode):
                failures += 1; last = r['time_s']; ticks = 0; actions.append(r['time_s'])
        return actions

    legacy, escalating = replay('legacy'), replay('escalating')
    assert legacy[0] == escalating[0]
    assert len(legacy) == 1 or legacy[1] - legacy[0] >= 5.0
    assert len(escalating) >= 2 and escalating[1] - escalating[0] <= 2.0


def test_select_secondary_ap():
    r = {1: -85.1, 2: -74.3, 3: -89.5}
    assert select_secondary_ap(r, {1: False, 2: True, 3: False}, 1) == 2
    assert select_secondary_ap(r, {1: False, 2: False, 3: False}, 1) is None   # both links unusable
    assert select_secondary_ap({1: -50, 2: -60}, {1: True, 2: True}, 1, ap_ward={1: 'a', 2: 'a'}) is None
    assert select_secondary_ap({1: -50, 2: -60, 3: -65}, {1: True, 2: True, 3: True}, 1, ap_ward={1: 'a', 2: 'a', 3: 'b'}) == 3


def test_pair_ris_code_maximises_weaker_link():
    table = {0: {1: -60, 2: -95}, 1: {1: -75, 2: -76}, 2: {1: -70, 2: -90}}
    assert pair_ris_code(table, (1, 2)) == 1
    assert pair_ris_code(table, (1, None)) == 0


def test_failover_requires_verified_secondary_and_hysteresis():
    s = FailoverState(FailoverConfig(fail_ticks=1, recover_ticks=3, min_dwell_ticks=2))
    assert s.step(False, False) == 'primary'          # never fail over into a dead link
    assert s.step(False, True) == 'secondary'
    assert s.step(True, True) == 'secondary'          # one good tick is not recovery
    assert s.step(False, True) == 'secondary'         # good run resets
    assert [s.step(True, True) for _ in range(3)] == ['secondary', 'secondary', 'primary']
    assert s.switches == 2


def test_failover_returns_immediately_if_secondary_dies_first():
    s = FailoverState(FailoverConfig(fail_ticks=1, recover_ticks=9, min_dwell_ticks=0))
    s.step(False, True)
    assert s.active == 'secondary'
    assert s.step(True, False) == 'primary'


def test_deduplicator_first_copy_wins_and_counts():
    d = Deduplicator()
    assert d.receive('icu101', 1, 1.00)
    assert not d.receive('icu101', 1, 1.04)
    assert d.receive('icu101', 2, 1.20)
    assert d.receive('icu102', 1, 1.01)               # streams are independent
    assert (d.unique, d.duplicates) == (3, 1)
    assert d.duplication_ratio == pytest.approx(.25)
    assert d.latency_gain_s == pytest.approx(.04)


def test_new_options_default_off():
    from hospital_ns3 import persistent_hospital
    import inspect
    src = inspect.getsource(persistent_hospital)
    assert "'--association-repair-backoff', choices=('legacy', 'escalating'), default='legacy'" in src
