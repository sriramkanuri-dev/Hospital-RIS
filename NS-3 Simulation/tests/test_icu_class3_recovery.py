"""Regression tests for opt-in IEEE 802.11 Class 3 mismatch recovery (--icuClass3Recovery)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CPP = ROOT / "NS-3 Simulation/src/cpp/hospital-ns3-task10.cc"
DDM_DIR = ROOT / "outputs/dqn-ddm-correction-20261224/trained-150ep-doubleq/mahdrl-ddm"


def test_class3_recovery_flag_is_opt_in_and_bounded():
    text = CPP.read_text()
    assert "bool g_icuClass3Recovery = false;" in text
    assert 'cli.AddValue("icuClass3Recovery"' in text
    assert "CheckClass3Recovery" in text
    assert "std::min(5.0, 0.25 * std::pow(2.0" in text
    assert "IsAssociated(staAddr).has_value()" in text
    assert "Simulator::Schedule(MilliSeconds(5), &CheckClass3Recovery, stream);" in text
    assert "Simulator::Schedule(MilliSeconds(25), &CheckClass3Recovery, stream);" in text


@pytest.mark.skipif(os.environ.get("HOSPITAL_SLOW_TESTS") != "1" or not DDM_DIR.exists(),
                    reason="slow ns-3 regression; set HOSPITAL_SLOW_TESTS=1")
def test_class3_recovery_clears_seed_97301_patient_103_violation(tmp_path):
    env = {**os.environ, "HOSPITAL_NS3_EXTRA_ARGS": "--icuClass3Recovery=1"}
    run = subprocess.run(
        [sys.executable, "-I", str(ROOT / "outputs/preliminary-training-20261224/eval_ns3.py"),
         "--controller", "mahdrl-ddm", "--agent-dir", str(DDM_DIR), "--ris-policy", "controller",
         "--seeds", "97301", "--sampling-override", "1.0", "--out", str(tmp_path / "out")],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=600)
    assert run.returncode == 0, run.stderr[-400:]
    summary = json.loads((tmp_path / "out/summary.json").read_text())
    row = summary["per_seed"]["97301"]
    assert row["icu_peak_aoi_violations_gt_0p5s"] == []
    assert row["icu_max_peak_aoi_s"] <= 0.5
    assert row["max_tx_dbm"] <= 17.0
