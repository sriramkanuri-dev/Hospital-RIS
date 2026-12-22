#!/usr/bin/env python3
"""Reproduce target-AP, RIS-assisted roaming and matched controller validation.

This script performs packet-level ns-3 simulations and read-only checkpoint
inference. It never starts training or writes model weights.
"""
from __future__ import annotations
import csv
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent
sys.path.insert(0, str(PROJECT))
sys.path.insert(0, str(ROOT / "src"))
from hospital_ns3.ns3_adapter import run_channel_plan
from wardrl.hospital.settings import HospitalSettings

OUT = ROOT / "results/target-ap-roaming"
OUT.mkdir(parents=True, exist_ok=True)
BINARY = ROOT / "build/hospital-ns3"
PYTHON = PROJECT / ".venv/bin/python"
BASE = ROOT / "config/dynamic-test/one-ward-two-beds.json"
CHECKPOINT = PROJECT / "outputs/final-research/training-stabilized/joint-s341/best.pt"


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def ris_roam(seed: int) -> dict:
    settings = HospitalSettings.load(BASE)
    data = settings.export()
    data["wards"][0]["manual_aps"] = 2
    settings = HospitalSettings.from_mapping(data)
    ward = settings.simulation(seed).topology.wards[0]
    ap_ids = list(ward.access_points)
    patient_id = ward.beds[0].id
    state = {"initial_ap": None, "target_ap": None, "stage": 0, "moves": []}
    def action(snapshot, _channel):
        patient = next(x for x in snapshot["per_patient"] if x["patient_id"] == patient_id)
        actual = patient.get("ap_id")
        confirmations = int(patient.get("handover_confirmations", 0))
        if state["stage"] == 0 and actual is not None:
            state["initial_ap"] = actual
            state["target_ap"] = next(ap for ap in ap_ids if ap != actual)
            state["stage"] = 1
            target = state["target_ap"]
            # For this measured geometry, code 2 makes AP 2's reflected path
            # decodable and code 1 makes AP 1's path decodable. The same ward RIS
            # phase is shared by both patients for the complete control interval.
            code = 1 if target == ap_ids[0] else 2
            return {"patient_ap_association": {str(patient_id): target},
                    "ris_codes": {"1": code}}
        if state["stage"] == 1 and confirmations >= 1 and actual == state["target_ap"]:
            state["moves"].append({"observed_at_s": snapshot["time_s"], "associated_ap": actual,
                                   "association_time_s": patient["last_handover_time_s"],
                                   "request_time_s": patient["handover_request_time_s"]})
            state["stage"] = 2
            target = state["initial_ap"]
            code = 1 if target == ap_ids[0] else 2
            return {"patient_ap_association": {str(patient_id): target},
                    "ris_codes": {"1": code}}
        if state["stage"] == 2 and confirmations >= 2 and actual == state["initial_ap"]:
            state["moves"].append({"observed_at_s": snapshot["time_s"], "associated_ap": actual,
                                   "association_time_s": patient["last_handover_time_s"],
                                   "request_time_s": patient["handover_request_time_s"]})
            state["stage"] = 3
        return {}
    events = OUT / f"ris-assisted-roam-seed{seed}-events"
    result = run_channel_plan("ris-assisted-target-roam", 1, "reflected", -1, "pi4", seed,
        6., .25, False, BINARY, settings, packet_event_dir=events,
        control_callback=action, control_interval=.5)
    station = next(x for x in result["per_channel"][0]["per_station_radio"]
                   if x["station"] == 0)
    event_file = Path(result["per_channel"][0]["packet_events_csv"])
    with event_file.open(newline="") as f:
        rows = list(csv.DictReader(f))
    last_assoc = float(station["last_handover_time_s"])
    offered_after = sum(r["event"] == "generated" and float(r["generation_s"]) >= last_assoc for r in rows)
    delivered_after = sum(r["event"] == "received" and float(r["generation_s"]) >= last_assoc for r in rows)
    return {"seed": seed, "initial_ap": state["initial_ap"], "requested_ap_sequence":
            [m["associated_ap"] for m in state["moves"]], "handover_moves": state["moves"],
            "all_moves_confirmed": len(state["moves"]) == 2 and station["handover_confirmations"] == 2,
            "generated": result["generated"], "received": result["received"], "pdr": result["pdr"],
            "post_final_handover_offered": offered_after,
            "post_final_handover_delivered": delivered_after,
            "post_final_handover_pdr": delivered_after / max(1, offered_after),
            "handover_requests": station["handover_requests"],
            "handover_confirmations": station["handover_confirmations"],
            "deassociation_events": station["deassoc_events"],
            "association_events": station["assoc_events"], "arp_drops": station["arp_dropped"],
            "ip_drops": station["ip_dropped"], "queue_drops": station["queue_dropped"] ,
            "ns3_packet_events_csv": str(event_file.resolve())}


def controller_run(seed: int, controller: str) -> dict:
    data = json.loads(BASE.read_text())
    data["wards"][0]["beds"] = 10
    data["wards"][0]["manual_aps"] = 2
    data["radio"]["direct"] = True
    # Matched synthetic overload workload: each sensor offers 8,192 bits/50 ms
    # (163.84 kbit/s); the configured AP application service budget is 64 kbit/s.
    data["network"]["packet_bits"] = 8192
    config = OUT / "matched-overload-config.json"
    config.write_text(json.dumps(data, indent=2) + "\n")
    output = OUT / f"{controller}-overload-seed{seed}.json"
    cmd = [str(PYTHON), "-m", "hospital_ns3.persistent_hospital", "--config", str(config),
           "--output", str(output), "--binary", str(BINARY), "--seed", str(seed),
           "--duration", "4", "--interval", ".05", "--control-interval", ".5",
           "--channels", "1", "--propagation", "combined", "--controller", controller,
           "--charger", "off", "--tpc", "off"]
    if controller == "mahdrl":
        cmd.extend(["--checkpoint", str(CHECKPOINT)])
    env = dict(os.environ)
    env["PYTHONPATH"] = f"{ROOT / 'src'}:{PROJECT}" + (
        f":{env['PYTHONPATH']}" if env.get("PYTHONPATH") else "")
    subprocess.run(cmd, cwd=PROJECT, env=env, check=True, text=True, capture_output=True)
    result = json.loads(output.read_text())
    rows = result["per_patient"]
    return {"controller": controller, "seed": seed, "config": str(config.resolve()),
            "checkpoint": str(CHECKPOINT.resolve()) if controller == "mahdrl" else None,
            "pdr": result["pdr"], "weighted_aoi_s": result["priority_weighted_aoi_s"],
            "generated": result["generated"], "received": result["received"],
            "assoc_events": result["assoc_events"], "deassoc_events": result["deassoc_events"],
            "handover_confirmations": sum(r.get("handover_confirmations", 0) for r in rows),
            "ap_distribution": {str(i): sum(r.get("ap_index") == i for r in rows) for i in (0, 1)},
            "queue_drops": sum(r["queue_dropped"] for r in rows),
            "final_patient_ap": {str(r["patient_id"]): r.get("ap_index") for r in rows},
            "output_json": str(output.resolve())}


def icu_failover(seed: int) -> dict:
    settings = HospitalSettings.load(BASE)
    data = settings.export()
    data["wards"][0]["beds"] = 10
    data["wards"][0]["manual_aps"] = 3
    data["wards"][0]["kind"] = "icu"
    data["radio"]["direct"] = True
    settings = HospitalSettings.from_mapping(data)
    sim = settings.simulation(seed); ward = sim.topology.wards[0]
    ap_ids = list(ward.access_points); patient_ids = [bed.id for bed in ward.beds]
    state = {"failed_ap": None, "affected": [], "target_map": {}}
    def action(snapshot, _channel):
        if state["failed_ap"] is not None:
            return {}
        rows = {int(x["patient_id"]): x for x in snapshot["per_patient"]}
        counts = {ap: sum(x.get("ap_id") == ap for x in rows.values()) for ap in ap_ids}
        failed = max(counts, key=counts.get)
        if counts[failed] == 0:
            return {}
        state["failed_ap"] = failed
        state["affected"] = [pid for pid, row in rows.items() if row.get("ap_id") == failed]
        gains = abs(sim.radios[ward.id].communication(
            sim.radios[ward.id].coverage_code("combined", objective="minimax"))) ** 2
        for pid in state["affected"]:
            local = patient_ids.index(pid)
            candidates = [ap for ap in ap_ids if ap != failed]
            target = max(candidates, key=lambda ap: gains[local, ap_ids.index(ap)])
            state["target_map"][str(pid)] = target
        return {"ap_enabled": {str(ap_ids.index(failed)): 0},
                "patient_ap_association": state["target_map"]}
    events = OUT / f"icu-failover-seed{seed}-events"
    result = run_channel_plan("icu-ap-failover", 1, "combined", -1, "pi4", seed, 6., .25,
        False, BINARY, settings, packet_event_dir=events,
        control_callback=action, control_interval=.5)
    patients = {int(x["station"]): x for x in result["per_channel"][0]["per_station_radio"]}
    target_confirmed = []
    for pid in state["affected"]:
        station_id = patient_ids.index(pid)
        row = patients[station_id]
        target_confirmed.append({"patient_id": pid, "target_ap": state["target_map"][str(pid)],
            "actual_ap_index": row["ap_index"], "confirmed": row["ap_index"] == ap_ids.index(state["target_map"][str(pid)]),
            "assoc_events": row["assoc_events"], "deassoc_events": row["deassoc_events"],
            "received": row["received"], "generated": row["generated"],
            "arp_drops": row["arp_dropped"], "ip_drops": row["ip_dropped"]})
    offered_bps = len(patient_ids) * settings.network.packet_bits / .25
    return {"seed": seed, "ward_kind": ward.config.kind, "beds": len(patient_ids), "ap_ids": ap_ids,
        "initially_failed_ap": state["failed_ap"], "affected_patient_count": len(state["affected"]),
        "failover_targets": target_confirmed, "all_affected_confirmed": bool(target_confirmed) and
            all(x["confirmed"] for x in target_confirmed), "hospital_pdr": result["pdr"],
        "generated": result["generated"], "received": result["received"],
        "offered_application_bps": offered_bps,
        "configured_ap_application_budget_bps": settings.network.ap_rate_bps,
        "all_10_patient_offered_rate_bps": offered_bps,
        "single_ap_utilization_if_all_assigned": offered_bps / settings.network.ap_rate_bps,
        "evidence_boundary": "10-bed ICU packet scenario in ns-3; synthetic topology; not clinical validation"}


def main():
    before_hash = digest(CHECKPOINT)
    roam = [ris_roam(seed) for seed in (4401, 4402, 4403, 4404, 4405)]
    overloaded = [controller_run(seed, controller)
                 for seed in (5002, 5003, 5004) for controller in ("heuristic", "mahdrl")]
    icu = [icu_failover(5101)]
    after_hash = digest(CHECKPOINT)
    report = {"evidence_type": "ns-3.44 packet simulation; no physical hardware measurement",
        "roaming_configuration": {"beds": 2, "APs": 2, "SSIDs": "one shared hospital ESS",
            "IPv4": "one bridged 10.41.0.0/16 subnet; stable sensor address and UDP socket",
            "control_interval_s": .5, "sampling_interval_s": .25, "RIS": "512-element model; one shared ward code"},
        "ris_assisted_repeated_roaming": roam,
        "matched_overload_configuration": {"beds": 10, "APs": 2, "packet_bits": 8192,
            "sampling_interval_s": .05, "application_budget_bps_per_AP": 64000,
            "offered_bps_per_sensor": 163840, "duration_s": 4, "development_seeds": [5002,5003,5004]},
        "matched_overload_controller_runs": overloaded,
        "icu_ap_failure_and_failover": icu,
        "checkpoint_sha256_before": before_hash, "checkpoint_sha256_after": after_hash,
        "checkpoint_unchanged": before_hash == after_hash,
        "no_training_or_weight_updates": True}
    path = OUT / "target-ap-roaming-and-controller-validation.json"
    path.write_text(json.dumps(report, indent=2) + "\n")
    with (OUT / "target-ap-roaming-and-controller-validation.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["scenario", "controller", "seed", "pdr",
            "weighted_aoi_s", "generated", "received", "handover_confirmations",
            "deassociation_events", "post_final_handover_pdr"])
        writer.writeheader()
        for row in roam:
            writer.writerow({"scenario": "ris-assisted-repeated-roam", "controller": "explicit valid requests",
                "seed": row["seed"], "pdr": row["pdr"], "weighted_aoi_s": "",
                "generated": row["generated"], "received": row["received"],
                "handover_confirmations": row["handover_confirmations"],
                "deassociation_events": row["deassociation_events"],
                "post_final_handover_pdr": row["post_final_handover_pdr"]})
        for row in overloaded:
            writer.writerow({"scenario": "matched-overload", "controller": row["controller"],
                "seed": row["seed"], "pdr": row["pdr"], "weighted_aoi_s": row["weighted_aoi_s"],
                "generated": row["generated"], "received": row["received"],
                "handover_confirmations": row["handover_confirmations"],
                "deassociation_events": row["deassoc_events"], "post_final_handover_pdr": ""})
    print(json.dumps({"report": str(path.resolve()), "roam_runs": len(roam),
        "roam_confirmed_runs": sum(x["all_moves_confirmed"] for x in roam),
        "controller_runs": len(overloaded), "checkpoint_unchanged": before_hash == after_hash}))


if __name__ == "__main__":
    main()
