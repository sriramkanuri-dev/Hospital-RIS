"""final_evaluation.load_model must load trained checkpoints under PyTorch >= 2.6 (weights_only)."""
import hashlib
from pathlib import Path

import pytest
import torch

CHECKPOINT = Path("outputs/guided-experiments-10000/icu-110-candidate/best.pt")
pytestmark = pytest.mark.skipif(not CHECKPOINT.is_file(), reason="preserved checkpoint absent")


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_load_model_matches_restricted_api_loader_and_leaves_file_unchanged():
    from wardrl.hospital.api import load_policy_checkpoint
    from wardrl.hospital.final_evaluation import load_model
    before = _digest(CHECKPOINT)
    model, reference = load_model(CHECKPOINT), load_policy_checkpoint(CHECKPOINT)
    assert not model.training and model.joint_control and model.packet_options == 3
    assert model.geometry_prior_enabled is True
    for (name, a), (other, b) in zip(model.state_dict().items(), reference.state_dict().items()):
        assert name == other and torch.equal(a, b)
    assert _digest(CHECKPOINT) == before == "fe96ffb4731c0723e499bff6e3e6443894defc48c11af0e43d44d4d280f093c8"


def test_load_model_inference_is_deterministic_and_matches_api_loader():
    from wardrl.hospital.api import load_policy_checkpoint
    from wardrl.hospital.final_evaluation import load_model
    from wardrl.hospital.gym_env import small_settings
    from wardrl.hospital.learning import observe
    sim = small_settings(wards=2, beds=4).simulation(seed=5)
    observation = observe(sim, sim.snapshot(), True)
    outputs = []
    for model in (load_model(CHECKPOINT), load_model(CHECKPOINT), load_policy_checkpoint(CHECKPOINT)):
        with torch.no_grad():
            actions, choices, log_prob, _, value = model.decision(observation, greedy=True)
        outputs.append((actions, [c.tolist() for c in choices], float(log_prob), float(value)))
    assert outputs[0] == outputs[1] == outputs[2]


def test_load_model_still_rejects_unsafe_payloads(tmp_path):
    from wardrl.hospital.final_evaluation import load_model
    from pathlib import PurePosixPath  # picklable, but not an allowlisted global

    path = tmp_path / "unsafe.pt"
    torch.save({"model": {}, "config": {}, "payload": PurePosixPath("x")}, path)
    with pytest.raises(__import__("pickle").UnpicklingError):
        load_model(path)
