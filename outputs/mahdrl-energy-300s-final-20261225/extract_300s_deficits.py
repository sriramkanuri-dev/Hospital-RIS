"""Fast parallel extraction of all 9 MAHDRL + 1 Fixed 300s deficits (100301-100330)."""
from __future__ import annotations

import csv
import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wardrl.version4 import FixedBestController, HospitalV4Env, MAHDRLDDMV4Agent

CFG = ROOT / "configs/version4/hospital_v4_5charger.json"
CK = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"
OUT = ROOT / "outputs/mahdrl-energy-300s-final-20261225"
DUR = 300.0
SEEDS = list(range(100301, 100331))


def check_ep(args: tuple[str, int, int]) -> list[dict]:
    kind, ts, es = args
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG, scenario="combined_worst_case", episode_duration_s=DUR)
    if kind == "fixed":
        a = FixedBestController(env.n_agents)
    else:
        a = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=ts, energy_projection=True, use_lagrangian=True)
        a.load_state_dict(torch.load(CK / f"hz5-mahdrl-ddm-v4-s{ts}/final.pt", map_location="cpu", weights_only=False))
    obs, info = env.reset(seed=es)
    if hasattr(a, "prev_duty"):
        a.prev_duty[:] = 0.85
    mask = info["action_mask"]
    done = False
    icu_duty_hist = []
    while not done:
        d, c = a.act(obs, mask, greedy=True)
        obs, _r, t, tr, info = env.step(d, c)
        icu_duty_hist.append(float(env.last_duty[env.icu_ward]))
        mask = info["action_mask"]
        done = t or tr
    harv = (env.ledger.stored_j + env.ledger.overflow_discarded_j) / DUR * 1e6
    cons = env.ledger.total_demand_j() / DUR * 1e6
    dm = harv < cons
    rows = []
    for pid in np.where(dm)[0]:
        wi, bi = divmod(int(pid), env.beds)
        d_chg = float(np.min(np.linalg.norm(env.channel.charger_pos - env.channel.bed_pos[wi, bi][None, :], axis=-1)))
        rows.append({
            "controller": kind,
            "train_seed": ts,
            "eval_seed": es,
            "patient_id": f"P{pid+1:03d}",
            "ward_id": f"W{wi+1:02d}",
            "harv_uw": round(float(harv[pid]), 2),
            "cons_uw": round(float(cons[pid]), 2),
            "deficit_uw": round(float(cons[pid] - harv[pid]), 2),
            "deficit_j": round(float((cons[pid] - harv[pid]) * 1e-6 * DUR), 6),
            "min_chg_dist_m": round(d_chg, 3),
            "icu_mean_duty": round(float(np.mean(icu_duty_hist)), 4),
            "tx_uw": round(float(env.ledger.tx_j[pid] / DUR * 1e6), 2),
            "retry_uw": round(float(env.ledger.retry_j[pid] / DUR * 1e6), 2),
            "rx_uw": round(float(env.ledger.rx_j[pid] / DUR * 1e6), 2),
            "mcu_afe_uw": round(float(env.ledger.mcu_afe_j[pid] / DUR * 1e6), 2),
            "sleep_uw": round(float(env.ledger.sleep_j[pid] / DUR * 1e6), 2),
        })
    return rows


def main():
    tasks = [("fixed", 0, es) for es in SEEDS] + [("mahdrl-ddm-v4", ts, es) for ts in (0, 1, 2) for es in SEEDS]
    ctx = mp.get_context("spawn")
    all_rows = []
    with ctx.Pool(12) as pool:
        for res in pool.imap_unordered(check_ep, tasks):
            all_rows.extend(res)
    all_rows.sort(key=lambda r: (r["controller"], -r["deficit_uw"]))
    out_csv = OUT / "REMAINING_300S_DEFICITS.csv"
    with out_csv.open("w", newline="") as fh:
        if all_rows:
            w = csv.DictWriter(fh, fieldnames=list(all_rows[0].keys()))
            w.writeheader()
            w.writerows(all_rows)
    print(f"Extracted {len(all_rows)} rows -> {out_csv}")
    for r in all_rows:
        print(" ", r)


if __name__ == "__main__":
    main()
