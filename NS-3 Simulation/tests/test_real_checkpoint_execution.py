"""Real frozen checkpoint in persistent ns-3 (110 beds, 50 J candidate config).

Runs best.pt (update 4,830) read-only for a short closed loop with every
learned action field applied, and checks that decisions reach ns-3, packets
flow, energy is conserved and the checkpoint bytes are unchanged.
"""
import hashlib
import json
from pathlib import Path

import pytest

from hospital_ns3 import persistent_hospital

ROOT = Path(__file__).resolve().parents[2]
BINARY = ROOT / "NS-3 Simulation/build/hospital-ns3"
CHECKPOINT = ROOT / "outputs/guided-experiments-10000/icu-110-candidate/best.pt"
CONFIG = ROOT / ("outputs/guided-experiments-10000/icu-110-candidate/final-optimization/"
                 "candidates/config/hospital_v2_candidate_50j_rxfloor.json")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.skipif(not (BINARY.is_file() and CHECKPOINT.is_file() and CONFIG.is_file()),
                    reason="ns-3 binary, frozen checkpoint or 50 J config missing")
def test_frozen_best_checkpoint_runs_with_all_action_fields(tmp_path):
    before = sha256(CHECKPOINT)
    out = tmp_path / "real.json"
    persistent_hospital.main(["--config", str(CONFIG), "--output", str(out), "--binary", str(BINARY),
                              "--seed", "71901", "--duration", "6", "--interval", ".25",
                              "--control-interval", "1", "--sampling-profile", "priority-adaptive",
                              "--charger", "off", "--initial-battery-j", "50", "--server-arp-prefill",
                              "--controller", "mahdrl", "--checkpoint", str(CHECKPOINT),
                              "--mahdrl-rate-allocation", "on", "--mahdrl-ap-activation", "on"])
    result = json.loads(out.read_text())
    assert sha256(CHECKPOINT) == before
    assert result["controller"] == "mahdrl" and result["checkpoint"] == str(CHECKPOINT.resolve())
    assert result["mahdrl_rate_allocation"] == "on" and result["mahdrl_ap_activation"] == "on"
    assert result["controller_ticks_per_group"] and min(result["controller_ticks_per_group"]) >= 5
    assert len(result["per_patient"]) == 110
    assert result["energy"]["battery_initial_total_j"] == pytest.approx(110 * 50.)
    assert abs(result["energy"]["residual_j"]) < 1e-6
    assert result["received"] > 0 and result["pdr"] > .9
    traces = [json.loads(line) for line in out.with_suffix(".patients.jsonl").read_text().splitlines()]
    # Learned admission budgets were applied to every patient after the first decision.
    late = [row for row in traces if row["time_s"] >= 2.]
    assert late and all(row["packet_cap"] >= 1 for row in late)
