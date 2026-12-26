"""Host-side static & compatibility audit for all MAHDRL firmware files."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FW_FILES = {
    "v2_esp32c3_wifi_backup": ROOT / "hardware/esp32c3_backup_radio/esp32c3_backup_radio.ino",
    "v3_esp32c3_ble_sensor": ROOT / "hardware/version3/esp32c3_ble_sensor.ino",
    "v3_esp32c3_ble_gateway": ROOT / "hardware/version3/esp32c3_ble_gateway.ino",
    "v3_esp32c6_802154_sensor": ROOT / "hardware/version3/esp32c6_ieee802154_sensor.ino",
}


def audit_firmware() -> dict:
    report = {}
    for name, path in FW_FILES.items():
        text = path.read_text()
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        tx_cap_ok = (
            ("esp_wifi_set_max_tx_power(68)" in text)
            or ("ESP_PWR_LVL_N0" in text)
            or ("#define V3_TX_POWER_DBM  0" in text)
        )
        sleep_ok = ("esp_light_sleep_start" in text) or (name == "v3_esp32c3_ble_gateway")
        status_unverified = "NOT VERIFIED" in text
        uuids = sorted(set(re.findall(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text)))
        report[name] = {
            "path": str(path.relative_to(ROOT)),
            "sha256": sha,
            "bytes": len(text.encode()),
            "tx_cap_le_17dbm": tx_cap_ok,
            "sleep_logic_present": sleep_ok,
            "honestly_marked_not_verified": status_unverified,
            "uuids": uuids,
        }
    # Verify BLE sensor & gateway UUIDs match exactly
    sensor_uuids = report["v3_esp32c3_ble_sensor"]["uuids"]
    gw_uuids = report["v3_esp32c3_ble_gateway"]["uuids"]
    return {
        "firmware_files": report,
        "ble_sensor_gateway_uuid_match": (sensor_uuids == gw_uuids and len(sensor_uuids) == 2),
        "all_tx_caps_valid": all(v["tx_cap_le_17dbm"] for v in report.values()),
        "toolchain_compile_verified": False,
        "physical_bench_verified": False,
    }


if __name__ == "__main__":
    print(json.dumps(audit_firmware(), indent=2))
