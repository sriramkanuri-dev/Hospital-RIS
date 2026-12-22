"""A truncated observation must not use later server receive evidence."""
import csv

from hospital_ns3.deadline_metrics import analyze_packet_events


def test_future_receive_is_undelivered_at_cutoff(tmp_path):
    events = tmp_path / "events.csv"
    with events.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["patient_id", "sequence", "event", "generation_s", "server_receive_s"])
        writer.writeheader()
        writer.writerow(dict(patient_id=101, sequence=1, event="generated", generation_s=0))
        writer.writerow(dict(patient_id=101, sequence=1, event="received", generation_s=0, server_receive_s=3))
    early = analyze_packet_events([events], {101: "critical"}, {"critical": 1}, 2)
    assert early["counts"]["deadline_violations"] == 1
    assert early["counts"]["undelivered_at_cutoff"] == 1
    assert early["counts"]["late_received"] == 0
    assert early["counts"]["received_event_keys"] == 0
    full = analyze_packet_events([events], {101: "critical"}, {"critical": 1}, 4)
    assert full["counts"]["late_received"] == 1
    assert full["counts"]["undelivered_at_cutoff"] == 0
