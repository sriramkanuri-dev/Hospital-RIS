"""Exact weighted reward-component decomposition of the -0.093 gap:
MAHDRL-DDM-V4 vs DQN on 100701-100730 (30 s combined_worst_case).
Preserves the exact reward formula from env_v4.py.
"""
from __future__ import annotations

import json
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
OUT = ROOT / "outputs/mahdrl-final-gap0093-20261225"
SEEDS = list(range(100701, 100731))


def run_one(args: tuple[str, int]) -> dict:
    kind, ts = args
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG, scenario="combined_worst_case", episode_duration_s=30.0)
    if kind == "dqn":
        a = DQNAgentV4(env.agent_obs_dim, env.n_agents, seed=ts)
        a.load_state_dict(torch.load(CK / f"hz5-dqn-s{ts}/final.pt", map_location="cpu", weights_only=False))
    else:
        a = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=ts, energy_projection=True, use_lagrangian=True)
        a.load_state_dict(torch.load(CK / f"hz5-mahdrl-ddm-v4-s{ts}/final.pt", map_location="cpu", weights_only=False))

    parts = {k: 0.0 for k in ("aoi", "viol", "ho", "ris", "energy", "tx")}
    tot_r = 0.0
    tx_norm_list, tx_icu_list, duty_norm_list, duty_icu_list = [], [], [], []
    ho_cnt, ris_cnt, viols = 0, 0, 0
    pdrs, neuts = [], []
    norm_beds = env.icu_ward * env.beds
    icu_sl = slice(norm_beds, norm_beds + env.beds)
    norm_sl = slice(0, norm_beds)
    for es in SEEDS:
        obs, info = env.reset(seed=es)
        if hasattr(a, "prev_duty"):
            a.prev_duty[:] = 0.85
        mask = info["action_mask"]; done = False
        while not done:
            d, c = a.act(obs, mask, greedy=True)
            pr, pg = env.last_ris_codes.copy(), env.last_gw_modes.copy()
            obs, r, t, tr, info = env.step(d, c)
            mask = info["action_mask"]; tot_r += r
            icu_aoi = env.last_aoi_s[icu_sl]
            parts["aoi"] += 0.5 * float(np.mean(env.last_aoi_s)) + 1.5 * float(np.mean(icu_aoi))
            parts["viol"] += 2.0 * int(np.sum(icu_aoi > env.icu_aoi_limit_s))
            parts["ho"] += 0.08 * float(np.sum(env.last_gw_modes != pg))
            parts["ris"] += 0.02 * float(np.sum(env.last_ris_codes != pr))
            parts["energy"] += 0.35 * float(np.mean(np.maximum(0.0, env.last_cons_uw - env.last_harv_uw) / 500.0))
            parts["tx"] += 0.02 * float(np.mean((env.last_tx_dbm + 8.0) / 12.0))
            tx_norm_list.append(float(np.mean(c[:env.icu_ward, 1])))
            tx_icu_list.append(float(np.mean(c[env.icu_ward, 1])))
            duty_norm_list.append(float(np.mean(c[:env.icu_ward, 0])))
            duty_icu_list.append(float(np.mean(c[env.icu_ward, 0])))
            done = t or tr
        sm = env.episode_summary()
        viols += sm["icu_violations"]; pdrs.append(sm["icu_pdr"]); neuts.append(sm["all_neutral_count"])
        ho_cnt += sm["total_gw_handovers"]; ris_cnt += sm["total_ris_switches"]
    n = len(SEEDS)
    dp = (-tot_r - sum(parts.values())) / n
    return {
        "kind": kind, "ts": ts, "ret": tot_r / n, "drop": dp,
        **{k: v / n for k, v in parts.items()},
        "ho_cnt": ho_cnt / n, "ris_cnt": ris_cnt / n,
        "viol": viols, "pdr": float(np.mean(pdrs)), "neut": float(np.mean(neuts)),
        "tx_norm_dbm": float(np.mean(tx_norm_list)),
        "tx_icu_dbm": float(np.mean(tx_icu_list)),
        "duty_norm": float(np.mean(duty_norm_list)),
        "duty_icu": float(np.mean(duty_icu_list)),
    }


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with mp.get_context("spawn").Pool(6) as pool:
        rows = list(pool.imap_unordered(run_one, [(k, s) for k in ("dqn", "mahdrl") for s in (0, 1, 2)]))
    summary = {}
    for k in ("dqn", "mahdrl"):
        sub = [r for r in rows if r["kind"] == k]
        s = {
            "ret": round(float(np.mean([r["ret"] for r in sub])), 4),
            "weighted_parts": {p: round(float(np.mean([r[p] for r in sub])), 4) for p in ("aoi", "viol", "drop", "ho", "ris", "energy", "tx")},
            "ho_cnt": round(float(np.mean([r["ho_cnt"] for r in sub])), 2),
            "ris_cnt": round(float(np.mean([r["ris_cnt"] for r in sub])), 2),
            "viol": int(sum(r["viol"] for r in sub)),
            "pdr": round(float(np.mean([r["pdr"] for r in sub])), 6),
            "neut": round(float(np.mean([r["neut"] for r in sub])), 2),
            "tx_norm_dbm": round(float(np.mean([r["tx_norm_dbm"] for r in sub])), 3),
            "tx_icu_dbm": round(float(np.mean([r["tx_icu_dbm"] for r in sub])), 3),
            "duty_norm": round(float(np.mean([r["duty_norm"] for r in sub])), 4),
            "duty_icu": round(float(np.mean([r["duty_icu"] for r in sub])), 4),
        }
        summary[k] = s
        print(f"=== {k:6s} ret={s['ret']:.4f} ho={s['ho_cnt']:.1f} ris={s['ris_cnt']:.1f} tx_n={s['tx_norm_dbm']:+.2f} tx_i={s['tx_icu_dbm']:+.2f} d_n={s['duty_norm']:.3f} d_i={s['duty_icu']:.3f} ===")
        print("  weighted_parts:", s["weighted_parts"])
    diff = {p: round(summary["mahdrl"]["weighted_parts"][p] - summary["dqn"]["weighted_parts"][p], 4) for p in ("aoi", "viol", "drop", "ho", "ris", "energy", "tx")}
    print("\n=== WEIGHTED PENALTY DIFF (MAHDRL - DQN; + hurts MAHDRL, - helps) ===")
    print(" ", diff)
    print("  SUM =", round(sum(diff.values()), 4), "vs -(ret_diff) =", round(-(summary["mahdrl"]["ret"] - summary["dqn"]["ret"]), 4))
    (OUT / "DECOMP_100701.json").write_text(json.dumps({"summary": summary, "weighted_diff_mahdrl_minus_dqn": diff}, indent=2))
