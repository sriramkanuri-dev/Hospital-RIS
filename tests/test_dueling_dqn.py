"""Unit tests for Double Dueling DQN with Prioritized Experience Replay."""
from __future__ import annotations

import numpy as np

from wardrl.hospital.dueling_dqn import DoubleDuelingPERDQNAgent
from wardrl.hospital.gym_env import HospitalGymEnv
from wardrl.hospital.residual_mahdrl import build_discrete_feasibility_mask
from wardrl.hospital.rl_baselines import AgentConfig, N_WARD_ACTIONS, decode_ward_action
from wardrl.hospital.settings import HospitalSettings

CFG_PATH = "configs/version2/hospital_v2_dual512.json"


def test_dueling_per_dqn_respects_mask_and_updates_finite():
    settings = HospitalSettings.load(CFG_PATH)
    _, _, safe_sets = build_discrete_feasibility_mask(settings, min_rssi_dbm=-78.0)
    mask = np.zeros((len(safe_sets), N_WARD_ACTIONS), dtype=bool)
    for i, safe in enumerate(safe_sets):
        for a in range(N_WARD_ACTIONS):
            if decode_ward_action(a)[0] in safe:
                mask[i, a] = True

    env = HospitalGymEnv(settings, max_steps=10, action_mode="discrete", freshness=True, joint=True,
                         ris_switch_penalty=0.02, assoc_switch_penalty=0.02)
    agent = DoubleDuelingPERDQNAgent(
        AgentConfig(n_agents=env.n_agents, obs_dim=env.agent_obs_dim, seed=0, device="cpu",
                    batch_size=4, target_tau=0.005, lr=1e-4),
        action_mask=mask, use_per=True,
    )
    obs, _ = env.reset(seed=911)
    metrics = None
    for _ in range(8):
        vec, idx = agent.act(obs, greedy=False)
        for i in range(env.n_agents):
            assert mask[i, idx[i]]
        next_obs, r, term, trunc, _ = env.step(vec)
        agent.remember(obs, idx, r, next_obs, term)
        m = agent.update()
        if m is not None:
            metrics = m
        obs = next_obs
        if term or trunc:
            obs, _ = env.reset(seed=911)

    assert metrics is not None
    assert all(np.isfinite(v) for v in metrics.values())
    assert 0.0 < metrics["is_weight_mean"] <= 1.0
