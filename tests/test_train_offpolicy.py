"""Regression tests for the off-policy training driver (smoke scale only)."""
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def run(output, *extra):
    cmd = [sys.executable, "-m", "wardrl.hospital.train_offpolicy", "--max-steps", "10",
           "--checkpoint-every", "10", "--batch-size", "8", "--output", str(output), *extra]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=600)
    return proc


def summary(proc):
    assert proc.returncode == 0, proc.stderr[-2000:]
    return json.loads(proc.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("algo", ["dqn", "qmix", "ddpg", "mahdrl-ddm"])
def test_smoke_finite_and_deterministic_eval(tmp_path, algo):
    a = summary(run(tmp_path / "a", "--algo", algo, "--steps", "30", "--eval-seeds", "901"))
    b = summary(run(tmp_path / "b", "--algo", algo, "--steps", "30", "--eval-seeds", "901"))
    assert a["updates"] > 0
    assert all(math.isfinite(r) for r in a["eval_returns"])
    assert a["eval_returns"] == b["eval_returns"]
    assert (tmp_path / "a" / "agent.pt").exists()


def test_resume_matches_uninterrupted(tmp_path):
    summary(run(tmp_path / "part", "--algo", "mahdrl-ddm", "--steps", "20", "--epsilon-decay-steps", "8"))
    # --resume without --epsilon-decay-steps must keep the saved schedule (8), not recompute 20% of --steps.
    resumed = summary(run(tmp_path / "part", "--algo", "mahdrl-ddm", "--steps", "60", "--resume",
                          "--eval-seeds", "901,902"))
    assert resumed["epsilon_decay_steps"] == 8
    full = summary(run(tmp_path / "full60", "--algo", "mahdrl-ddm", "--steps", "60", "--epsilon-decay-steps", "8",
                         "--eval-seeds", "901,902"))
    assert resumed["updates"] == full["updates"]
    assert resumed["eval_returns"] == full["eval_returns"]


def test_refuses_nonempty_output_without_resume(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep.txt").write_text("historical")
    proc = run(out, "--algo", "dqn", "--steps", "10")
    assert proc.returncode != 0
    assert (out / "keep.txt").read_text() == "historical"
