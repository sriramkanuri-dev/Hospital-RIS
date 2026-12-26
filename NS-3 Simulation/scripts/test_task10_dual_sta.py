#!/usr/bin/env python3
"""Focused stdlib integration regression for the Task 10 C++ transport."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
NS = ROOT / "NS-3 Simulation"
BINARY = Path(os.environ.get("HOSPITAL_TASK10_BINARY", NS / "build/hospital-ns3"))
LIBS = [NS / "build/recovery-library-v2/lib", NS / "vendor/ns-3.44-src/build/lib"]


def run_case(*, duplicate=False, failover=False, primary_loss=40, secondary_loss=45, test_drop_first=0):
    with tempfile.TemporaryDirectory(prefix="hospital-task10-") as td:
        directory = Path(td)
        geometry = directory / "geometry.txt"
        events = directory / "events.csv"
        geometry.write_text(
            "2 2\n"
            "0 0 1 0 1 0.25 1 0 0.05 6\n"
            "1 0 1 0 1 0.25 1 0 0.05 0\n"
            "0 1 2 0 1 0.25 0\n"
            "4 1 2 1 1 0.25 0\n"
            f"0 2 {primary_loss}\n"
            f"0 3 {secondary_loss}\n1 2 42\n1 3 55\n"
        )
        env = os.environ.copy()
        env["LD_LIBRARY_PATH"] = ":".join(map(str, LIBS)) + (
            ":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else ""
        )
        args = [str(BINARY), f"--input={geometry}", "--duration=2", "--interval=0.25",
                "--seed=97301", f"--eventFile={events}"]
        if duplicate:
            args.append("--duplicateIcu=1")
        if failover:
            args.append("--failoverIcu=1")
        if test_drop_first:
            args.append(f"--testDropFirst={test_drop_first}")
        completed = subprocess.run(args, env=env, check=True, capture_output=True, text=True, timeout=30)
        return json.loads(completed.stdout), events.read_text()


def run_invalid(*extra):
    with tempfile.TemporaryDirectory(prefix="hospital-task10-invalid-") as td:
        directory = Path(td)
        geometry = directory / "geometry.txt"
        geometry.write_text(
            "2 2\n"
            "0 0 1 0 1 0.25 1 0 0.05 6\n"
            "1 0 1 0 1 0.25 1 0 0.05 0\n"
            "0 1 2 0 1 0.25 0\n"
            "4 1 2 1 1 0.25 0\n"
            "0 2 40\n0 3 45\n1 2 42\n1 3 55\n"
        )
        env = os.environ.copy()
        env["LD_LIBRARY_PATH"] = ":".join(map(str, LIBS)) + (
            ":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else ""
        )
        args = [str(BINARY), f"--input={geometry}", "--duration=0.25", "--interval=0.25",
                "--seed=97301", *extra]
        return subprocess.run(args, env=env, capture_output=True, text=True, timeout=30)


@unittest.skipUnless(BINARY.is_file(), f"hospital binary not found: {BINARY}")
class DualStaRegression(unittest.TestCase):
    def test_hot_duplication_is_deduplicated_at_server(self):
        result, events = run_case(duplicate=True)
        baseline, _ = run_case()
        self.assertEqual(result["redundant_radios"], 1)
        self.assertGreater(result["redundant_copies_submitted"], 0)
        self.assertEqual(result["redundant_copies_submitted"], result["duplicate_packets_suppressed"])
        station = result["per_station_radio"][0]
        self.assertEqual(station["generated"], station["received"])
        self.assertNotEqual(station["redundant_ap_index"], station["ap_index"])
        self.assertGreater(station["data_mpdu_tx"], baseline["per_station_radio"][0]["data_mpdu_tx"])
        self.assertEqual(sum(line.startswith("duplicate_received,") for line in events.splitlines()),
                         result["duplicate_packets_suppressed"])

    def test_dual_sta_is_off_by_default(self):
        result, _ = run_case()
        self.assertEqual(result["redundant_radios"], 0)
        self.assertEqual(result["duplicate_packets_suppressed"], 0)

    def test_failover_uses_live_secondary_when_primary_has_no_association(self):
        result, _ = run_case(failover=True, primary_loss=200)
        station = result["per_station_radio"][0]
        self.assertEqual(result["redundant_radios"], 1)
        self.assertGreater(result["failover_packets_submitted"], 0)
        self.assertGreater(result["failover_switches"], 0)
        self.assertEqual(station["redundant_ap_index"], 1)
        self.assertGreater(station["received"], 0)
        self.assertEqual(result["duplicate_packets_suppressed"], 0)

    def test_no_secondary_is_created_below_documented_rx_floor(self):
        # At 17 dBm the default -79 dBm receive floor permits <=96 dB path loss.
        result, _ = run_case(failover=True, primary_loss=200, secondary_loss=96.5)
        self.assertEqual(result["redundant_radios"], 0)
        self.assertEqual(result["failover_packets_submitted"], 0)

    def test_failed_secondary_keeps_primary_service(self):
        result, _ = run_case(failover=True, primary_loss=40, secondary_loss=200)
        station = result["per_station_radio"][0]
        self.assertEqual(station["ap_index"], 0)
        self.assertGreater(station["received"], 0)
        self.assertEqual(result["failover_packets_submitted"], 0)

    def test_failover_activates_after_primary_delivery_stalls_while_associated(self):
        # Deterministic server-side loss simulates a blackholed primary data path;
        # both STA associations remain up, so association-only detection cannot pass.
        result, _ = run_case(failover=True, primary_loss=40, secondary_loss=45,
                             test_drop_first=8)
        station = result["per_station_radio"][0]
        self.assertEqual(station["assoc_events"], 1)
        self.assertGreater(result["failover_packets_submitted"], 0)
        self.assertGreater(result["failover_switches"], 0)

    def test_redundancy_modes_are_mutually_exclusive(self):
        result = run_invalid("--duplicateIcu=1", "--failoverIcu=1")
        self.assertNotEqual(result.returncode, 0)

    def test_failback_dwell_rejects_values_below_one_second(self):
        result = run_invalid("--failoverIcu=1", "--failoverRecoveryDwell=0.5")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Invalid validation parameters", result.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
