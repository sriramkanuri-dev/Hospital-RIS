"""Proposed MAHDRL variant (DQN + DDPG + monotonic mixer, ``mahdrl-ddm``): smoke-scale checks."""
import numpy as np
import pytest
import torch

from wardrl.hospital.gym_env import ASSOCIATION_CHOICES, CAP_DBM, HospitalGymEnv
from wardrl.hospital.learning import HierarchicalPolicy
from wardrl.hospital.mahdrl_hybrid import (CONT_HIGH, CONT_LOW, CONTROLLER_ID, N_DISCRETE, MAHDRLDDMAgent,
                                           decode_discrete, smoke_train_ddm)
from wardrl.hospital.rl_baselines import AgentConfig


def _agent(**kw):
    return MAHDRLDDMAgent(AgentConfig(n_agents=2, obs_dim=5, batch_size=4, device="cpu", **kw))


def test_identity_is_distinct_from_hierarchical_ppo():
    assert CONTROLLER_ID == "mahdrl-ddm" and MAHDRLDDMAgent.kind == CONTROLLER_ID
    assert not isinstance(_agent(), HierarchicalPolicy)
    import wardrl.hospital.mahdrl_hybrid as module
    assert "not an exact reproduction" in module.__doc__


def test_bounded_hybrid_actions_and_decentralised_execution():
    agent = _agent(noise_std=5.)
    obs = np.random.default_rng(0).normal(size=(2, 5)).astype(np.float32)
    for greedy in (False, True):
        index, cont = agent.act(obs, greedy=greedy)
        assert index.shape == (2,) and ((0 <= index) & (index < N_DISCRETE)).all()
        assert (cont >= np.float32(CONT_LOW)).all() and (cont <= np.float32(CONT_HIGH)).all()
    first = agent.act(obs, greedy=True)
    changed = obs.copy(); changed[1] += 50.
    second = agent.act(changed, greedy=True)
    assert first[0][0] == second[0][0] and np.array_equal(first[1][0], second[1][0])
    code, association = decode_discrete(N_DISCRETE - 1)
    assert code == 16 and association == len(ASSOCIATION_CHOICES) - 1


def test_finite_learning_updates_and_actor_does_not_touch_critic_grads():
    agent = _agent(lr=1e-2)
    obs = np.ones((2, 5), np.float32)
    for _ in range(8):
        index, cont = agent.act(obs)
        agent.remember(obs, index, cont, 1., obs, 1.)
    losses = [agent.update() for _ in range(50)]
    assert all(np.isfinite(loss).all() for loss in losses)
    assert losses[-1][0] < losses[0][0]
    assert all(p.grad is None or not p.grad.abs().sum() for p in agent.critic.parameters())


def test_checkpoint_recovery_and_deterministic_evaluation(tmp_path):
    agent = _agent(seed=4)
    obs = np.ones((2, 5), np.float32)
    for _ in range(6):
        agent.remember(obs, *agent.act(obs), .5, obs, 0.)
    agent.update()
    agent.save(tmp_path / "ddm.pt")
    restored = _agent(seed=77).load(tmp_path / "ddm.pt")
    a, b = agent.act(obs, greedy=True), restored.act(obs, greedy=True)
    assert np.array_equal(a[0], b[0]) and np.array_equal(a[1], b[1]) and restored.updates == 1


def test_smoke_training_on_python_env_is_reproducible_and_respects_cap():
    runs = [smoke_train_ddm(HospitalGymEnv(max_steps=8), steps=12, seed=6, device="cpu") for _ in range(2)]
    (agent, losses, rewards), (_, losses2, rewards2) = runs
    assert agent.updates == 5 and np.allclose(rewards, rewards2) and np.allclose(np.ravel(losses), np.ravel(losses2))
    env = HospitalGymEnv(max_steps=2)
    obs, _ = env.reset(seed=0)
    actions = agent.ward_actions(env, *agent.act(obs, greedy=True))
    for ward_id, item in actions.items():
        assert 0 <= item.code < env.code_counts[env.ward_ids.index(ward_id)]
        assert item.association_mode in ASSOCIATION_CHOICES
    *_, info = env.step(actions)
    assert info["max_tx_dbm"] <= CAP_DBM
