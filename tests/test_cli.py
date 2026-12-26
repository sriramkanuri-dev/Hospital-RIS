"""Tests for the unified MAHDRL CLI."""
from __future__ import annotations

import json
import subprocess
import sys


def test_cli_doctor():
    p = subprocess.run([sys.executable, "-m", "wardrl.cli", "doctor"], capture_output=True, text=True, check=False)
    assert p.returncode == 0
    d = json.loads(p.stdout)
    assert d["patients"] == 110
    assert d["wards"] == 11
    assert d["unit_modulus_error"] < 1e-12


def test_cli_simulate():
    p = subprocess.run(
        [sys.executable, "-m", "wardrl.cli", "simulate", "--scenario", "stationary", "--seed", "911", "--duration", "5.0"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p.returncode == 0
    d = json.loads(p.stdout)
    assert d["conservation_ok"] is True
    assert d["max_tx_dbm"] <= 17.0
