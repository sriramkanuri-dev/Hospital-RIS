"""Spec: admission caps act above the MAC; admitted frames keep genuine 802.11 retries.

Seven stations sample synchronously at 20 Hz (``--stagger-fraction 0``), which
produces real DCF collisions and MAC retransmissions in steady state. (A weaker
transmitter does not: the receiver has a hard sensitivity threshold, so links
either decode or fail to associate.) The capped arm must keep retrying the
frames it admits, count explicit cap drops separately, and account for every
generated packet.
"""
import collections

import pytest

from _action_fixture import BINARY, make_config, run

FLAGS = ["--stagger-fraction", "0"]


def steady_retries(rows, start=2.):
    per_tick = collections.defaultdict(int)
    for row in rows:
        per_tick[row["time_s"]] += row["mac_retries_total"]
    times = sorted(per_tick)
    first = max(t for t in times if t <= start)
    return per_tick[times[-1]] - per_tick[first]


@pytest.mark.skipif(not BINARY.is_file(), reason="ns-3 executable not built")
def test_retries_persist_under_caps_and_are_not_counted_as_cap_drops(tmp_path, monkeypatch):
    config = make_config(tmp_path, beds=7)
    # max_packets 0.5 per 0.05 s Python step -> 10 packets per 1 s interval vs 20 offered.
    _, off, off_rows = run(tmp_path, monkeypatch, "uncapped", config, FLAGS, duration=8., interval=.05,
                           max_packets=.5)
    _, on, on_rows = run(tmp_path, monkeypatch, "capped", config, FLAGS + ["--mahdrl-packet-caps", "on"],
                         duration=8., interval=.05, max_packets=.5)
    total = lambda rows, key: sum(r[key] for r in rows.values())
    assert all(r["ap_id"] is not None for r in list(off.values()) + list(on.values()))
    assert total(on, "generated_total") == total(off, "generated_total") > 0
    assert steady_retries(off_rows) > 0 and steady_retries(on_rows) > 0
    assert steady_retries(on_rows) < steady_retries(off_rows)          # less offered contention
    assert total(off, "packet_cap_drops_total") == 0 and total(on, "packet_cap_drops_total") > 0
    assert all(r["packet_cap"] == 10 for r in on.values())
    for row in on.values():
        # Every generated packet is a cap drop, a MAC/queue loss, delivered, or still in flight.
        lost = row["mac_final_failed_total"] + row["queue_dropped_total"] + row["queue_expired_total"]
        in_flight = row["generated_total"] - row["packet_cap_drops_total"] - lost - row["received_total"]
        assert 0 <= in_flight <= 2
        # Retries are not counted as cap drops: drops equal the admission shortfall.
        assert row["packet_cap_drops_total"] <= row["generated_total"] - row["received_total"]
