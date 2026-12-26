#!/usr/bin/env python3
"""Run the shared website backend for a fixed period and poll both sites.

Records request latency (p50/p95/max), errors, backend resident memory and CPU
every second, and the shared simulator clock. Database and log stay inside
results/smoke-tests. Usage: website_soak.py --seconds 120 --mode plain|live|replay
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

SM = Path(__file__).resolve().parents[1]
PKG = SM.parents[1]
PROJECT = PKG.parent
TICK = os.sysconf("SC_CLK_TCK"); PAGE = os.sysconf("SC_PAGE_SIZE")


def proc(pid):
    tail = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
    return (int(tail[11]) + int(tail[12])) / TICK, int(tail[21]) * PAGE / 2**20


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=120.)
    parser.add_argument("--mode", choices=("plain", "live", "replay"), default="plain")
    parser.add_argument("--live", type=Path, default=PKG / "results/closed-loop-v4/live-seed2701.json")
    args = parser.parse_args()
    out = SM / "runs/website-soak"; out.mkdir(parents=True, exist_ok=True)
    command = [str(PROJECT / ".venv/bin/python"), "-m", "hospital_ns3.website_replay", "--config",
               str(PKG / "config/hospital_v2_selected.json"), "--database", str(out / f"{args.mode}.sqlite3")]
    if args.mode == "live": command += ["--live-telemetry", str(args.live)]
    if args.mode == "replay": command += ["--event-dir", str(PKG / "results/packet-events")]
    env = {**os.environ, "PYTHONPATH": f"{PKG / 'src'}:{PROJECT}"}
    log = (out / f"{args.mode}.log").open("w")
    server = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env)
    try:
        ready = time.monotonic()
        for _ in range(100):
            try:
                urllib.request.urlopen("http://127.0.0.1:8501/", timeout=1).read(); break
            except OSError:
                time.sleep(.1)
        startup_s = time.monotonic() - ready
        if args.mode == "plain":
            urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8501/api/control/start", method="POST"), timeout=5).read()
        latencies = {8501: [], 8502: []}; errors = 0; samples = []
        start = time.monotonic(); next_sample = start; cpu0, _ = proc(server.pid)
        while time.monotonic() - start < args.seconds:
            for port in (8501, 8502):
                t = time.monotonic()
                try:
                    body = urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=5).read()
                    latencies[port].append(time.monotonic() - t)
                    state = json.loads(body)
                except (OSError, ValueError):
                    errors += 1; state = {}
            if time.monotonic() >= next_sample:
                cpu, rss = proc(server.pid)
                samples.append({"t_s": time.monotonic() - start, "rss_mib": rss, "cpu_s": cpu - cpu0,
                                "running": state.get("running"),
                                "sim_time_s": (state.get("telemetry") or {}).get("time_s")})
                next_sample += 1.
            time.sleep(.25)
    finally:
        server.send_signal(signal.SIGTERM)
        try: server.wait(10)
        except subprocess.TimeoutExpired: server.kill()
        log.close()
    first, last = samples[0], samples[-1]
    tail = [s["rss_mib"] for s in samples if s["t_s"] >= args.seconds / 2]
    q = lambda xs, p: sorted(xs)[int(p * (len(xs) - 1))]
    summary = {"mode": args.mode, "seconds": args.seconds, "startup_to_first_page_s": startup_s,
               "requests": sum(map(len, latencies.values())), "errors": errors,
               "latency_ms": {str(p): {"p50": 1e3 * q(v, .5), "p95": 1e3 * q(v, .95), "max": 1e3 * max(v)}
                              for p, v in latencies.items() if v},
               "rss_mib_start": first["rss_mib"], "rss_mib_end": last["rss_mib"],
               "rss_mib_max": max(s["rss_mib"] for s in samples),
               "rss_mib_second_half_range": max(tail) - min(tail),
               "mean_cpu_percent_one_core": 100 * last["cpu_s"] / last["t_s"],
               "simulator_running_at_end": last["running"], "sim_time_end_s": last["sim_time_s"],
               "server_exit_code": server.returncode, "samples": samples}
    (SM / f"metrics/website-soak-{args.mode}.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "samples"}, indent=2))


if __name__ == "__main__":
    main()
