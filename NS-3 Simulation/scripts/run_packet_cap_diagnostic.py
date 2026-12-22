#!/usr/bin/env python3
"""Matched persistent-ns-3 diagnostic for the WardAction packet cap."""
from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path

from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.topology import HospitalTopology
from hospital_ns3.ns3_adapter import run_channel_plan

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--seed", type=int, default=48201)
    parser.add_argument("--duration", type=float, default=5.2)
    args = parser.parse_args()
    settings = HospitalSettings.load(ROOT / "config/dynamic-test/one-ward-two-beds.json")
    topology = HospitalTopology(settings.topology)
    patient_ids = [bed.id for ward in topology.wards for bed in ward.beds]
    output = args.output or ROOT / "results/action-parity" / (
        "packet-cap-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    binary = ROOT / "build/hospital-ns3"
    if not binary.is_file():
        raise SystemExit(f"Build ns-3 first: {binary}")

    runs = {}
    for label, cap in (("uncapped", 0), ("cap_1", 1)):
        events = output / label / "packet-events"
        def controller(_state, _channel):
            return {"patient_packet_caps": {str(pid): cap for pid in patient_ids}}
        payload = run_channel_plan(
            label, 1, "reflected", -1, "pi4", args.seed, args.duration, .25, False,
            binary, settings=settings, packet_event_dir=events,
            control_callback=controller, control_interval=1.0,
        )
        channel = payload["per_channel"][0]
        stations = channel["per_patient_radio"]
        runs[label] = {
            "generated": payload["generated"], "received": payload["received"],
            "pdr": payload["pdr"],
            "application_submitted": sum(row["application_submitted"] for row in stations),
            "packet_cap_drops": sum(row["packet_cap_drops"] for row in stations),
            "data_mpdu_tx": sum(row["data_mpdu_tx"] for row in stations),
            "data_mpdu_retries": sum(row["data_mpdu_retries"] for row in stations),
            "mac_final_failures": sum(row["mac_final_failed"] for row in stations),
            "packet_events_csv": [str(path) for path in events.glob("*.csv")],
        }
        with (output / f"{label}-patients.csv").open("w", newline="", encoding="utf-8") as stream:
            fields = ["patient_id", "generated", "received", "application_submitted",
                      "packet_cap_drops", "data_mpdu_tx", "data_mpdu_retries", "mac_final_failed"]
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for row in channel["per_patient_radio"]:
                writer.writerow({key: row.get(key) for key in fields})

    def generated_trace(label):
        trace = []
        for name in runs[label]["packet_events_csv"]:
            with Path(name).open(newline="", encoding="utf-8") as stream:
                trace.extend((int(row["station"]), int(row["sequence"]), row["generation_s"])
                             for row in csv.DictReader(stream) if row["event"] == "generated")
        return sorted(trace)
    uncapped_trace, capped_trace = generated_trace("uncapped"), generated_trace("cap_1")
    results = {
        "experiment": "matched persistent ns-3 application packet cap",
        "seed": args.seed, "duration_s": args.duration, "packet_interval_s": .25,
        "controller_interval_s": 1.0, "topology": {"wards": 1, "patients": len(patient_ids)},
        "cap_semantics": "maximum newly admitted application packets per patient per controller interval; 0 means uncapped",
        "mac_retry_semantics": "admitted frames use ordinary ns-3 MAC retry behavior; cap is above the MAC",
        "generation_trace_identical": uncapped_trace == capped_trace,
        "generated_trace_rows": len(capped_trace), "runs": runs,
        "differences": {
            "application_submitted_cap1_minus_uncapped":
                runs["cap_1"]["application_submitted"] - runs["uncapped"]["application_submitted"],
            "explicit_cap_drops": runs["cap_1"]["packet_cap_drops"],
            "generated_packets_difference": runs["cap_1"]["generated"] - runs["uncapped"]["generated"],
        },
    }
    path = output / "summary.json"
    path.write_text(json.dumps(results, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(path), "generation_trace_identical": results["generation_trace_identical"],
                      "generated_packets": runs["cap_1"]["generated"],
                      "uncapped_submitted": runs["uncapped"]["application_submitted"],
                      "cap1_submitted": runs["cap_1"]["application_submitted"],
                      "cap_drops": runs["cap_1"]["packet_cap_drops"]}, indent=2))


if __name__ == "__main__":
    main()
