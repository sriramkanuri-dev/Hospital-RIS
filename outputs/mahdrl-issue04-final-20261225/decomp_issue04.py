"""Exact reward-component decomposition: MAHDRL vs DQN vs Fixed vs DDPG on 100401-100430."""
from __future__ import annotations

import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wardrl.version4 import DDPGAgentV4, DQNAgentV4, FixedBestController, HospitalV4Env, MAHDRLDDMV4Agent

CFG = ROOT / "configs/version4/hospital_v4_5charger.json"
CK = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"
SEEDS = list(range(100401, 100431))


def run_one(args: tuple[str, int]) -> dict:
    kind, ts = args
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG, scenario="combined_worst_case", episode_duration_s=30.0)
    if kind == "fixed":
        a = FixedBestController(env.n_agents)
    elif kind == "dqn":
        a = DQNAgentV4(env.agent_obs_dim, env.n_agents, seed=ts)
        a.load_state_dict(torch.load(CK / f"hz5-dqn-s{ts}/final.pt", map_location="cpu", weights_only=False))
    elif kind == "ddpg":
        a = DDPGAgentV4(env.agent_obs_dim, env.n_agents, seed=ts)
        a.load_state_dict(torch.load(CK / f"hz5-ddpg-s{ts}/final.pt", map_location="cpu", weights_only=False))
    else:
        a = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=ts, energy_projection=True, use_lagrangian=True)
        a.load_state_dict(torch.load(CK / f"hz5-mahdrl-ddm-v4-s{ts}/final.pt", map_location="cpu", weights_only=False))
    parts = {k: 0.0 for k in ("aoi", "viol", "ho", "ris", "energy", "tx")}
    tot_r = 0.0; viols = 0; pdrs = []; neuts = []; hos = []; riss = []
    for es in SEEDS:
        obs, info = env.reset(seed=es)
        if hasattr(a, "prev_duty"): a.prev_duty[:] = 0.85
        mask = info["action_mask"]; done = False
        while not done:
            d, c = a.act(obs, mask, greedy=True)
            pr, pg = env.last_ris_codes.copy(), env.last_gw_modes.copy()
            obs, r, t, tr, info = env.step(d, c)
            mask = info["action_mask"]; tot_r += r
            icu_sl = slice(env.icu_ward * env.beds, (env.icu_ward + 1) * env.beds)
            icu_aoi = env.last_aoi_s[icu_sl]
            parts["aoi"] += 0.5 * float(np.mean(env.last_aoi_s)) + 1.5 * float(np.mean(icu_aoi))
            parts["viol"] += 2.0 * int(np.sum(icu_aoi > env.icu_aoi_limit_s))
            parts["ho"] += 0.08 * float(np.sum(env.last_gw_modes != pg))
            parts["ris"] += 0.02 * float(np.sum(env.last_ris_codes != pr))
            parts["energy"] += 0.35 * float(np.mean(np.maximum(0.0, env.last_cons_uw - env.last_harv_uw) / 500.0))
            parts["tx"] += 0.02 * float(np.mean((env.last_tx_dbm + 8.0) / 12.0))
            done = t or tr
        sm = env.episode_summary()
        viols += sm["icu_violations"]; pdrs.append(sm["icu_pdr"]); neuts.append(sm["all_neutral_count"])
        hos.append(sm["total_gw_handovers"]); riss.append(sm["total_ris_switches"])
    n = len(SEEDS)
    dp = (-tot_r - sum(parts.values())) / n
    return {"kind": kind, "ts": ts, "ret": tot_r / n, "drop": dp, **{k: v / n for k, v in parts.items()},
            "viol": viols, "pdr": float(np.mean(pdrs)), "neut": float(np.mean(neuts)),
            "ho": float(np.mean(hos)), "ris": float(np.mean(riss))}


if __name__ == "__main__":
    tasks = [("fixed", 0)] + [(k, s) for k in ("dqn", "ddpg", "mahdrl") for s in (0, 1, 2)]
    with mp.get_context("spawn").Pool(10) as pool:
        rows = list(pool.imap_unordered(run_one, tasks))
    rows.sort(key=lambda r: (r["kind"], r["ts"]))
    for k in ("fixed", "dqn", "ddpg", "mahdrl"):
        sub = [r for r in rows if r["kind"] == k]
        print(f"=== {k:6s} ret={np.mean([r['ret'] for r in sub]):7.3f} viol={sum(r['viol'] for r in sub)} pdr={np.mean([r['pdr'] for r in sub]):.5f} neut={np.mean([r['neut'] for r in sub]):.2f} ho={np.mean([r['ho'] for r in sub]):.1f} ris={np.mean([r['ris'] for r in sub]):.1f} ===")
        print("  parts:", {p: round(float(np.mean([r[p] for r in sub])), 3) for p in ("aoi", "viol", "drop", "ho", "ris", "energy", "tx")})
