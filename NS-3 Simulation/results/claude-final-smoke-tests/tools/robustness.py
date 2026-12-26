#!/usr/bin/env python3
"""Invalid-input handling and Ctrl+C behaviour of the startup scripts.

Ctrl+C is reproduced as a terminal does it: SIGINT to the whole foreground
process group (the Python controller and its ns-3 child).
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from pathlib import Path

SM = Path(__file__).resolve().parents[1]
PKG = SM.parents[1]
OUT = SM / "runs/robustness"
OUT.mkdir(parents=True, exist_ok=True)
ERR = str(OUT / "invalid.json")
CASES = [
    ("run.sh", "missing ns-3 binary", ["--mode", "ns3", "--duration", "1", "--binary", "/nonexistent", "--output", ERR]),
    ("run.sh", "replay without --events", ["--mode", "replay", "--output", ERR]),
    ("run.sh", "replay with missing CSV", ["--mode", "replay", "--events", "/nonexistent.csv", "--output", ERR]),
    ("run.sh", "RIS code outside codebook", ["--mode", "ns3", "--duration", "1", "--ris-code", "99", "--output", ERR]),
    ("run.sh", "MAHDRL without checkpoint", ["--mode", "python", "--controller", "mahdrl", "--duration", "1", "--output", ERR]),
    ("run.sh", "unknown mode", ["--mode", "bogus", "--output", ERR]),
    ("run_closed_loop.sh", "MAHDRL without checkpoint", ["--controller", "mahdrl", "--epochs", "1", "--output", ERR]),
    ("run_closed_loop.sh", "zero epochs", ["--epochs", "0", "--output", ERR]),
    ("run_closed_loop.sh", "negative epoch length", ["--epoch-s", "-1", "--output", ERR]),
    ("run_closed_loop.sh", "zero sampling interval", ["--interval", "0", "--output", ERR]),
    ("run_closed_loop.sh", "missing checkpoint file", ["--controller", "mahdrl", "--checkpoint", "/nonexistent.pt", "--epochs", "1", "--output", ERR]),
]


def invalid_inputs():
    rows = []
    for script, case, argv in CASES:
        result = subprocess.run([str(PKG / "scripts" / script), *argv], capture_output=True, text=True, timeout=120)
        text = (result.stdout + result.stderr).strip().splitlines()
        rows.append({"script": script, "case": case, "exit_code": result.returncode,
                     "traceback": any("Traceback" in line for line in text),
                     "last_line": text[-1][:220] if text else "",
                     "output_written": Path(ERR).exists()})
        Path(ERR).unlink(missing_ok=True)
    return rows


def ctrl_c():
    command = [str(PKG / "scripts/run_closed_loop.sh"), "--controller", "heuristic", "--seed", "2950", "--epochs", "50",
               "--epoch-s", "2", "--output", str(OUT / "ctrl-c/run.json"), "--live-telemetry", str(OUT / "ctrl-c/live.json")]
    log = (OUT / "ctrl-c.log").open("w")
    child = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    time.sleep(6)
    before = subprocess.run(["pgrep", "-g", str(child.pid)], capture_output=True, text=True).stdout.split()
    sent = time.monotonic(); os.killpg(child.pid, signal.SIGINT)
    code = child.wait(30); stop_s = time.monotonic() - sent; log.close()
    time.sleep(1)
    # Count only ns-3 processes of the interrupted run (its session/process group), not other
    # simulations that may be running concurrently on the machine.
    group = subprocess.run(["pgrep", "-g", str(child.pid)], capture_output=True, text=True).stdout.split()
    leftover = [pid for pid in group if "hospital-ns3" in Path(f"/proc/{pid}/cmdline").read_text(errors="replace")
                ] if group else []
    try:
        epochs = len(json.loads((OUT / "ctrl-c/run.json").read_text())["epochs"]); valid = True
    except (OSError, ValueError, KeyError):
        epochs, valid = 0, False
    tail = (OUT / "ctrl-c.log").read_text().strip().splitlines()[-1:]
    return {"processes_in_group_before_signal": len(before), "exit_code": code, "seconds_to_stop": stop_s,
            "orphan_ns3_processes": len(leftover), "epochs_completed_before_interrupt": epochs,
            "result_json_still_valid": valid, "last_log_line": tail[0][:200] if tail else ""}


if __name__ == "__main__":
    report = {"invalid_inputs": invalid_inputs(), "ctrl_c": ctrl_c()}
    (SM / "metrics/robustness.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
