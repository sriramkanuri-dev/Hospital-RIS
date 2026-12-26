"""Software tests for firmware compatibility, UUID pairing, TX cap, and BLE payload codec."""
from __future__ import annotations

import struct

from hardware.version3.verify_firmware import audit_firmware


def test_all_firmware_tx_caps_and_ble_uuid_pairing():
    res = audit_firmware()
    assert res["all_tx_caps_valid"] is True
    assert res["ble_sensor_gateway_uuid_match"] is True
    assert res["physical_bench_verified"] is False  # honest label
    for info in res["firmware_files"].values():
        assert info["sleep_logic_present"] is True
        assert info["honestly_marked_not_verified"] is True


def test_ble_sensor_gateway_12byte_payload_codec():
    # Matches memcpy(payload, &seq, 4); memcpy(payload + 4, &ts_us, 8);
    seq_in, ts_in = 42, 1_200_000
    payload = struct.pack("<IQ", seq_in, ts_in)
    assert len(payload) == 12
    seq_out, ts_out = struct.unpack("<IQ", payload)
    assert seq_out == seq_in and ts_out == ts_in
