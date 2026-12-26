#!/usr/bin/env python3
"""Run one command and record wall time, CPU time and memory of its whole process tree.

Measurement sources (Linux only):
  * wall time: time.monotonic around the child;
  * CPU time: os.wait4 resource usage (user + system time of the child and every
    descendant it waited for);
  * peak resident set size (RSS) of a single process: ru_maxrss from os.wait4;
  * peak summed RSS of the live tree and the CPU utilisation timeline: /proc
    sampling every --interval seconds (sampling can miss sub-interval spikes).

Usage: measure.py --label NAME --out metrics.json [--samples samples.csv] -- command ...
The command's standard output and standard error are passed through unchanged.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

TICK = os.sysconf("SC_CLK_TCK")
PAGE = os.sysconf("SC_PAGE_SIZE")


def _stat(pid):
    try:
        raw = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    tail = raw[raw.rfind(")") + 2:].split()
    # fields after comm: state(0) ppid(1) ... utime(11) stime(12) ... rss(21)
    return int(tail[1]), int(tail[11]) + int(tail[12]), int(tail[21]) * PAGE


def tree(root):
    table = {}
    for entry in os.listdir("/proc"):
        if entry.isdigit():
            item = _stat(int(entry))
            if item:
                table[int(entry)] = item
    members, frontier = set(), [root]
    while frontier:
        pid = frontier.pop()
        if pid in members or pid not in table:
            continue
        members.add(pid)
        frontier.extend(p for p, (ppid, _, _) in table.items() if ppid == pid)
    return {pid: table[pid] for pid in members}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--samples", type=Path)
    parser.add_argument("--interval", type=float, default=0.2)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not command:
        parser.error("missing command")
    start = time.monotonic()
    child = subprocess.Popen(command)
    samples, done = [], threading.Event()
    seen_cpu = {}

    def sample():
        last_t, last_cpu = start, 0
        while not done.is_set():
            members = tree(child.pid)
            for pid, (_, cpu, _) in members.items():
                seen_cpu[pid] = cpu
            now = time.monotonic()
            cpu_total = sum(seen_cpu.values())
            rss = sum(r for _, _, r in members.values())
            dt = max(now - last_t, 1e-9)
            samples.append({"t_s": now - start, "processes": len(members), "rss_bytes": rss,
                            "cpu_percent_one_core": 100.0 * (cpu_total - last_cpu) / TICK / dt})
            last_t, last_cpu = now, cpu_total
            done.wait(args.interval)

    thread = threading.Thread(target=sample, daemon=True)
    thread.start()
    _, status, usage = os.wait4(child.pid, 0)
    wall = time.monotonic() - start
    done.set()
    thread.join()
    code = os.waitstatus_to_exitcode(status)
    cpu = usage.ru_utime + usage.ru_stime
    result = {
        "label": args.label, "command": command, "exit_code": code, "wall_s": wall,
        "cpu_user_s": usage.ru_utime, "cpu_system_s": usage.ru_stime, "cpu_total_s": cpu,
        "mean_cpu_percent_one_core": 100.0 * cpu / max(wall, 1e-9),
        "mean_cores_busy": cpu / max(wall, 1e-9), "logical_cpus": os.cpu_count(),
        "peak_single_process_rss_mib": usage.ru_maxrss / 1024.0,
        "peak_sampled_tree_rss_mib": max((s["rss_bytes"] for s in samples), default=0) / 2**20,
        "peak_sampled_cpu_percent_one_core": max((s["cpu_percent_one_core"] for s in samples), default=0.0),
        "max_processes": max((s["processes"] for s in samples), default=0),
        "sample_interval_s": args.interval, "sample_count": len(samples),
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "method": "os.wait4 rusage for CPU and single-process peak RSS; /proc sampling for tree RSS",
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n")
    if args.samples:
        with args.samples.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(samples[0]) if samples else ["t_s"])
            writer.writeheader()
            writer.writerows(samples)
    print(f"[measure] {args.label}: exit={code} wall={wall:.2f}s cpu={cpu:.2f}s "
          f"peakRSS={result['peak_sampled_tree_rss_mib']:.1f}MiB", file=sys.stderr)
    sys.exit(code)


if __name__ == "__main__":
    main()
