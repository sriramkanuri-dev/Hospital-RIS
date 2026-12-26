"""Gymnasium environment and DQN / DDPG / QMIX baseline regression tests (smoke scale)."""
import math

import numpy as np
import pytest
import torch
from gymnasium.utils.env_checker import check_env

from wardrl.hospital.gym_env import (ASSOCIATION_CHOICES, CAP_DBM, CHARGING_CHOICES, SAMPLING_CHOICES,
                                     HospitalGymEnv, ward_action)
from wardrl.hospital.rl_baselines import (N_WARD_ACTIONS, AgentConfig, DDPGAgent, DQNAgent, QMIXAgent,
                                          QMixer, decode_ward_action, encode_ward_action, resolve_device,
                                          smoke_train)


def _rollout(env, seed, actions):
    obs, _ = env.reset(seed=seed)
    out = [obs]
    for action in actions:
        obs, reward, *_ = env.step(action)
        out += [obs, np.float32(reward)]
    return out


# ----- Gymnasium environment -----
def test_gymnasium_api_checker_passes():
    check_env(HospitalGymEnv(max_steps=5), skip_render_check=True)
    check_env(HospitalGymEnv(max_steps=5, action_mode="continuous"), skip_render_check=True)


def test_deterministic_seeding_and_seed_sensitivity():
    env = HospitalGymEnv(max_steps=10)
    env.action_space.seed(4)
    actions = [env.action_space.sample() for _ in range(4)]
    a, b = _rollout(env, 7, actions), _rollout(HospitalGymEnv(max_steps=10), 7, actions)
    assert all(np.array_equal(x, y) for x, y in zip(a, b))
    c = _rollout(HospitalGymEnv(max_steps=10), 8, actions)
    assert not all(np.array_equal(x, y) for x, y in zip(a, c))


def test_observation_bounds_finite_reward_truncation_and_no_termination():
    env = HospitalGymEnv(max_steps=3)
    obs, info = env.reset(seed=1)
    assert env.observation_space.contains(obs) and info["time_s"] == 0.
    for step in range(3):
        obs, reward, terminated, truncated, info = env.step(env.action_space.sample())
        assert env.observation_space.contains(obs) and math.isfinite(reward)
        assert not terminated and truncated == (step == 2)
    assert info["steps"] == 3 and info["time_s"] > 0


def test_invalid_actions_are_rejected_and_reset_is_required():
    env = HospitalGymEnv(max_steps=3)
    with pytest.raises(RuntimeError):
        env.step(env.action_space.sample())
    env.reset(seed=0)
    with pytest.raises(ValueError):
        env.step(np.zeros((env.n_agents + 1, 4), np.int64))
    bad = env.action_space.sample(); bad[0, 1] = 3
    with pytest.raises(ValueError):
        env.step(bad)


def test_ward_action_contract_matches_policy_and_ns3_controller():
    action = ward_action(20, 2, 0, 1, code_count=17)
    assert action.code == 3 and 0 <= action.code < 17
    assert action.charging_fraction == CHARGING_CHOICES[2] and action.sampling_scale == SAMPLING_CHOICES[0]
    # persistent_hospital.HospitalController executes these association modes.
    assert action.association_mode in {"balanced", "sinr", "sticky"} == set(ASSOCIATION_CHOICES)
    env = HospitalGymEnv(max_steps=2, action_mode="continuous")
    env.reset(seed=0)
    clipped = env.actions_from(np.array([[5., 9.], [-1., 0.]], np.float32))
    for item in clipped.values():
        assert 0. <= item.charging_fraction <= 1. and .75 <= item.sampling_scale <= 1.6


def test_transmit_power_cap_is_not_an_action_and_holds():
    env = HospitalGymEnv(max_steps=2)
    env.reset(seed=0)
    *_, info = env.step(env.action_space.sample())
    assert info["max_tx_dbm"] <= CAP_DBM
    assert env.action_space.shape[-1] == 4       # code, charger, sampling, association only


# ----- shared helpers -----
def test_composite_action_round_trip():
    for index in (0, 1, 158, N_WARD_ACTIONS - 1):
        assert encode_ward_action(decode_ward_action(index)) == index


def test_device_resolution():
    assert resolve_device("cpu").type == "cpu"
    assert resolve_device("auto").type == ("cuda" if torch.cuda.is_available() else "cpu")


def _config(**kw):
    return AgentConfig(n_agents=2, obs_dim=5, batch_size=4, device="cpu", **kw)


# ----- DQN -----
def test_dqn_epsilon_greedy_target_network_and_learning_update():
    agent = DQNAgent(_config(epsilon_decay_steps=10, target_update=3, lr=1e-2))
    obs = np.ones((2, 5), np.float32)
    assert agent.epsilon == 1.
    for _ in range(10):
        vector, index = agent.act(obs)
        assert vector.shape == (2, 4) and (index < N_WARD_ACTIONS).all()
    assert agent.epsilon == pytest.approx(.05)
    greedy = agent.act(obs, greedy=True)[1]
    assert np.array_equal(greedy, agent.act(obs, greedy=True)[1])
    for _ in range(8):
        agent.remember(obs, np.array([5, 9]), 1., obs, 1.)
    losses = [agent.update() for _ in range(60)]
    assert losses[-1] < losses[0]
    q = agent.q(torch.ones(2, 5))
    assert q[0, 5].item() == pytest.approx(1., abs=.15) and q[1, 9].item() == pytest.approx(1., abs=.15)
    assert agent.updates == 60
    for a, b in zip(agent.q.parameters(), agent.target.parameters()):
        assert torch.equal(a, b)                 # 60 is a multiple of target_update=3


# ----- DDPG -----
def test_ddpg_bounds_soft_targets_and_critic_learning():
    agent = DDPGAgent(_config(noise_std=5., tau=.5, lr=1e-2))
    obs = np.ones((2, 5), np.float32)
    for greedy in (False, True):
        action = agent.act(obs, greedy=greedy)
        assert action.shape == (2, 2) and (action >= np.float32([0., .75])).all() and (action <= np.float32([1., 1.6])).all()
    before = [p.clone() for p in agent.target_actor.parameters()]
    for _ in range(8):
        agent.remember(obs, agent.act(obs), 1., obs, 1.)
    losses = [agent.update()[0] for _ in range(60)]
    assert losses[-1] < losses[0]
    assert any(not torch.equal(a, b) for a, b in zip(before, agent.target_actor.parameters()))


# ----- QMIX -----
def test_qmix_mixer_is_monotonic_in_every_agent_q():
    torch.manual_seed(0)
    mixer = QMixer(3, 7)
    q = torch.randn(16, 3, requires_grad=True)
    total = mixer(q, torch.randn(16, 7)).sum()
    (grad,) = torch.autograd.grad(total, q)
    assert (grad >= 0).all()


def test_qmix_decentralised_execution_and_centralised_update():
    agent = QMIXAgent(_config(lr=1e-2))
    obs = np.random.default_rng(0).normal(size=(2, 5)).astype(np.float32)
    first = agent.act(obs, greedy=True)[1][0]
    changed = obs.copy(); changed[1] += 100.
    assert agent.act(changed, greedy=True)[1][0] == first   # agent 0 uses only its own observation
    for _ in range(8):
        agent.remember(obs, np.array([1, 2]), 1., obs, 1.)
    losses = [agent.update() for _ in range(60)]
    assert losses[-1] < losses[0]


# ----- checkpointing and smoke training -----
@pytest.mark.parametrize("cls", [DQNAgent, QMIXAgent, DDPGAgent])
def test_checkpoint_save_load_reproduces_outputs(cls, tmp_path):
    agent = cls(_config(seed=3))
    obs = np.ones((2, 5), np.float32)
    for _ in range(6):
        if cls is DDPGAgent:
            agent.remember(obs, agent.act(obs), .5, obs, 0.)
        else:
            agent.remember(obs, agent.act(obs)[1], .5, obs, 0.)
    agent.update()
    path = tmp_path / f"{agent.kind}.pt"
    agent.save(path)
    restored = cls(_config(seed=99)).load(path)
    a = agent.act(obs, greedy=True); b = restored.act(obs, greedy=True)
    a, b = (a[1], b[1]) if isinstance(a, tuple) else (a, b)
    assert np.array_equal(a, b) and restored.updates == agent.updates
    other = DQNAgent if cls is not DQNAgent else DDPGAgent
    with pytest.raises((ValueError, KeyError)):
        other(_config()).load(path)


@pytest.mark.parametrize("kind", ["dqn", "qmix", "ddpg"])
def test_smoke_training_is_reproducible(kind):
    mode = "continuous" if kind == "ddpg" else "discrete"
    runs = [smoke_train(kind, HospitalGymEnv(max_steps=8, action_mode=mode), steps=12, seed=5, device="cpu")
            for _ in range(2)]
    (agent, losses, rewards), (_, losses2, rewards2) = runs
    assert agent.updates == 12 - 8 + 1 and losses and np.allclose(rewards, rewards2)
    assert np.allclose(np.ravel(losses), np.ravel(losses2))


# ----- MAHDRL integration with the existing checkpoint -----
CHECKPOINT = "outputs/guided-experiments-10000/icu-110-candidate/best.pt"


@pytest.mark.skipif(not __import__("pathlib").Path(CHECKPOINT).is_file(), reason="preserved checkpoint absent")
def test_existing_mahdrl_checkpoint_drives_gym_env_with_compatible_actions():
    import hashlib
    from wardrl.hospital.gym_env import load_mahdrl, mahdrl_actions
    digest = hashlib.sha256(open(CHECKPOINT, "rb").read()).hexdigest()
    model = load_mahdrl(CHECKPOINT)
    assert model.joint_control and model.compatible_actions
    env = HospitalGymEnv(max_steps=3)
    env.reset(seed=11)
    first = mahdrl_actions(model, env)
    assert mahdrl_actions(model, env) == first                 # greedy hierarchical decision is deterministic
    for _ in range(3):
        actions = mahdrl_actions(model, env)
        for ward_id, item in actions.items():
            ward = next(w for w in env.simulation.topology.wards if w.id == ward_id)
            assert 0 <= item.code < len(env.simulation.radios[ward_id].codebook)
            assert item.association_mode in ASSOCIATION_CHOICES
            assert item.sampling_scale in SAMPLING_CHOICES and item.charging_fraction in CHARGING_CHOICES
            assert item.rate_fraction == 1. and item.patient_weights == {} and item.max_packets == 1.
            assert item.ap_limit == len(ward.access_points)
        *_, info = env.step(actions)
        assert info["max_tx_dbm"] <= CAP_DBM
    assert hashlib.sha256(open(CHECKPOINT, "rb").read()).hexdigest() == digest  # checkpoint untouched
