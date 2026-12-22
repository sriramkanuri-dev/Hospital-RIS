"""Deterministic persistent-ns-3 execution test for WardAction.max_packets."""
import csv
from pathlib import Path

import pytest

from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.topology import HospitalTopology
from hospital_ns3.ns3_adapter import run_channel_plan
from hospital_ns3.ns3_adapter import _station_action
from hospital_ns3.continuous_runner import patient_packet_caps
from wardrl.hospital.sim import WardAction

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/dynamic-test/one-ward-two-beds.json"
BINARY = ROOT / "build/hospital-ns3"


def test_ward_action_packet_cap_maps_to_all_stable_patient_ids():
    settings = HospitalSettings.load(CONFIG)
    topology = HospitalTopology(settings.topology)
    choices = {ward.id: WardAction(max_packets=2) for ward in topology.wards}
    mapped = patient_packet_caps(choices, topology.wards)
    assert sorted(mapped) == sorted(bed.id for ward in topology.wards for bed in ward.beds)
    assert set(mapped.values()) == {2.0}


def test_packet_cap_action_maps_patient_ids_to_station_indices_and_rejects_invalid_values():
    group_sensors = [(1, 0, None), (1, 1, None)]
    group_aps = [(1, 1, None)]
    bed_ids = {(1, 0): 101, (1, 1): 102}
    action = _station_action({"patient_packet_caps": {"101": 1, "102": 4}},
                             group_sensors, group_aps, bed_ids)
    assert action["station_packet_caps"] == {"0": 1.0, "1": 4.0}
    with pytest.raises(ValueError, match="finite nonnegative integers"):
        _station_action({"patient_packet_caps": {"101": 1.5}},
                        group_sensors, group_aps, bed_ids)


@pytest.mark.skipif(not BINARY.is_file(), reason="ns-3 executable not built")
def test_patient_packet_cap_changes_socket_admissions_without_hiding_offered_load(tmp_path):
    settings = HospitalSettings.load(CONFIG)
    topology = HospitalTopology(settings.topology)
    patient_ids = [bed.id for ward in topology.wards for bed in ward.beds]

    def run(label, cap):
        event_dir = tmp_path / label
        def action(state, _channel):
            # This is the public patient-keyed control message. ns3_adapter maps
            # stable patient IDs into station-local fields before C++ receives it.
            return {"patient_packet_caps": {str(pid): cap for pid in patient_ids}}
        return run_channel_plan(
            label, 1, "reflected", -1, "pi4", 48201, 5.2, .25, False,
            BINARY, settings=settings, packet_event_dir=event_dir,
            control_callback=action, control_interval=1.0,
        ), event_dir

    uncapped, uncapped_dir = run("packet-cap-uncapped", 0)
    capped, capped_dir = run("packet-cap-one", 1)
    uncapped_channel = uncapped["per_channel"][0]
    capped_channel = capped["per_channel"][0]

    # Offered samples and their generation timestamps are unchanged. A cap is
    # applied after sample generation, so rejected samples remain accountable.
    assert capped["generated"] == uncapped["generated"]
    def generated_trace(directory):
        rows = []
        for path in sorted(directory.glob("*.csv")):
            with path.open(newline="", encoding="utf-8") as stream:
                rows.extend((int(row["station"]), int(row["sequence"]), row["generation_s"])
                            for row in csv.DictReader(stream) if row["event"] == "generated")
        return sorted(rows)
    assert generated_trace(capped_dir) == generated_trace(uncapped_dir)

    capped_drops = sum(row["packet_cap_drops"] for row in capped_channel["per_patient_radio"])
    uncapped_submitted = sum(row["application_submitted"] for row in uncapped_channel["per_patient_radio"])
    capped_submitted = sum(row["application_submitted"] for row in capped_channel["per_patient_radio"])
    assert capped_drops > 0
    assert capped_submitted < uncapped_submitted
    assert sum(1 for path in capped_dir.glob("*.csv")
               for row in csv.DictReader(path.open(newline="", encoding="utf-8"))
               if row["event"] == "cap_dropped") == capped_drops

    # Cap drops happen above the MAC; admitted transmissions still traverse the
    # real ns-3 MAC, where retransmissions remain separately observable.
    assert sum(row["data_mpdu_tx"] for row in capped_channel["per_patient_radio"]) > 0
    assert all(row["packet_cap"] == 1 for row in capped_channel["per_patient_radio"])


@pytest.mark.skipif(not BINARY.is_file(), reason="ns-3 executable not built")
def test_mac_retransmissions_remain_separate_from_application_packet_caps(tmp_path):
    settings = HospitalSettings.load(CONFIG)
    topology = HospitalTopology(settings.topology)
    patient_ids = [bed.id for ward in topology.wards for bed in ward.beds]

    def run(label, cap):
        def action(_state, _channel):
            return {
                "patient_packet_caps": {str(pid): cap for pid in patient_ids},
                # A persistent, deterministic weak sensor-to-AP link.
                "patient_link_shadowing_db": {str(pid): -90.0 for pid in patient_ids},
            }
        return run_channel_plan(
            label, 1, "reflected", -1, "pi4", 48201, 5.2, .25, False,
            BINARY, settings=settings, packet_event_dir=tmp_path / label,
            control_callback=action, control_interval=1.0,
        )["per_channel"][0]

    uncapped = run("mac-retries-uncapped", 0)
    capped = run("mac-retries-cap-one", 1)
    uncapped_rows = uncapped["per_patient_radio"]
    capped_rows = capped["per_patient_radio"]

    assert uncapped["generated"] == capped["generated"]
    assert sum(row["data_mpdu_retries"] for row in uncapped_rows) > 0
    assert sum(row["data_mpdu_retries"] for row in capped_rows) > 0
    assert sum(row["packet_cap_drops"] for row in capped_rows) > 0
    assert all(row["packet_cap_drops"] == 0 for row in uncapped_rows)
    assert all(row["data_mpdu_retries"] >= 0 for row in capped_rows)
    assert all(row["packet_cap"] == 1 for row in capped_rows)
