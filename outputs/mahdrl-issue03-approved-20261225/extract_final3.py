"""Extract exact 3 remaining 300s deficits of MAHDRL-DDM-V4 on 100401-100430."""
from __future__ import annotations

import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wardrl.version4 import HospitalV4Env, MAHDRLDDMV4Agent

CFG = ROOT / "configs/version4/hospital_v4_5charger.json"
CK = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"
DUR = 300.0
SEEDS = list(range(100401, 100431))


def check(args: tuple[int, int]) -> list[dict]:
    ts, es = args
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG, scenario="combined_worst_case", episode_duration_s=DUR)
    a = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=ts, energy_projection=True, use_lagrangian=True)
    a.load_state_dict(torch.load(CK / f"hz5-mahdrl-ddm-v4-s{ts}/final.pt", map_location="cpu", weights_only=False))
    obs, info = env.reset(seed=es)
    a.prev_duty[:] = 0.85
    mask = info["action_mask"]; done = False
    icu_d, icu_tx = [], []
    while not done:
        d, c = a.act(obs, mask, greedy=True)
        obs, _r, t, tr, info = env.step(d, c)
        icu_d.append(float(env.last_duty[env.icu_ward]))
        icu_tx.append(float(env.last_tx_dbm[env.icu_ward]))
        mask = info["action_mask"]; done = t or tr
    harv = (env.ledger.stored_j + env.ledger.overflow_discarded_j) / DUR * 1e6
    cons = env.ledger.total_demand_j() / DUR * 1e6
    rows = []
    for pid in np.where(harv < cons)[0]:
        rows.append({
            "ts": ts, "es": es, "pid": f"P{pid+1:03d}",
            "harv_uw": round(float(harv[pid]), 2), "cons_uw": round(float(cons[pid]), 2),
            "deficit_uw": round(float(cons[pid] - harv[pid]), 2),
            "icu_duty": round(float(np.mean(icu_d)), 4),
            "icu_tx_dbm": round(float(np.mean(icu_tx)), 2),
            "tx_uw": round(float(env.ledger.tx_j[pid] / DUR * 1e6), 2),
        })
    return rows


if __name__ == "__main__":
    with mp.get_context("spawn").Pool(12) as pool:
        res = [r for sub in pool.imap_unordered(check, [(ts, es) for ts in (0, 1, 2) for es in SEEDS]) for r in sub]
    print(f"Found {len(res)} deficit rows:")
    for r in res:
        print(" ", r)
