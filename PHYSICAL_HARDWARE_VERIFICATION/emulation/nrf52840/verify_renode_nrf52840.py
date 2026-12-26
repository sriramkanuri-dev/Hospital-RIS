"""Automated verification harness for Renode v1.17.1 nRF52840 emulation."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RENODE = ROOT / "PHYSICAL_HARDWARE_VERIFICATION/toolchains/renode/renode"
RESC = ROOT / "PHYSICAL_HARDWARE_VERIFICATION/emulation/nrf52840/run_nrf52840_test.resc"
UART_TRACE = ROOT / "PHYSICAL_HARDWARE_VERIFICATION/emulation/nrf52840/uart0_trace.txt"
OUT_JSON = ROOT / "PHYSICAL_HARDWARE_VERIFICATION/emulation/nrf52840/renode_test_results.json"

REQUIRED_MARKERS = [
    "BOOT: MAHDRL nRF52840 Renode Emulation v1.0",
    "PASS: CLOCK HFCLK started",
    "PASS: GPIO0 P0.13 toggle verified",
    "PASS: RADIO TXPOWER=0dBm cap verified",
    "PASS: TIMER0 configured 1MHz 200ms (5Hz ICU cadence)",
    "EVENT: injected packet loss seq=7 -> GPIO0 P0.04 failover HIGH",
    "RECOVER: gap detected=1 failover recovered at seq=8",
    "SUMMARY: trials=20 rx_ok=19 gaps=1 failovers=1 payload_bytes=12",
    "DONE: NRF52840_RENODE_EMU_PASS",
]


def run_test() -> dict:
    env = os.environ.copy()
    env["HOME"] = "/tmp"
    env["XDG_CONFIG_HOME"] = "/tmp"
    env["XDG_DATA_HOME"] = "/tmp"
    proc = subprocess.run(
        [str(RENODE), "--disable-gui", "--console", "-e", f"include @{RESC}"],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=False,
    )
    trace = UART_TRACE.read_text(errors="replace") if UART_TRACE.exists() else ""
    checks = {m: (m in trace) for m in REQUIRED_MARKERS}
    unhandled = [line.strip() for line in proc.stdout.splitlines() if "Unhandled" in line]
    result = {
        "evidence_class": "RENODE_MCU_EMULATION",
        "emulator": "Renode v1.17.1",
        "target": "nRF52840 (Cortex-M4, bare-metal ELF)",
        "exit_code": proc.returncode,
        "all_checks_passed": (proc.returncode == 0) and all(checks.values()),
        "checks": checks,
        "renode_warnings_unhandled": unhandled,
        "not_emulated": [
            "BLE 5.3 link-layer RF physics & air-interface packet error rate",
            "DC-DC buck converter switching efficiency",
            "Physical sleep/active current draw (requires nRF52840-DK + PPK2)",
            "Full Zephyr RTOS / nRF Connect SDK BLE host stack",
        ],
    }
    OUT_JSON.write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    res = run_test()
    print(json.dumps(res, indent=2))
    raise SystemExit(0 if res["all_checks_passed"] else 1)
