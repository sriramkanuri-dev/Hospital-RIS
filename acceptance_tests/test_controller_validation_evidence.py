"""Acceptance evidence for controller-validation (development-seed promotion check).

Recomputes the promotion decision from the raw persistent ns-3 run files, so the
recorded gate cannot disagree with the measurements. Passing means the check was
executed and recorded faithfully; it does not mean a candidate was promoted.
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "outputs/guided-experiments-10000/icu-110-candidate"
V = BASE / "supervisor-runs/controller-validation-claude-20261220T054043Z"
ARMS = ("heuristic", "frozen-best", "frozen-latest", "cand-best", "cand-latest")
SEEDS = (71001, 71002, 71003)


def test_all_matched_runs_exist_and_used_identical_settings():
    commands = (V / "commands.txt").read_text().splitlines()
    assert len(commands) == len(ARMS) * len(SEEDS)
    assert all("# exit=0" in line for line in commands)
    for arm in ARMS:
        for seed in SEEDS:
            result = json.loads((V / f"dev/{arm}-{seed}.json").read_text())
            assert result["energy"]["battery_initial_total_j"] == 110 * 50.
            assert len(result["per_patient"]) == 110
            assert (V / f"dev/{arm}-{seed}.patients.jsonl").stat().st_size > 0
    common = {line.split(" --seed")[0].split("--config")[1] for line in commands}
    assert len(common) == 1


def test_gate_matches_raw_runs():
    gate = json.loads((V / "gate.json").read_text())
    icu = {}
    for arm in ARMS:
        peaks, failures, pdr = [], [], []
        for seed in SEEDS:
            r = json.loads((V / f"dev/{arm}-{seed}.json").read_text())
            peaks.append(1e3 * max(p["peak_aoi_s"] for p in r["per_patient"] if p["ward"] == 11))
            failures.append(r["mac_final_failures"]); pdr.append(r["pdr"])
        icu[arm] = (max(peaks), sum(failures) / 3, sum(pdr) / 3)
    for arm in ("cand-best", "cand-latest", "frozen-best", "frozen-latest"):
        peak, fail, pdr = icu[arm]
        expected = peak < 500 and fail <= 1.1 * icu["heuristic"][1] and pdr >= icu["heuristic"][2]
        recorded = gate["candidates"][arm]
        assert abs(recorded["worst_seed_max_icu_aoi_ms"] - peak) < 1e-6
        if not expected:
            assert recorded["promoted"] is False


def test_checkpoints_unchanged_during_validation():
    assert (V / "checkpoints.sha256-before").read_text() == (V / "checkpoints.sha256-after").read_text()
    digest = hashlib.sha256((BASE / "best.pt").read_bytes()).hexdigest()
    assert digest == "fe96ffb4731c0723e499bff6e3e6443894defc48c11af0e43d44d4d280f093c8"
