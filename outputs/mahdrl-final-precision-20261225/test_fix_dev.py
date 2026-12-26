"""Quick dev check of minimal causal TX guard & energy-aware projection on 100601-100630
(including the exact P107 300s violation run: ts=1, es=100616).
Does NOT touch source code or frozen Issue 04 artifacts.
"""
from __future__ import annotations

import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wardrl.version4 import HospitalV4Env, MAHDRLDDMV4Agent
from wardrl.version4.env_v4 import N_GW_MODES, N_RIS_CODES

CFG = ROOT / "configs/version4/hospital_v4_5charger.json"
CK = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"
SEEDS = list(range(100601, 100631))


def act_variant(agent: MAHDRLDDMV4Agent, obs: np.ndarray, mask: np.ndarray, mode: str):
    """Same exact trained DQN/DDPG/QMIX networks; only tests minimal causal TX/duty guard."""
    d, c = agent.act(obs, mask, greedy=True)
    if mode == "baseline":
        return d, c
    for w in range(agent.n_agents):
        is_icu = float(obs[w, 14]) > 0.5
        sinr_min_db = float(obs[w, 8]) * 30.0
        pri_up = float(obs[w, 11]) > 0.5
        if mode in ("icu_floor_0", "combined_a"):
            # Causal ICU fade-margin floor: never drop to -8 dBm during single-GW outage or <20 dB SINR
            if is_icu and sinr_min_db >= 10.0 and ((not pri_up) or sinr_min_db < 20.0):
                c[w, 1] = np.float32(max(float(c[w, 1]), 0.0))
        if mode in ("norm_cap_0", "combined_a"):
            # Cap unnecessary positive TX on normal wards when link is healthy (>=18 dB)
            if (not is_icu) and sinr_min_db >= 18.0:
                c[w, 1] = np.float32(min(float(c[w, 1]), 0.0))
        if mode == "combined_b":
            if is_icu and sinr_min_db >= 10.0 and ((not pri_up) or sinr_min_db < 20.0):
                c[w, 1] = np.float32(max(float(c[w, 1]), 0.0))
            if (not is_icu):
                # Allow adaptive TX in [-8, 0] dBm on normal wards (never >0 unless <12 dB)
                if sinr_min_db < 12.0:
                    c[w, 1] = np.float32(max(float(c[w, 1]), 0.0))
                else:
                    c[w, 1] = np.float32(min(float(c[w, 1]), 0.0))
        if mode == "combined_c":
            # Same as combined_b + cap normal-ward duty >= 0.85 only when obs_cons >= 0.85*obs_harv
            if is_icu and sinr_min_db >= 10.0 and ((not pri_up) or sinr_min_db < 20.0):
                c[w, 1] = np.float32(max(float(c[w, 1]), 0.0))
            if (not is_icu):
                if sinr_min_db < 12.0:
                    c[w, 1] = np.float32(max(float(c[w, 1]), 0.0))
                else:
                    c[w, 1] = np.float32(min(float(c[w, 1]), 0.0))
            # Reduce normal-ward unnecessary duty penalty (obs[w,4]=harv/500, obs[w,5]=cons/500)
            harv_uw = max(0.0, float(obs[w, 4]) * 500.0)
            cons_uw = max(0.0, float(obs[w, 5]) * 500.0)
            if cons_uw > 0.0 and harv_uw < cons_uw:
                c[w, 0] = np.float32(float(agent.high[0]))
    return d, c


def eval_mode(args: tuple[str, int]) -> dict:
    mode, ts = args
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG, scenario="combined_worst_case", episode_duration_s=30.0)
    a = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=ts, energy_projection=True, use_lagrangian=True)
    a.load_state_dict(torch.load(CK / f"hz5-mahdrl-ddm-v4-s{ts}/final.pt", map_location="cpu", weights_only=False))
    rets, viols, pdrs, neuts, hos, riss = [], 0, [], [], [], []
    for es in SEEDS:
        obs, info = env.reset(seed=es)
        a.prev_duty[:] = 0.85
        mask = info["action_mask"]; tr = 0.0; done = False
        while not done:
            d, c = act_variant(a, obs, mask, mode)
            obs, r, t, tc, info = env.step(d, c)
            mask = info["action_mask"]; tr += r; done = t or tc
        s = env.episode_summary()
        rets.append(tr); viols += s["icu_violations"]; pdrs.append(s["icu_pdr"])
        neuts.append(s["all_neutral_count"]); hos.append(s["total_gw_handovers"]); riss.append(s["total_ris_switches"])
    # Check exact P107 300s violation run if ts == 1
    p107_viol = None
    if ts == 1:
        env3 = HospitalV4Env(config_path=CFG, scenario="combined_worst_case", episode_duration_s=300.0)
        obs, info = env3.reset(seed=100616)
        a.prev_duty[:] = 0.85
        mask = info["action_mask"]; done = False
        while not done:
            d, c = act_variant(a, obs, mask, mode)
            obs, r, t, tc, info = env3.step(d, c)
            mask = info["action_mask"]; done = t or tc
        p107_viol = env3.episode_summary()["icu_violations"]
    return {"mode": mode, "ts": ts, "ret": float(np.mean(rets)), "viol": viols, "pdr": float(np.mean(pdrs)),
            "neut": float(np.mean(neuts)), "min_neut": int(np.min(neuts)), "ho": float(np.mean(hos)),
            "ris": float(np.mean(riss)), "p107_300s_viol": p107_viol}


if __name__ == "__main__":
    modes = ["baseline", "icu_floor_0", "norm_cap_0", "combined_a", "combined_b", "combined_c"]
    tasks = [(m, ts) for m in modes for ts in (0, 1, 2)]
    with mp.get_context("spawn").Pool(12) as pool:
        rows = list(pool.imap_unordered(eval_mode, tasks))
    print(f"{'mode':14s} {'ret':>8s} {'viol30':>6s} {'pdr30':>8s} {'neut':>6s} {'minN':>4s} {'ho':>5s} {'ris':>5s} {'p107_300s':>9s}")
    for m in modes:
        sub = [r for r in rows if r["mode"] == m]
        p107 = [r["p107_300s_viol"] for r in sub if r["p107_300s_viol"] is not None][0]
        print(f"{m:14s} {np.mean([r['ret'] for r in sub]):8.4f} {sum(r['viol'] for r in sub):6d} {np.mean([r['pdr'] for r in sub]):8.5f} {np.mean([r['neut'] for r in sub]):6.2f} {min(r['min_neut'] for r in sub):4d} {np.mean([r['ho'] for r in sub]):5.1f} {np.mean([r['ris'] for r in sub]):5.1f} {p107:9d}")
