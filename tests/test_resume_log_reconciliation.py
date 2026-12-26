"""Regression tests for resume log deduplication and --ris-switch-penalty CLI wiring."""
from __future__ import annotations

import json
from pathlib import Path

from wardrl.hospital import train_offpolicy
from wardrl.hospital.train_offpolicy import build_parser, make_env, reconcile_log_on_resume


def test_reconcile_log_on_resume_drops_post_checkpoint_records(tmp_path: Path):
    log = tmp_path / "train-log.jsonl"
    records = [
        {"step": 10, "episode": 0, "reward": -1.0},
        {"step": 20, "episode": 1, "reward": -2.0},
        {"step": 30, "episode": 2, "reward": -3.0},  # post-checkpoint orphan
        {"step": 40, "episode": 3, "reward": -4.0},  # post-checkpoint orphan
    ]
    log.write_text("\n".join(json.dumps(r) for r in records) + "\n")

    dropped = reconcile_log_on_resume(log, resume_step=20, resume_episode=2)
    assert dropped == 2
    kept = [json.loads(line) for line in log.read_text().splitlines() if line.strip()]
    assert [r["episode"] for r in kept] == [0, 1]
    assert [r["step"] for r in kept] == [10, 20]


def test_resume_after_extra_logged_episodes_has_no_duplicates(tmp_path: Path):
    out = tmp_path / "run"
    # Phase 1: train 3 episodes (15 steps of max_steps=5), checkpoint at step 10 (ep 2)
    train_offpolicy.main([
        "--algo", "dqn",
        "--env", "python",
        "--output", str(out),
        "--steps", "10",
        "--max-steps", "5",
        "--checkpoint-every", "5",
        "--batch-size", "4",
        "--device", "cpu",
        "--seed", "7",
    ])
    log = out / "train-log.jsonl"
    # Simulate process crash after writing 2 uncheckpointed episodes past step 10 / ep 2
    with log.open("a") as f:
        f.write(json.dumps({"step": 15, "episode": 2, "reward": -99.0, "orphan": True}) + "\n")
        f.write(json.dumps({"step": 20, "episode": 3, "reward": -98.0, "orphan": True}) + "\n")

    # Phase 2: resume to 20 steps (4 episodes total: 0, 1, 2, 3)
    train_offpolicy.main([
        "--algo", "dqn",
        "--env", "python",
        "--output", str(out),
        "--steps", "20",
        "--max-steps", "5",
        "--checkpoint-every", "5",
        "--batch-size", "4",
        "--device", "cpu",
        "--seed", "7",
        "--resume",
    ])
    rows = [json.loads(line) for line in log.read_text().splitlines() if line.strip()]
    assert [r["episode"] for r in rows] == [0, 1, 2, 3]
    assert [r["step"] for r in rows] == [5, 10, 15, 20]
    assert not any(r.get("orphan") for r in rows)


def test_ris_switch_penalty_cli_flag_passes_through():
    ap = build_parser()
    args_default = ap.parse_args(["--algo", "dqn", "--output", "/tmp/x", "--steps", "10"])
    assert args_default.ris_switch_penalty == 0.0
    env0 = make_env(args_default)
    assert env0.ris_switch_penalty == 0.0

    args_pen = ap.parse_args([
        "--algo", "mahdrl-ddm", "--output", "/tmp/x", "--steps", "10", "--ris-switch-penalty", "0.02"
    ])
    assert args_pen.ris_switch_penalty == 0.02
    envp = make_env(args_pen)
    assert envp.ris_switch_penalty == 0.02
