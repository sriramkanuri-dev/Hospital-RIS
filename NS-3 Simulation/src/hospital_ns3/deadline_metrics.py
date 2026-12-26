"""Packet-level deadline accounting from ns-3 generation and server RX events.

Only packets whose configured deadline has elapsed by the observation cutoff
are included in the denominator. Late received packets and matured packets not
received by the cutoff are violations. This handles right-censoring explicitly.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path


def analyze_packet_events(paths, patient_priorities, deadlines_s, observation_end_s):
    generated = {}
    received = {}
    for path in paths:
        with Path(path).open(newline="") as f:
            for row in csv.DictReader(f):
                # Link-state events share the packet trace but have no logical
                # sequence and must not enter packet deadline denominators.
                if row["event"] not in ("generated", "received"):
                    continue
                key = (int(row["patient_id"]), int(row["sequence"]))
                if row["event"] == "generated":
                    generated.setdefault(key, float(row["generation_s"]))
                elif row["event"] == "received":
                    t_rx = float(row["server_receive_s"])
                    # A full trace may be reused for an earlier observation
                    # window. Future receptions are unavailable at its cutoff.
                    if t_rx > observation_end_s:
                        continue
                    received[key] = min(received.get(key, float("inf")), t_rx)

    by_patient = defaultdict(lambda: {"matured": 0, "violations": 0, "late_received": 0,
                                      "undelivered_at_cutoff": 0})
    by_priority = defaultdict(lambda: {"matured": 0, "violations": 0, "late_received": 0,
                                       "undelivered_at_cutoff": 0})
    counts = {"generated": len(generated), "received_event_keys": len(received),
              "matured_packets": 0, "deadline_violations": 0, "late_received": 0,
              "undelivered_at_cutoff": 0, "right_censored": 0}
    for key, t_gen in generated.items():
        pid = key[0]
        priority = patient_priorities[pid]
        deadline = float(deadlines_s[priority])
        t_rx = received.get(key)
        if t_gen + deadline > observation_end_s:
            counts["right_censored"] += 1
            continue
        violation = t_rx is None or t_rx > t_gen + deadline
        row = by_patient[pid]; cls = by_priority[priority]
        row["matured"] += 1; cls["matured"] += 1; counts["matured_packets"] += 1
        if violation:
            row["violations"] += 1; cls["violations"] += 1
            counts["deadline_violations"] += 1
            if t_rx is None:
                row["undelivered_at_cutoff"] += 1; cls["undelivered_at_cutoff"] += 1
                counts["undelivered_at_cutoff"] += 1
            else:
                row["late_received"] += 1; cls["late_received"] += 1
                counts["late_received"] += 1
    for rows in (by_patient, by_priority):
        for v in rows.values():
            v["violation_rate"] = v["violations"] / v["matured"] if v["matured"] else None
    counts["violation_rate"] = (counts["deadline_violations"] / counts["matured_packets"]
                                if counts["matured_packets"] else None)
    return {"observation_end_s": float(observation_end_s),
            "denominator_rule": "generated packets whose configured deadline is <= observation_end_s",
            "violation_rule": "server receive timestamp later than generation+deadline, or no server receive by observation cutoff",
            "priority_deadlines_s": {k: float(v) for k, v in deadlines_s.items()},
            "counts": counts,
            "by_patient": {str(k): v for k, v in sorted(by_patient.items())},
            "by_priority": dict(by_priority)}
