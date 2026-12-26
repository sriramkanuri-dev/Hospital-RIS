"""Quick dev check testing normal-ward fade-margin floor on 100701-100730 (30 s).
Does NOT touch ICU TX safeguard or wardrl/version4/mahdrl_ddm_v4.py yet.
"""
from __future__ import annotations

import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wardrl.version4 import DQNAgentV4, HospitalV4Env, MAHDRLDDMV4Agent

CFG = ROOT / "configs/version4/hospital_v4_5charger.json"
CK = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"
SEEDS = list(range(100701, 100731))


def eval_mode(args: tuple[str, int]) -> dict:
    mode, ts = args
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG, scenario="combined_worst_case", episode_duration_s=30.0)
    if mode == "dqn":
        a = DQNAgentV4(env.agent_obs_dim, env.n_agents, seed=ts)
        a.load_state_dict(torch.load(CK / f"hz5-dqn-s{ts}/final.pt", map_location="cpu", weights_only=False))
    else:
        a = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=ts, energy_projection=True, use_lagrangian=True)
        a.load_state_dict(torch.load(CK / f"hz5-mahdrl-ddm-v4-s{ts}/final.pt", map_location="cpu", weights_only=False))
    rets, viols, pdrs, neuts, hos, riss = [], 0, [], [], [], []
    tx_n_list = []
    for es in SEEDS:
        obs, info = env.reset(seed=es)
        if hasattr(a, "prev_duty"): a.prev_duty[:] = 0.85
        mask = info["action_mask"]; tr = 0.0; done = False
        while not done:
            d, c = a.act(obs, mask, greedy=True)
            if mode != "dqn" and mode != "baseline":
                for w in range(a.n_agents):
                    is_icu = float(obs[w, 14]) > 0.5
                    if not is_icu:
                        sinr_min_db = float(obs[w, 8]) * 30.0
                        if mode == "norm_floor_20":
                            if sinr_min_db < 20.0:
                                c[w, 1] = np.float32(max(float(c[w, 1]), 0.0))
                        elif mode == "norm_floor_24":
                            if sinr_min_db < 24.0:
                                c[w, 1] = np.float32(max(float(c[w, 1]), 0.0))
                        elif mode == "norm_floor_0":
                            c[w, 1] = np.float32(max(float(c[w, 1]), 0.0))
                        elif mode == "norm_floor_0_d09":
                            c[w, 1] = np.float32(max(float(c[w, 1]), 0.0))
                            c[w, 0] = np.float32(0.90)
                        elif mode == "norm_floor_20_d09":
                            if sinr_min_db < 20.0:
                                c[w, 1] = np.float32(max(float(c[w, 1]), 0.0))
                            c[w, 0] = np.float32(0.90)
            tx_n_list.append(float(np.mean(c[:env.icu_ward, 1])))
            obs, r, t, tc, info = env.step(d, c)
            mask = info["action_mask"]; tr += r; done = t or tc
        s = env.episode_summary()
        rets.append(tr); viols += s["icu_violations"]; pdrs.append(s["icu_pdr"])
        neuts.append(s["all_neutral_count"]); hos.append(s["total_gw_handovers"]); riss.append(s["total_ris_switches"])
    return {"mode": mode, "ts": ts, "ret": float(np.mean(rets)), "viol": viols, "pdr": float(np.mean(pdrs)),
            "neut": float(np.mean(neuts)), "minN": int(np.min(neuts)), "ho": float(np.mean(hos)),
            "ris": float(np.mean(riss)), "tx_n": float(np.mean(tx_n_list))}


if __name__ == "__main__":
    modes = ["dqn", "baseline", "norm_floor_20", "norm_floor_24", "norm_floor_0", "norm_floor_20_d09", "norm_floor_0_d09"]
    tasks = [(m, ts) for m in modes for ts in (0, 1, 2)]
    with mp.get_context("spawn").Pool(12) as pool:
        rows = list(pool.imap_unordered(eval_mode, tasks))
    print(f"{'mode':18s} {'ret':>8s} {'vs_dqn':>7s} {'viol':>4s} {'pdr':>8s} {'neut':>6s} {'minN':>4s} {'ho':>5s} {'ris':>5s} {'tx_n':>6s}")
    dqn_ret = float(np.mean([r["ret"] for r in rows if r["mode"] == "dqn"]))
    for m in modes:
        sub = [r for r in rows if r["mode"] == m]
        ret = float(np.mean([r["ret"] for r in sub]))
        print(f"{m:18s} {ret:8.4f} {ret-dqn_ret:+7.4f} {sum(r['viol'] for r in sub):4d} {np.mean([r['pdr'] for r in sub]):8.5f} {np.mean([r['neut'] for r in sub]):6.2f} {min(r['minN'] for r in sub):4d} {np.mean([r['ho'] for r in sub]):5.1f} {np.mean([r['ris'] for r in sub]):5.1f} {np.mean([r['tx_n'] for r in sub]):+6.2f}")
