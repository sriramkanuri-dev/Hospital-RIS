"""Regression tests for opt-in RIS phase-switch penalty in HospitalGymEnv."""
from __future__ import annotations

import numpy as np

from wardrl.hospital.gym_env import HospitalGymEnv


def test_ris_switch_penalty_default_zero_preserves_reward():
    env0 = HospitalGymEnv(max_steps=5, action_mode="discrete", ris_switch_penalty=0.0)
    envp = HospitalGymEnv(max_steps=5, action_mode="discrete", ris_switch_penalty=0.05)
    env0.reset(seed=7)
    envp.reset(seed=7)
    a_hold = np.zeros((env0.n_agents, 4), dtype=np.int64)
    _, r0, _, _, i0 = env0.step(a_hold)
    _, rp, _, _, ip = envp.step(a_hold)
    # First step has no prior RIS code, so zero switches and identical reward.
    assert i0["ris_switches"] == 0 and ip["ris_switches"] == 0
    assert np.isclose(r0, rp)

    # Second step flips every ward's RIS code from 0 -> 1.
    a_flip = a_hold.copy()
    a_flip[:, 0] = 1
    _, r0b, _, _, i0b = env0.step(a_flip)
    _, rpb, _, _, ipb = envp.step(a_flip)
    assert i0b["ris_switches"] == env0.n_agents
    assert ipb["ris_switches"] == envp.n_agents
    assert np.isclose(r0b - rpb, 0.05 * env0.n_agents, atol=1e-9)


def test_assoc_switch_penalty_default_zero_preserves_reward():
    env0 = HospitalGymEnv(max_steps=5, action_mode="discrete", assoc_switch_penalty=0.0)
    envp = HospitalGymEnv(max_steps=5, action_mode="discrete", assoc_switch_penalty=0.03)
    env0.reset(seed=7)
    envp.reset(seed=7)
    a_hold = np.zeros((env0.n_agents, 4), dtype=np.int64)
    _, r0, _, _, i0 = env0.step(a_hold)
    _, rp, _, _, ip = envp.step(a_hold)
    assert i0["assoc_switches"] == 0 and ip["assoc_switches"] == 0
    assert np.isclose(r0, rp)

    # Second step flips every ward's association mode from 0 -> 1.
    a_flip = a_hold.copy()
    a_flip[:, 3] = 1
    _, r0b, _, _, i0b = env0.step(a_flip)
    _, rpb, _, _, ipb = envp.step(a_flip)
    assert i0b["assoc_switches"] == env0.n_agents
    assert ipb["assoc_switches"] == envp.n_agents
    assert np.isclose(r0b - rpb, 0.03 * env0.n_agents, atol=1e-9)
