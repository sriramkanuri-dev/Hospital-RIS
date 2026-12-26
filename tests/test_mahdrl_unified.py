"""Regression tests for the unified, version-independent MAHDRL interface (wardrl.mahdrl)."""
from __future__ import annotations

import importlib

import numpy as np
import pytest

import wardrl.mahdrl as mahdrl
from wardrl.mahdrl import checkpoints, config, evaluation
from wardrl.version4 import HospitalV4Env

PUBLIC_MODULES = ["environment", "mobility", "ris", "ble", "network", "gateways", "harvesting", "energy",
                  "dqn", "ddpg", "qmix", "hybrid", "baselines", "checkpoints", "training", "evaluation",
                  "statistics", "visualization", "config"]


def test_canonical_config_matches_final_evaluated_config():
    canon = config.load_config(config.CANONICAL_CONFIG)
    frozen = config.load_config(config.FROZEN_SOURCE_CONFIG)
    assert config.physics_view(canon) == config.physics_view(frozen)
    assert canon["derived_from"] == "configs/version4/hospital_v4_5charger.json"


def test_final_topology():
    env = mahdrl.HospitalEnv(episode_duration_s=30.0)
    res = mahdrl.verify_topology(env)
    assert res["ok"], res["measured"]
    assert env.channel.unit_modulus_error == 0.0


def test_exact_5hz_icu_and_1hz_normal_traffic():
    env = mahdrl.HospitalEnv(episode_duration_s=30.0)
    agent = mahdrl.new_agent("fixed", env.agent_obs_dim, env.n_agents)
    obs, info = env.reset(seed=100801)
    done = False
    while not done:
        d, c = agent.act(obs, info["action_mask"], greedy=True)
        obs, _r, t, tr, info = env.step(d, c)
        done = t or tr
    assert int(np.sum(env.ble.generated[100:110])) == 1500
    assert int(np.sum(env.ble.generated[:100])) == 3000


@pytest.mark.parametrize("name", ["fixed", "mahdrl-ddm"])
def test_canonical_env_rollout_identical_to_frozen(name):
    def rollout(env):
        agent = checkpoints.load_controller(name, 0, env.agent_obs_dim, env.n_agents)
        obs, info = env.reset(seed=100801)
        if hasattr(agent, "prev_duty"):
            agent.prev_duty[:] = 0.85
        total, done = 0.0, False
        while not done:
            d, c = agent.act(obs, info["action_mask"], greedy=True)
            obs, r, t, tr, info = env.step(d, c)
            total += r
            done = t or tr
        return total, env.episode_summary()

    a = rollout(mahdrl.HospitalEnv(episode_duration_s=5.0))
    b = rollout(HospitalV4Env(config_path=config.FROZEN_SOURCE_CONFIG, scenario="combined_worst_case", episode_duration_s=5.0))
    assert a[0] == b[0]
    assert a[1] == b[1]


def test_all_final_checkpoints_load():
    env = mahdrl.HospitalEnv(episode_duration_s=1.0)
    for name in checkpoints.LEARNED:
        for seed in checkpoints.TRAIN_SEEDS:
            agent = checkpoints.load_controller(name, seed, env.agent_obs_dim, env.n_agents)
            obs, info = env.reset(seed=1)
            d, c = agent.act(obs, info["action_mask"], greedy=True)
            assert d.shape == (env.n_agents,) and c.shape == (env.n_agents, 2)
            assert np.all(c[:, 1] <= 17.0)


def test_controller_names_and_aliases():
    assert len(checkpoints.CONTROLLERS) == 9
    assert checkpoints.canonical_name("mahdrl-ddm-v4") == "mahdrl-ddm"
    assert checkpoints.checkpoint_path("mahdrl-ddm", 1).name == "final.pt"
    assert checkpoints.checkpoint_path("mahdrl-ddm", 1).parent.name == "hz5-mahdrl-ddm-v4-s1"
    with pytest.raises(ValueError):
        checkpoints.canonical_name("ppo")


def test_eleven_scenarios_and_ten_ablations():
    assert len(mahdrl.SCENARIOS) == 11
    assert len(mahdrl.ABLATIONS) == 10


def test_frozen_folders_refused_as_output(tmp_path):
    for p in evaluation.PROTECTED_OUTPUTS:
        with pytest.raises(PermissionError):
            evaluation.assert_writable_output(p)
        with pytest.raises(PermissionError):
            evaluation.assert_writable_output(p / "sub")
    assert evaluation.assert_writable_output(tmp_path / "new") == (tmp_path / "new").resolve()


def test_training_refuses_frozen_checkpoints():
    from wardrl.mahdrl import training
    with pytest.raises(PermissionError):
        training.train("dqn", 0, checkpoints.FINAL_CHECKPOINT_ROOT, episodes=1)


def test_public_modules_have_version_free_names():
    for mod in PUBLIC_MODULES:
        m = importlib.import_module(f"wardrl.mahdrl.{mod}")
        for name in getattr(m, "__all__", []):
            assert "V4" not in name and "v4" not in name, (mod, name)
    for name in mahdrl.__all__:
        assert "V4" not in name


def test_cli_commands_parse_and_run(capsys, tmp_path):
    from wardrl import cli
    assert cli.main(["train", "--dry-run"]) == 0
    assert cli.main(["compare"]) == 0
    assert cli.main(["report", "--out", str(tmp_path / "r")]) == 0
    assert (tmp_path / "r" / "RESULTS_REPORT.md").exists()
    out = capsys.readouterr().out
    assert "mahdrl-ddm" in out
