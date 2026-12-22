"""An AP/STA disagreement must recover even with backpressure and watchdog off."""
from hospital_ns3.persistent_hospital import association_inconsistent


def test_pending_retransmission_is_traffic_even_without_new_generation():
    row = dict(ap_id=2, ap_has_station=0, generated=1, received=0,
               application_pending_packets=1, roam_pending=False)
    assert association_inconsistent(row, dict(generated=0, received=0), True)


def test_repair_excludes_healthy_disabled_scanning_and_releasing_stations():
    row = dict(ap_id=2, ap_has_station=0, generated=1, received=0,
               application_pending_packets=1, roam_pending=False)
    for change in (dict(ap_has_station=1), dict(ap_has_station=None), dict(ap_id=None),
                   dict(roam_pending=True), dict(generated=0, application_pending_packets=0)):
        assert not association_inconsistent({**row, **change}, {}, True)
    assert not association_inconsistent(row, {}, False)
    assert not association_inconsistent(row, dict(received=1), True)
