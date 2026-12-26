"""Unit & safety-invariant tests for safety-constrained Residual MAHDRL-DDM."""
from __future__ import annotations

import numpy as np
import torch

from wardrl.hospital.gym_env import HospitalGymEnv
from wardrl.hospital.residual_mahdrl import (
    ResidualMAHDRLDDMAgent,
    build_discrete_feasibility_mask,
)
from wardrl.hospital.rl_baselines import AgentConfig
from wardrl.hospital.settings import HospitalSettings

REF_DIR = "outputs/dqn-ddm-correction-20261224/trained-150ep-doubleq/mahdrl-ddm"
CFG_PATH = "configs/version2/hospital_v2_dual512.json"


def test_feasibility_mask_m78_excludes_null_codes_and_preserves_choices():
    settings = HospitalSettings.load(CFG_PATH)
    mask, fb_idx, safe_sets = build_discrete_feasibility_mask(settings, min_rssi_dbm=-78.0)
    w11_safe = safe_sets[-1]
    # Failing null codes MUST be excluded
    for bad in (10, 13, 15, 7, 8):
        assert bad not in w11_safe
    # Safe codes MUST retain multiple genuinely distinct choices (not collapsed to 1)
    assert len(w11_safe) >= 3
    assert 9 in w11_safe
    assert mask[-1].sum() == len(w11_safe) * 3
    assert fb_idx[-1] // 3 == 9


def test_residual_reference_is_frozen_and_fallback_accounts_in_replay():
    settings = HospitalSettings.load(CFG_PATH)
    env = HospitalGymEnv(settings, max_steps=10, action_mode="discrete", freshness=True, joint=True,
                         ris_switch_penalty=0.02, assoc_switch_penalty=0.02)
    mask, fb_idx, safe_sets = build_discrete_feasibility_mask(settings, min_rssi_dbm=-78.0)
    cfg = AgentConfig(n_agents=env.n_agents, obs_dim=env.agent_obs_dim, seed=0, device="cpu",
                      batch_size=4, target_tau=0.005, mixer_norm="softmax", lr=1e-4)
    agent = ResidualMAHDRLDDMAgent(cfg, REF_DIR, discrete_mask=mask, fallback_discrete=fb_idx)

    # All reference params must stay frozen
    ref_snapshot = {k: v.clone() for k, v in agent.reference.critic.state_dict().items()}
    for mod in agent.reference.modules().values():
        for p in mod.parameters():
            assert not p.requires_grad

    obs, _ = env.reset(seed=911)
    for _ in range(6):
        idx, cont, info = agent.act(obs, greedy=False, use_safety_mask=True)
        # Every executed action MUST satisfy the feasibility mask
        for i in range(env.n_agents):
            assert mask[i, idx[i]]
        # Continuous outputs must remain strictly within valid bounds
        assert np.all(cont[:, 0] >= 0.0) and np.all(cont[:, 0] <= 1.0)
        assert np.all(cont[:, 1] >= 0.75) and np.all(cont[:, 1] <= 1.6)
        next_obs, r, term, trunc, step_info = env.step(agent.ward_actions(env, idx, cont))
        assert step_info["max_tx_dbm"] <= 17.0
        agent.remember(obs, idx, cont, r, next_obs, term)
        metrics = agent.update()
        obs = next_obs
        if term or trunc:
            obs, _ = env.reset(seed=911)

    assert metrics is not None
    assert all(np.isfinite(v) for v in metrics.values())
    # Reference weights must remain bit-identical after gradient updates
    for k, v in agent.reference.critic.state_dict().items():
        assert torch.equal(v, ref_snapshot[k])
    # Replay must contain only feasible executed actions
    for item in agent.buffer.items:
        stored_idx = item[1]
        for i in range(env.n_agents):
            assert mask[i, stored_idx[i]]


def test_residual_zero_init_interventions_and_no_esp32_dependency():
    from pathlib import Path
    src = Path("wardrl/hospital/residual_mahdrl.py").read_text().lower()
    assert "esp32" not in src
    settings = HospitalSettings.load(CFG_PATH)
    mask, fb_idx, _ = build_discrete_feasibility_mask(settings, min_rssi_dbm=-78.0)
    env = HospitalGymEnv(settings, max_steps=3, action_mode="discrete")
    obs, _ = env.reset(seed=911)
    agent = ResidualMAHDRLDDMAgent(
        AgentConfig(n_agents=env.n_agents, obs_dim=env.agent_obs_dim, seed=0, device="cpu"),
        REF_DIR, discrete_mask=mask, fallback_discrete=fb_idx,
    )
    # Explicitly test safety layer catches an unsafe action (code 15 on W11)
    bad_idx = np.zeros(env.n_agents, dtype=np.int64)
    bad_idx[-1] = 15 * 3 + 1
    safe_idx, inter, fb = agent._apply_safety_layer(bad_idx, bad_idx)
    assert inter >= 1 and fb >= 1
    assert safe_idx[-1] == fb_idx[-1]
