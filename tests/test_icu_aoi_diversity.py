"""Failure-first regression tests for ICU dual-gateway reception diversity (Issue 01)."""
from __future__ import annotations

from pathlib import Path
import numpy as np
import torch

from wardrl.version4 import HospitalV4Env, MAHDRLDDMV4Agent

CFG_5CH = Path(__file__).resolve().parents[1] / "configs/version4/hospital_v4_5charger.json"
CKPT_S1 = Path(__file__).resolve().parents[1] / "outputs/mahdrl-5hz-final-20261225/trained/hz5-mahdrl-ddm-v4-s1/final.pt"


def test_p105_dual_gateway_diversity_prevents_single_gw_lock_violation():
    """Reproduces exact historical violation (train_seed=1, eval_seed=99922, step=19, P105)
    where primary GW had SINR=6.19 dB while warm-standby backup GW had SINR=+35.84 dB.
    """
    env = HospitalV4Env(config_path=CFG_5CH, scenario="combined_worst_case", episode_duration_s=30.0)
    agent = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=1, energy_projection=True, use_lagrangian=True)
    agent.load_state_dict(torch.load(CKPT_S1, map_location="cpu", weights_only=False))
    obs, info = env.reset(seed=99922)
    agent.prev_duty[:] = 0.85
    mask = info["action_mask"]
    p105_aoi_step19 = 0.0
    for step_idx in range(25):
        d, c = agent.act(obs, mask, greedy=True)
        obs, _r, _t, _tr, info = env.step(d, c)
        mask = info["action_mask"]
        if step_idx == 19:
            p105_aoi_step19 = float(env.last_aoi_s[104])
    assert p105_aoi_step19 <= 0.50, f"P105 AoI violated 500 ms ({p105_aoi_step19:.3f} s) despite healthy backup GW!"
