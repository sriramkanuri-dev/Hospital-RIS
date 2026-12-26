#!/usr/bin/env python3
"""Exercise live dual-site controls against the shared local simulator."""
import json
import time
from urllib.request import Request, urlopen


BASE = "http://127.0.0.1:8501"


def request(path, method="GET", data=None):
    body = None if data is None else json.dumps(data).encode()
    req = Request(BASE + path, data=body, method=method,
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=5) as response:
        return json.load(response)


def main():
    checks = {}
    for port in (8501, 8502):
        with urlopen(f"http://127.0.0.1:{port}/", timeout=5) as response:
            page = response.read().decode()
        checks[f"{port}_page_served"] = len(page) > 100 and "<script" in page
    with urlopen("http://127.0.0.1:8502/assets/command.js") as response:
        js = response.read().decode()
    checks["dashboard_controls"] = ("ICU monitoring" in js and
        "/api/power/mains" in js and "/api/failure" in js)
    with urlopen("http://127.0.0.1:8501/assets/animation.js") as response:
        animation = response.read().decode()
    checks["simulation_controls"] = ("icu-ap-fail" in animation and
        "/api/power/mains" in animation and "/api/failure" in animation)
    state = request("/api/state")
    telemetry = state["telemetry"]
    checks["110_bed_topology"] = (len(telemetry["patients"]) == 110 and
        telemetry["installed_ap_count"] == 23 and
        all(p["priority"] == "critical" for p in telemetry["patients"]
            if p["ward"] == 11))
    # Freeze the shared simulator while checking that a topology mutation does
    # not recreate existing patients.  AoI and battery are time-varying state,
    # so they can only be compared meaningfully across a paused interval.
    # Stop autonomous stepping during state-preservation assertions.  The
    # suspend endpoint pauses transmissions only; AoI and battery clocks still
    # advance while the simulator is running.
    request("/api/control/stop", "POST")
    patient_before = {p["id"]: (p["battery_j"], p["aoi_s"], p["priority"])
                      for p in request("/api/state")["telemetry"]["patients"]}
    topology_before = request("/api/topology")["counts"]
    added_bed = request("/api/infrastructure", "POST", {
        "operation": "add_bed", "ward_id": 1})["id"]
    after_add_bed = request("/api/topology")["counts"]
    request("/api/infrastructure", "POST", {
        "operation": "remove_bed", "ward_id": 1, "bed_id": added_bed})
    added_ward = request("/api/infrastructure", "POST", {
        "operation": "add_ward", "ward": {"beds": 1, "manual_aps": 1,
            "size": [24.0, 12.0, 3.5], "kind": "general"}})["id"]
    after_add_ward = request("/api/topology")["counts"]
    request("/api/infrastructure", "POST", {
        "operation": "remove_ward", "ward_id": added_ward})
    topology_after = request("/api/topology")["counts"]
    patients_after = request("/api/state")["telemetry"]["patients"]
    patient_after = {p["id"]: (p["battery_j"], p["aoi_s"], p["priority"])
                     for p in patients_after if p["id"] in patient_before}
    checks["dynamic_bed_add_remove"] = (after_add_bed["beds"] == 111 and
        topology_after == topology_before)
    checks["dynamic_ward_add_remove"] = (after_add_ward["wards"] == 12 and
        topology_after == topology_before)
    checks["patient_state_preserved"] = patient_after == patient_before
    request("/api/control/resume", "POST")
    checks["battery_telemetry"] = all(0 <= p["battery_fraction"] <= 1
        and p["battery_j"] >= 0 for p in patients_after)
    request("/api/control/start", "POST")
    time.sleep(.7)
    checks["icu_active_ap_pair"] = len(
        request("/api/state")["telemetry"]["active_aps"].get("11", [])) == 2
    request("/api/control/suspend", "POST")
    checks["suspend_resume"] = request("/api/state")["suspended"]
    request("/api/control/resume", "POST")
    checks["suspend_resume"] &= not request("/api/state")["suspended"]
    request("/api/failure", "POST", {"component": "ap", "failed": True,
        "ward_id": 11, "ap_id": 1})
    time.sleep(.4)
    active = request("/api/state")["telemetry"]["active_aps"].get("11", [])
    checks["one_ap_failover"] = bool(active) and 1 not in active
    request("/api/failure", "POST", {"component": "ap", "failed": True,
        "ward_id": 11, "ap_id": 2})
    time.sleep(.4)
    active = request("/api/state")["telemetry"]["active_aps"].get("11", [])
    checks["two_ap_failover"] = 3 in active
    for ap in (1, 2):
        request("/api/failure", "POST", {"component": "ap", "failed": False,
            "ward_id": 11, "ap_id": ap})
    request("/api/power/mains", "POST", {"mains_on": False})
    time.sleep(.4)
    power = request("/api/state")["telemetry"]["infrastructure_power"]
    checks["mains_cut_restore"] = power["mains_on"] is False
    request("/api/power/mains", "POST", {"mains_on": True})
    time.sleep(.4)
    power = request("/api/state")["telemetry"]["infrastructure_power"]
    checks["mains_cut_restore"] &= power["mains_on"] is True
    state = request("/api/state")
    checks["live_telemetry"] = (state["telemetry"]["time_s"] > 0 and
                                  len(state["telemetry"]["patients"]) == 110)
    request("/api/control/stop", "POST")
    print(json.dumps(checks, indent=2))
    if not all(checks.values()):
        raise SystemExit("website live-control verification failed")


if __name__ == "__main__":
    main()
