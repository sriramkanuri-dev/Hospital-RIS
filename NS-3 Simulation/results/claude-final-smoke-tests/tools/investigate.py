#!/usr/bin/env python3
"""Independent investigations for the smoke/regression audit.

Sub-commands (all outputs go under results/smoke-tests):
  epoch-study  Fixed-controller closed loop with 8 s total traffic split into
               1, 2, 4, 8 or 16 epochs; quantifies epoch-reset packet effects.
  sinr-audit   Runs the matched seed-1603 scenario with the instrumented audit
               copy of the validator; classifies the aggregate SINR samples.
  energy       Recomputes the closed-loop sensor energy spend from the packet CSV
               files and configuration constants and checks ledger consistency.
  integrity    Validates every packet-event CSV file (pairing, ordering, ages).
  feedback     Checks each epoch's applied controls equal the previous decision.
  dynamic      Checks battery continuity of stable patient IDs across topology
               changes in the dynamic configuration-sequence run.
Only measured values are written; nothing here alters recorded results.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

SM = Path(__file__).resolve().parents[1]
PKG = SM.parents[1]
PROJECT = PKG.parent
sys.path[:0] = [str(PKG / "src"), str(PROJECT)]

from wardrl.hospital.settings import HospitalSettings  # noqa: E402

CONFIG = PKG / "config/hospital_v2_selected.json"
BINARY = PKG / "build/hospital-ns3"


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    print(f"wrote {path}")


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


# --------------------------------------------------------------------------- epoch study
def epoch_study(args):
    from hospital_ns3.closed_loop import run
    out = SM / "runs/epoch-study"
    total = 8.0
    rows = []
    for seed in args.seeds:
        for epochs in (1, 2, 4, 8, 16):
            epoch_s = total / epochs
            output = out / f"fixed-seed{seed}-epochs{epochs:02d}.json"
            ns = argparse.Namespace(config=CONFIG, config_sequence=None, output=output,
                                    live_telemetry=out / f"live-seed{seed}-epochs{epochs:02d}.json",
                                    binary=BINARY, controller="fixed", checkpoint=None, seed=seed,
                                    epochs=epochs, epoch_s=epoch_s, interval=.25, channels=3,
                                    propagation="reflected", ris_code=-1, ris_objective="minimax",
                                    profile="pi4")
            start = time.monotonic()
            run(ns)
            wall = time.monotonic() - start
            data = json.loads(output.read_text())
            loss = Counter(); by_seq = Counter()
            drained = 0
            for epoch_row in data["epochs"]:
                for channel in epoch_row["ns3"]["per_channel"]:
                    events = read_csv(channel["packet_events_csv"])
                    got = {(e["station"], e["sequence"]) for e in events if e["event"] == "received"}
                    for e in events:
                        if e["event"] == "received" and float(e["server_receive_s"]) - 1. > epoch_s:
                            drained += 1
                        if e["event"] == "generated":
                            order = "first" if e["sequence"] == "0" else "second" if e["sequence"] == "1" else "later"
                            by_seq[(order, (e["station"], e["sequence"]) in got)] += 1
                        if e["event"] != "generated" or (e["station"], e["sequence"]) in got:
                            continue
                        local = float(e["generation_s"]) - 1.
                        window = ("first_0.25s_of_epoch" if local < .25 else
                                  "last_0.25s_of_epoch" if local >= epoch_s - .25 else "middle_of_epoch")
                        loss[window] += 1
            last = data["epochs"][-1]
            mac_attempts = sum(e["ns3"]["mac_failed_data_attempts"] for e in data["epochs"])
            mac_final = sum(e["ns3"]["mac_final_data_failures"] for e in data["epochs"])
            rows.append({"seed": seed, "epochs": epochs, "epoch_s": epoch_s,
                         "generated": last["aoi"]["generated"], "received": last["aoi"]["received"],
                         "lost": last["aoi"]["generated"] - last["aoi"]["received"],
                         "pdr": last["aoi"]["pdr"],
                         "weighted_aoi_s": last["aoi"]["priority_weighted_mean_aoi_s"],
                         "mean_aoi_s": last["aoi"]["mean_server_aoi_s"],
                         "mean_delay_s": last["aoi"]["mean_delay_s"],
                         "mac_failed_data_attempts": mac_attempts, "mac_final_data_failures": mac_final,
                         "lost_by_generation_window": dict(loss),
                         "loss_by_packet_order_in_epoch": {o: {"generated": by_seq[(o, True)] + by_seq[(o, False)],
                                                               "lost": by_seq[(o, False)]} for o in ("first", "second", "later")},
                         "received_in_drain_window": drained, "wall_s": wall,
                         "simulated_traffic_s_per_wall_s": total / wall})
            print(json.dumps(rows[-1]))
    dump(SM / "metrics/epoch-study.json", {"description": "Fixed geometry controller (minimax code, balanced "
         "association, 0.25 s sampling), reflected propagation, 3 channel groups; 8 s traffic split into "
         "N barrier-synchronised ns-3 epochs. epochs=1 is one continuous ns-3 run.", "rows": rows})


# --------------------------------------------------------------------------- SINR audit
def sinr_audit(args):
    from hospital_ns3.ns3_adapter import run_channel_plan
    settings = HospitalSettings.load(CONFIG)
    payload = run_channel_plan("sinr-audit", 3, "reflected", -1, "pi4", 1603, 8., .25, False,
                               Path(args.binary), settings, objective="minimax")
    channels = []
    for item in payload["per_channel"]:
        audit = item["audit_sinr"]
        channels.append({"channel": item["channel"], "wards": item["wards"], "stations": item["stations"],
                         "aps": item["aps"], "generated": item["generated"], "received": item["received"],
                         "rx_sinr_samples": item["rx_sinr_samples"], "mean_rx_sinr_linear": item["mean_rx_sinr_linear"],
                         **audit})
    kinds = defaultdict(lambda: {"samples": 0, "linear_sum": 0., "db_sum": 0.})
    for item in channels:
        for kind, value in item["by_kind"].items():
            kinds[kind]["samples"] += value["samples"]
            kinds[kind]["linear_sum"] += value["mean_linear"] * value["samples"]
            kinds[kind]["db_sum"] += value["mean_db"] * value["samples"]
    total = sum(v["samples"] for v in kinds.values())
    summary = {kind: {"samples": v["samples"], "share": v["samples"] / total,
                      "mean_linear": v["linear_sum"] / v["samples"], "mean_db": v["db_sum"] / v["samples"]}
               for kind, v in sorted(kinds.items())}
    python = json.loads((SM / "runs/modes/python-matched-seed1603.json").read_text())
    dump(SM / "metrics/sinr-audit.json", {
        "description": "Instrumented copy (tools/hospital-ns3-sinr-audit.cc) of the validator; same inputs as the "
                       "matched seed-1603 run. Samples come from MonitorSnifferRx on AP PHYs: successfully "
                       "received frames only.",
        "aggregate_mean_rx_sinr_linear": payload["mean_rx_sinr_linear"],
        "aggregate_samples": payload["rx_sinr_samples"], "generated": payload["generated"],
        "received": payload["received"], "by_kind": summary, "per_channel": channels,
        "python_matched_mean_sinr_linear": python.get("mean_sinr_linear")})


# --------------------------------------------------------------------------- energy audit
def energy(args):
    report = []
    for path in sorted((SM / "runs").rglob("*.json")):
        try:
            data = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict) or data.get("mode") != "ns3-epoch-closed-loop" or not data.get("epochs"):
            continue
        previous_total = None
        previous_ids = None
        for row in data["epochs"]:
            settings = HospitalSettings.load(row["config"]); net = settings.network
            dt = row["aoi"]["epoch_duration_s"]
            generated = received = 0
            for channel in row["ns3"]["per_channel"]:
                for e in read_csv(channel["packet_events_csv"]):
                    generated += e["event"] == "generated"; received += e["event"] == "received"
            beds = row["topology_beds"]
            per_packet = (net.sample_j + net.processing_j + net.active_w * net.sample_active_s +
                          net.transmit_j + net.active_w * net.tx_active_extra_s)
            expected = (beds * (net.sleep_w + net.leakage_w) * dt + generated * per_packet +
                        received * net.reception_j + row["ns3"]["mac_failed_data_attempts"] * net.retransmission_j)
            ledger = row["energy"]
            after = row["battery_after_j"]; total_after = sum(after.values())
            item = {"run": str(path.relative_to(SM)), "epoch": row["epoch"], "beds": beds,
                    "csv_generated": generated, "csv_received": received,
                    "independent_spend_j": expected, "ledger_spend_j": ledger["sensor_energy_spent_j"],
                    "spend_relative_error": abs(expected - ledger["sensor_energy_spent_j"]) / max(expected, 1e-30),
                    "stored_j": ledger["battery_energy_stored_j"], "net_energy_j": ledger["net_energy_j"],
                    "unserved_j": ledger["energy_unserved_j"],
                    "conservation_residual_j": ledger["conservation_residual_j"],
                    "min_battery_j": min(after.values()), "max_battery_j": max(after.values()),
                    "capacity_j": net.battery_capacity_j}
            if previous_total is not None and set(after) == previous_ids:
                delta = total_after - previous_total
                item["battery_delta_j"] = delta
                item["capacity_clipped_j_inferred"] = ledger["net_energy_j"] + ledger["energy_unserved_j"] - delta
            previous_total, previous_ids = total_after, set(after)
            report.append(item)
    worst = max((r["spend_relative_error"] for r in report), default=None)
    dump(SM / "metrics/energy-audit.json", {"epochs_checked": len(report), "max_spend_relative_error": worst,
         "max_abs_conservation_residual_j": max((abs(r["conservation_residual_j"]) for r in report), default=None),
         "batteries_within_bounds": all(0 <= r["min_battery_j"] and r["max_battery_j"] <= r["capacity_j"] for r in report),
         "rows": report})


# --------------------------------------------------------------------------- integrity
def integrity(args):
    roots = [SM / "runs", PKG / "results/packet-events", PKG / "results/closed-loop-v4/closed-loop-events"]
    files = sorted({p for root in roots if root.exists() for p in root.rglob("*.csv")})
    # Only packet-event CSV files (other CSV files, e.g. per-patient summaries or resource samples, are skipped).
    files = [p for p in files if {"event", "sequence"} <= set(p.open().readline().strip().split(","))]
    totals = Counter(); problems = []
    for path in files:
        rows = read_csv(path)
        gen = {}; rx = {}
        for e in rows:
            key = (e["station"], e["sequence"])
            if e["event"] == "generated":
                if key in gen: problems.append((str(path), "duplicate generation", key))
                gen[key] = float(e["generation_s"])
            elif e["event"] == "received":
                if key in rx: problems.append((str(path), "duplicate reception", key))
                rx[key] = e
        for key, e in rx.items():
            g = float(e["generation_s"]); r = float(e["server_receive_s"]); age = float(e["age_s"])
            if key not in gen: problems.append((str(path), "reception without generation", key))
            elif abs(gen[key] - g) > 1e-9: problems.append((str(path), "generation time mismatch", key))
            if r < g: problems.append((str(path), "received before generated", key))
            if abs((r - g) - age) > 1e-6: problems.append((str(path), "age field mismatch", key))
        per_station = defaultdict(list)
        for (station, seq) in gen: per_station[station].append(int(seq))
        gaps = sum(sorted(v) != list(range(len(v))) for v in per_station.values())
        if gaps: problems.append((str(path), "non-contiguous sequences", gaps))
        totals["files"] += 1; totals["generated"] += len(gen); totals["received"] += len(rx)
    dump(SM / "metrics/packet-integrity.json", {"files": totals["files"], "generated": totals["generated"],
         "received": totals["received"], "problems": len(problems), "problem_examples": problems[:20]})


# --------------------------------------------------------------------------- feedback
def feedback(args):
    checks = []
    for path in sorted((SM / "runs").rglob("*.json")):
        try:
            data = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict) or data.get("mode") != "ns3-epoch-closed-loop" or "epochs" not in data:
            continue
        epochs = data["epochs"]
        for a, b in zip(epochs, epochs[1:]):
            decision = a["control_applied_next_epoch"]; applied = b["ns3"]
            item = {"run": str(path.relative_to(SM)), "from_epoch": a["epoch"], "controller": a["controller"]}
            if decision.get("sampling_interval_s") is not None:
                item["interval_ok"] = abs(applied["interval_s"] - decision["sampling_interval_s"]) < 1e-12
            codes = decision.get("ris_codes") or {}
            if codes:
                item["codes_ok"] = all(int(applied["selected_codes"][str(k)]) == int(v) for k, v in codes.items())
            elif decision.get("ris_code") not in (None, -1):
                item["codes_ok"] = all(int(v) == int(decision["ris_code"]) for v in applied["selected_codes"].values())
            modes = decision.get("association_modes") or decision.get("association_mode")
            got = applied.get("association_mode")
            if isinstance(modes, dict) and modes:
                item["association_ok"] = {int(k): v for k, v in (got or {}).items()} == {int(k): v for k, v in modes.items()}
            elif isinstance(modes, str):
                item["association_ok"] = got == modes
            checks.append(item)
    flags = [v for c in checks for k, v in c.items() if k.endswith("_ok")]
    dump(SM / "metrics/controller-feedback.json", {"transitions": len(checks), "checks": len(flags),
         "all_passed": all(flags), "rows": checks})


# --------------------------------------------------------------------------- dynamic
def dynamic(args):
    data = json.loads((SM / "runs/modes/dynamic/expand-shrink.json").read_text())
    epochs = data["epochs"]; rows = []
    initial = HospitalSettings.load(epochs[0]["config"]).network.initial_battery_j
    for a, b in zip(epochs, epochs[1:]):
        before = {int(k): v for k, v in a["battery_after_j"].items()}
        after = {int(k): v for k, v in b["battery_after_j"].items()}
        stable = sorted(set(before) & set(after)); new = sorted(set(after) - set(before))
        removed = sorted(set(before) - set(after))
        rows.append({"from_epoch": a["epoch"], "beds_before": a["topology_beds"], "beds_after": b["topology_beds"],
                     "stable_ids": stable, "new_ids": new, "removed_ids": removed,
                     "stable_continuity": {str(p): {"end_of_previous_j": before[p], "end_of_this_j": after[p],
                                                    "change_j": after[p] - before[p]} for p in stable},
                     "stable_not_reset": all(after[p] < initial and after[p] <= before[p] + 1e-6 for p in stable),
                     "new_start_from_initial": all(after[p] <= initial for p in new)})
    dump(SM / "metrics/dynamic-topology.json", {"initial_battery_j": initial, "transitions": rows})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("epoch-study", "sinr-audit", "energy", "integrity", "feedback", "dynamic"))
    parser.add_argument("--seeds", type=int, nargs="*", default=[2711, 2712, 2713])
    parser.add_argument("--binary", default=None)
    args = parser.parse_args()
    {"epoch-study": epoch_study, "sinr-audit": sinr_audit, "energy": energy, "integrity": integrity,
     "feedback": feedback, "dynamic": dynamic}[args.command](args)


if __name__ == "__main__":
    main()
