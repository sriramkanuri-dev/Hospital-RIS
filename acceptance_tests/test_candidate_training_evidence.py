"""Acceptance evidence: the 500-update full-action candidate finished as specified.

Not in the default test paths (it inspects an output directory). Checks the
finished run: updates 1..500, warm start from the unchanged original best.pt
with a fresh optimizer, lr 1e-4, 50 J battery configuration with the -82 dBm
receiver floor, full action space (no --ns3-compatible-actions in the recorded
command line), finite metrics, and the training session has exited.
"""
import hashlib
import json
import math
import subprocess
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "outputs/guided-experiments-10000/icu-110-candidate"
RUN = BASE / "candidates/full-actions-lr1e-4-seed42301"
ORIGINAL_BEST_SHA = "fe96ffb4731c0723e499bff6e3e6443894defc48c11af0e43d44d4d280f093c8"


def test_original_checkpoint_unchanged():
    assert hashlib.sha256((BASE / "best.pt").read_bytes()).hexdigest() == ORIGINAL_BEST_SHA


def test_training_finished_500_updates_with_finite_metrics():
    rows = [json.loads(line) for line in (RUN / "metrics.jsonl").read_text().splitlines() if line.strip()]
    assert sorted({row["update"] for row in rows}) == list(range(1, 501))
    assert rows[-1]["update"] == 500
    for row in rows:
        for key in ("episode_reward", "weighted_aoi_s", "pdr", "grad_norm"):
            assert math.isfinite(float(row[key]))
    assert subprocess.run(["tmux", "has-session", "-t", "=mahdrl-sup-cand500"],
                          capture_output=True).returncode != 0, "training session still running"


def test_checkpoint_and_command_record_the_specified_configuration():
    latest = torch.load(RUN / "latest.pt", map_location="cpu", weights_only=False)
    config = latest["config"]
    assert int(latest["update"]) == 500
    assert config["warm_start"]["sha256"] == ORIGINAL_BEST_SHA and config["warm_start"]["source_update"] == 4830
    assert config["warm_start"]["optimizer_reset"] is True
    assert config["stability"]["learning_rate"] == 1e-4
    network = config["hospital"]["network"]
    assert network["battery_capacity_j"] == 50. and network["rx_sensitivity_dbm"] == -82.
    assert len(config["hospital"]["wards"]) == 11 and sum(w["beds"] for w in config["hospital"]["wards"]) == 110
    command = (RUN.parent / (RUN.name + ".command.txt")).read_text()
    assert "wardrl.hospital.train" in command and "--ns3-compatible-actions" not in command
    assert "--updates 500" in command and "hospital_v2_candidate_50j_rxfloor.json" in command
    assert (RUN / "best.pt").is_file()
