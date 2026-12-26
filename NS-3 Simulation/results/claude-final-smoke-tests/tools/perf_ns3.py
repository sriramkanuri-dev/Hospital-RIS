#!/usr/bin/env python3
"""Time each ns-3 child process of the 3-channel plan (wall, CPU, peak RSS).

scaling     traffic duration 2, 4, 8, 16, 32 s at 0.25 s sampling (seed 1603)
load        8 s at 0.25, 0.10 and 0.05 s sampling (offered-load scaling)
repeat      8 s, seed 1603, five repetitions: wall-time spread and CSV determinism
Simulated time per run is 1 s warm-up + traffic duration + 0.25 s drain.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

SM = Path(__file__).resolve().parents[1]
PKG = SM.parents[1]
sys.path[:0] = [str(PKG / "src"), str(PKG.parent)]

from hospital_ns3 import ns3_adapter  # noqa: E402
from wardrl.hospital.settings import HospitalSettings  # noqa: E402

CHILDREN = []


def timed_run_wait4(command, text=True, capture_output=True, timeout=None, **kwargs):
    start = time.monotonic()
    out_path = SM / "runs/perf/.child-stdout"; err_path = SM / "runs/perf/.child-stderr"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w") as out, err_path.open("w") as err:
        child = subprocess.Popen(command, stdout=out, stderr=err)
        _, status, usage = os.wait4(child.pid, 0)
    wall = time.monotonic() - start
    CHILDREN.append({"wall_s": wall, "cpu_s": usage.ru_utime + usage.ru_stime,
                     "max_rss_mib": usage.ru_maxrss / 1024.})
    return subprocess.CompletedProcess(command, os.waitstatus_to_exitcode(status),
                                       out_path.read_text(), err_path.read_text())


ns3_adapter.subprocess.run = timed_run_wait4


def one(settings, duration, interval, seed, event_dir=None):
    CHILDREN.clear()
    start = time.monotonic()
    payload = ns3_adapter.run_channel_plan("perf", 3, "reflected", -1, "pi4", seed, duration, interval, False,
                                           PKG / "build/hospital-ns3", settings, objective="minimax",
                                           packet_event_dir=event_dir)
    total_wall = time.monotonic() - start
    ns3_wall = sum(c["wall_s"] for c in CHILDREN)
    simulated = 1. + duration + .25
    row = {"duration_s": duration, "interval_s": interval, "seed": seed, "generated": payload["generated"],
           "received": payload["received"], "pdr": payload["pdr"],
           "mac_failed_data_attempts": payload["mac_failed_data_attempts"],
           "rx_sinr_samples": payload["rx_sinr_samples"],
           "python_plus_ns3_wall_s": total_wall, "ns3_wall_s_sum": ns3_wall,
           "ns3_cpu_s_sum": sum(c["cpu_s"] for c in CHILDREN),
           "ns3_peak_rss_mib": max(c["max_rss_mib"] for c in CHILDREN),
           "adapter_overhead_s": total_wall - ns3_wall,
           "simulated_s_per_channel": simulated,
           "real_time_factor": 3 * simulated / ns3_wall,
           "packet_events_per_wall_s": (payload["generated"] + payload["received"]) / ns3_wall,
           "children": list(CHILDREN)}
    if event_dir is not None:
        digest = hashlib.sha256()
        for path in sorted(Path(event_dir).glob("*.csv")):
            digest.update(path.read_bytes())
        row["events_sha256"] = digest.hexdigest()
    print(json.dumps({k: v for k, v in row.items() if k != "children"}), flush=True)
    return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("study", choices=("scaling", "load", "repeat"))
    args = parser.parse_args()
    settings = HospitalSettings.load(PKG / "config/hospital_v2_selected.json")
    rows = []
    if args.study == "scaling":
        for duration in (2., 4., 8., 16., 32.):
            rows.append(one(settings, duration, .25, 1603))
    elif args.study == "load":
        for interval in (.25, .1, .05):
            rows.append(one(settings, 8., interval, 1603))
    else:
        for rep in range(5):
            rows.append(one(settings, 8., .25, 1603, SM / f"runs/perf/repeat-{rep}"))
    out = SM / f"metrics/perf-ns3-{args.study}.json"
    out.write_text(json.dumps({"study": args.study, "logical_cpus": os.cpu_count(),
                               "note": "ns-3 children run sequentially (one per channel group)",
                               "rows": rows}, indent=2) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
