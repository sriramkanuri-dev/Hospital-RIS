"""Regression tests for the isolated 10,000-episode training package.

Run:  .venv/bin/python -m pytest "MAHDRL Training/tests" -q
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path

import pytest
import torch

PACKAGE = Path(__file__).resolve().parents[1]
SRC = PACKAGE / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from mahdrl_training import PACKAGE_ROOT, bootstrap, project_root  # noqa: E402
from mahdrl_training import config as campaign_config  # noqa: E402
from mahdrl_training import monitor  # noqa: E402
from mahdrl_training.inference_check import prior_rule_check  # noqa: E402
from mahdrl_training.policy import GuidedPolicy, load_policy  # noqa: E402
from mahdrl_training.trainer import evaluate, main as trainer_main  # noqa: E402

bootstrap()
from wardrl.hospital.learning import HierarchicalPolicy, observe  # noqa: E402

CAMPAIGN = PACKAGE / "configs" / "training-10000.json"
REFERENCE = project_root() / "outputs" / "guided-experiments-500" / "curriculum" / "best.pt"
REFERENCE_SHA = "3460e89ae23b7661fa1b4cc2fc3ca24a2cb66190da0b29c6a5e1ac8b1e82811a"


@pytest.fixture(scope="session")
def campaign():
    return campaign_config.load(CAMPAIGN)


@pytest.fixture(scope="session")
def observation(campaign):
    hospital = campaign_config.load_hospital(campaign.deployment)
    simulation = hospital.simulation(seed=campaign.seed)
    return observe(simulation, simulation.snapshot(), True)


def synthetic_observation(code_count=8, wards=2, patients=3, prior=True):
    rows = []
    for ward in range(1, wards + 1):
        features = torch.zeros(patients, 12)
        features[:, 0] = 0.5
        features[:, 4] = 0.4
        rows.append((ward, tuple(range(ward * 100, ward * 100 + patients)), features,
                     torch.zeros(6), code_count, 2,
                     torch.linspace(0, -6, code_count) if prior else None))
    return rows


# --- campaign -----------------------------------------------------------------
def test_campaign_pins_exactly_10000_episodes(campaign):
    assert campaign.episodes == 10000
    assert campaign["horizon"] == 32
    assert campaign.episodes * campaign["horizon"] == 320000
    assert campaign["validation_every"] == 50
    assert campaign.validation_seeds == (9401, 9402, 9403)


def test_training_and_validation_seeds_are_disjoint(campaign):
    training = set(campaign.training_seeds())
    assert not training.intersection(campaign.validation_seeds)
    assert campaign.episode_seed(0) == campaign.seed
    assert campaign.episode_seed(9999) == campaign.seed + 9999


def test_campaign_rejects_validation_overlap(campaign):
    values = dict(campaign.values)
    values["validation_seeds"] = (campaign.seed + 5,)
    with pytest.raises(campaign_config.CampaignError):
        campaign_config.validate(values, campaign.deployment)


def test_campaign_rejects_saturating_prior(campaign):
    values = dict(campaign.values)
    values["prior_bias_nats"] = 6.0
    with pytest.raises(campaign_config.CampaignError):
        campaign_config.validate(values, campaign.deployment)


def test_deployment_is_ten_wards_by_ten_beds(campaign):
    assert len(campaign.deployment["wards"]) == 10
    assert sum(int(ward.get("beds", 1)) for ward in campaign.deployment["wards"]) == 100


def test_curriculum_environment_builds_without_stepping(campaign):
    from dataclasses import replace
    hospital = campaign_config.load_hospital(campaign.deployment)
    stretched = replace(hospital, network=replace(
        hospital.network,
        sampling_intervals_s=tuple(value * 2.0 for value in hospital.network.sampling_intervals_s)))
    simulation = stretched.simulation(seed=campaign.seed)
    assert simulation.snapshot()["patients"]


def test_output_directory_is_outside_the_package(campaign):
    output = campaign_config.resolve_output(campaign)
    assert output.is_absolute()
    assert PACKAGE_ROOT not in output.parents


# --- policy -------------------------------------------------------------------
def test_additive_mode_reproduces_the_parent_exactly():
    torch.manual_seed(5)
    parent = HierarchicalPolicy(0, False)
    guided = GuidedPolicy(0, False, prior_mode="additive")
    guided.load_state_dict(parent.state_dict())
    observation = synthetic_observation()
    torch.manual_seed(31)
    parent_result = parent.decision(observation)
    torch.manual_seed(31)
    guided_result = guided.decision(observation)
    assert len(parent_result[1]) == len(guided_result[1])
    assert all(torch.equal(a, b) for a, b in zip(parent_result[1], guided_result[1]))
    assert torch.allclose(parent_result[2], guided_result[2])
    assert torch.allclose(parent_result[3], guided_result[3])
    assert torch.allclose(parent_result[4], guided_result[4])
    for ward, action in parent_result[0].items():
        other = guided_result[0][ward]
        assert action.code == other.code
        assert action.charging_fraction == other.charging_fraction
        assert action.ap_limit == other.ap_limit
        assert action.patient_weights == other.patient_weights


def test_bias_is_bounded_and_state_independent():
    policy = GuidedPolicy(0, False, prior_mode="bias", prior_bias_nats=0.1)
    first = torch.linspace(0, -6, 8)
    second = torch.linspace(-1, -6, 8)
    bias_a = policy.code_bias(3, 8, first)
    bias_b = policy.code_bias(3, 8, second)
    assert torch.equal(bias_a, bias_b)
    assert float(bias_a.abs().max()) <= 0.1 + 1e-7
    assert float(bias_a[0]) == 0.0


def test_additive_prior_can_dominate_a_state_sensitive_head():
    torch.manual_seed(7)
    policy = GuidedPolicy(0, False, prior_mode="bias", prior_bias_nats=0.1)
    with torch.no_grad():
        policy.ward_actor[2].weight[:8] *= 25.0
    observation = synthetic_observation()
    policy.decision(observation, greedy=True)
    spread = float((policy.last_code_logits[1] - policy.last_code_logits[1].mean()).abs().max())
    assert spread > 0.1  # the head can move; the bounded bias does not pin it


def test_policy_checkpoint_roundtrip(tmp_path):
    torch.manual_seed(11)
    policy = GuidedPolicy(0, False, prior_mode="bias", prior_bias_nats=0.1)
    state = {"model": policy.state_dict(), "episode": 3,
             "config": {"packet_options": 0, "joint_control": False,
                        "prior_mode": "bias", "prior_bias_nats": 0.1}}
    path = tmp_path / "episode.pt"
    torch.save(state, path)
    loaded, recovered = load_policy(path)
    assert recovered["episode"] == 3
    observation = synthetic_observation()
    with torch.inference_mode():
        first = policy.decision(observation, greedy=True)[0]
        second = loaded.decision(observation, greedy=True)[0]
    assert {k: v.code for k, v in first.items()} == {k: v.code for k, v in second.items()}


# --- decision rule ------------------------------------------------------------
def test_prior_rule_check_uses_measured_scale(campaign):
    result = prior_rule_check(campaign, 0.077)
    assert result["additive"]["distinct_winners"] <= 2
    assert result["bias"]["distinct_winners"] >= result["additive"]["distinct_winners"] + 2
    assert result["state_logit_movement_nats"] == pytest.approx(0.077)


# --- monitor ------------------------------------------------------------------
def _rows(values):
    return [{"episode": index + 1, "weighted_aoi_s": value} for index, value in enumerate(values)]


def test_monitor_detects_learning():
    result = monitor.analyse(_rows([3.0 - 2.0 * index / 99 for index in range(100)]))
    assert result["state"] == "learning"
    assert result["slope_per_episode"] < 0


def test_monitor_detects_plateau():
    result = monitor.analyse(_rows([1.0] * 100))
    assert "plateau" in result["flags"]


def test_monitor_detects_divergence():
    result = monitor.analyse(_rows([0.5] * 50 + [2.0] * 50))
    assert result["state"] == "diverged"


def test_monitor_flags_non_finite():
    values = [1.0] * 60
    values[59] = float("nan")
    result = monitor.analyse(_rows(values))
    assert "non_finite_metric" in result["flags"]


def test_threshold_crossed_only_once():
    assert monitor.threshold_crossed({"state": "learning"}, {"state": "diverged"})
    assert not monitor.threshold_crossed({"state": "diverged"}, {"state": "diverged"})


# --- inference ----------------------------------------------------------------
def test_evaluate_does_not_update_weights(campaign):
    torch.manual_seed(3)
    model = GuidedPolicy(0, False, prior_mode="bias")
    hospital = campaign_config.load_hospital(campaign.deployment)
    before = {key: value.clone() for key, value in model.state_dict().items()}
    result = evaluate(model, hospital, campaign.validation_seeds[0], 1, True)
    assert math.isfinite(result["weighted_aoi_s"])
    assert all(torch.equal(before[key], value) for key, value in model.state_dict().items())


def test_dry_run_writes_no_checkpoint(tmp_path):
    report = tmp_path / "dry-run.json"
    directory = tmp_path / "run"
    code = trainer_main(["--episodes", "2", "--directory", str(directory),
                         "--dry-run", "--dry-run-report", str(report), "--no-notify"])
    assert code == 0
    document = json.loads(report.read_text())
    assert document["checkpoint_files_written"] == 0
    assert document["weights_changed"] == []
    assert document["episodes"] == 2
    assert not list(directory.rglob("*.pt")) if directory.exists() else True


# --- resume and manifest ------------------------------------------------------
class _Args:
    def __init__(self, directory, resume=True, fresh=True):
        self.directory = directory
        self.resume = resume
        self.fresh = fresh
        self.no_notify = True
        self.allow_target_change = False
        self.stop_on_divergence = False


def _runner(campaign, directory):
    from mahdrl_training.trainer import Runner
    return Runner(campaign, _Args(directory))


def _write_checkpoint(runner, episode, model_hash=None, name="latest.pt"):
    import mahdrl_training.trainer as trainer
    state = {
        "model": runner.model.state_dict(), "optimizer": runner.optimizer.state_dict(),
        "torch_rng": torch.get_rng_state(), "episode": episode,
        "model_hash": model_hash or runner.campaign.model_hash(),
        "campaign_hash": "test", "config": {},
        "best_validation_aoi_s": 1.5, "best_episode": 2, "metrics": {"elapsed_s": 3.0},
    }
    directory = runner.directory / "checkpoints" if name.startswith("episode-") else runner.directory
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    trainer.atomic_save(state, path)
    return path


def test_fresh_runner_copies_the_reference_weights(campaign, tmp_path):
    from mahdrl_training.trainer import Runner
    runner = Runner(campaign, _Args(tmp_path / "run", resume=False, fresh=False))
    assert runner.initialization["sha256"] == REFERENCE_SHA
    reference = torch.load(REFERENCE, map_location="cpu", weights_only=True)["model"]
    for key, value in reference.items():
        assert torch.equal(runner.model.state_dict()[key], value), key


def test_fresh_start_does_not_modify_the_reference(campaign, tmp_path):
    from mahdrl_training.trainer import Runner
    Runner(campaign, _Args(tmp_path / "run", resume=False, fresh=False))
    assert hashlib.sha256(REFERENCE.read_bytes()).hexdigest() == REFERENCE_SHA


def test_resume_finds_archived_checkpoints(campaign, tmp_path):
    runner = _runner(campaign, tmp_path / "run")
    path = _write_checkpoint(runner, 5, name="episode-00000005.pt")
    found, state = runner.find_checkpoint()
    assert found == path
    assert state["episode"] == 5


def test_resume_accepts_a_partial_campaign(campaign, tmp_path):
    runner = _runner(campaign, tmp_path / "run")
    _write_checkpoint(runner, 5)
    runner.restore()
    assert runner.start_episode == 5
    assert runner.resume_source.endswith("latest.pt")


def test_resume_refuses_a_completed_campaign(campaign, tmp_path):
    from mahdrl_training.trainer import TrainingError
    runner = _runner(campaign, tmp_path / "run")
    _write_checkpoint(runner, campaign.episodes)
    with pytest.raises(TrainingError, match="already has"):
        runner.restore()


def test_resume_refuses_a_different_model(campaign, tmp_path):
    from mahdrl_training.trainer import TrainingError
    runner = _runner(campaign, tmp_path / "run")
    _write_checkpoint(runner, 5, model_hash="0" * 64)
    with pytest.raises(TrainingError, match="different model"):
        runner.find_checkpoint()


def test_memory_stop_status_is_not_complete(campaign, tmp_path):
    runner = _runner(campaign, tmp_path / "run")
    runner.finish_status("stopped_memory", 7, 3)
    status = json.loads((runner.directory / "STATUS.json").read_text())
    assert status["state"] == "stopped_memory"
    assert status["episode"] == 7
    assert status["exit_code"] == 3
    assert status["episodes"] == campaign.episodes


def test_manifest_hashes_every_artifact(campaign, tmp_path):
    import hashlib
    runner = _runner(campaign, tmp_path / "run")
    (runner.directory / "metrics.jsonl").write_text('{"episode": 1}\n')
    runner.write_manifest()
    manifest = json.loads((runner.directory / "MANIFEST.json").read_text())
    assert "metrics.jsonl" in manifest["files"]
    digest = hashlib.sha256((runner.directory / "metrics.jsonl").read_bytes()).hexdigest()
    assert manifest["files"]["metrics.jsonl"]["sha256"] == digest


# --- artifacts ----------------------------------------------------------------
def test_preserved_reference_checkpoint_is_untouched():
    assert REFERENCE.is_file()
    digest = hashlib.sha256(REFERENCE.read_bytes()).hexdigest()
    assert digest == REFERENCE_SHA


def test_plots_are_300_dpi(tmp_path, campaign):
    from mahdrl_training.plots import validation_histogram, time_budget
    from PIL import Image
    metrics = project_root() / "outputs" / "guided-experiments-500" / "curriculum" / "metrics.jsonl"
    for function, name in ((validation_histogram, "hist.png"), (time_budget, "budget.png")):
        path = tmp_path / name
        if function is validation_histogram:
            function(metrics, path)
        else:
            function(metrics, 10000, path)
        with Image.open(path) as image:
            dpi = image.info.get("dpi", (0, 0))
        assert round(dpi[0]) == 300, dpi
