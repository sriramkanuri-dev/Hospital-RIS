"""Verify final controller fix eliminates ALL 3 100419 deficits + validates 100401-100430 @ 300s."""
from __future__ import annotations

import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wardrl.version4 import FixedBestController, HospitalV4Env, MAHDRLDDMV4Agent

CFG = ROOT / "configs/version4/hospital_v4_5charger.json"
CK = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"
OUT = ROOT / "outputs/mahdrl-issue03-approved-20261225"
SEEDS_1004 = list(range(100401, 100431))


def run_one(args: tuple[str, int, int, float]) -> dict:
    name, ts, es, dur = args
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG, scenario="combined_worst_case", episode_duration_s=dur)
    if name == "fixed":
        a = FixedBestController(env.n_agents)
    else:
        a = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=ts, energy_projection=True, use_lagrangian=True)
        a.load_state_dict(torch.load(CK / f"hz5-mahdrl-ddm-v4-s{ts}/final.pt", map_location="cpu", weights_only=False))
    obs, info = env.reset(seed=es)
    if hasattr(a, "prev_duty"): a.prev_duty[:] = 0.85
    mask = info["action_mask"]; total_r = 0.0; done = False
    while not done:
        d, c = a.act(obs, mask, greedy=True)
        obs, r, t, tr, info = env.step(d, c)
        mask = info["action_mask"]; total_r += r; done = t or tr
    s = env.episode_summary()
    s.update({"ctrl": name, "ts": ts, "es": es, "return": float(total_r), "unserved_j": float(np.sum(env.ledger.unserved_demand_j))})
    return s


def agg(rows: list[dict]) -> dict:
    neuts = [r["all_neutral_count"] for r in rows]
    return {
        "n_episodes": len(rows),
        "mean_return": round(float(np.mean([r["return"] for r in rows])), 4),
        "avg_neutral": round(float(np.mean(neuts)), 2),
        "min_neutral": int(np.min(neuts)),
        "neg_obs": int(sum(110 - x for x in neuts)),
        "icu_violations": int(sum(r["icu_violations"] for r in rows)),
        "mean_icu_pdr": round(float(np.mean([r["icu_pdr"] for r in rows])), 6),
        "total_unserved_j": float(np.sum([r["unserved_j"] for r in rows])),
        "max_ledger_residual_j": float(np.max([r["max_ledger_residual_j"] for r in rows])),
        "rf_exposure_max_wm2": round(float(np.max([r["rf_exposure_max_wm2"] for r in rows])), 4),
    }


if __name__ == "__main__":
    t0 = time.monotonic()
    ctx = mp.get_context("spawn")
    tasks = [("mahdrl-ddm-v4", ts, es, 300.0) for ts in (0, 1, 2) for es in SEEDS_1004]
    with ctx.Pool(12) as pool:
        res = list(pool.imap_unordered(run_one, tasks))
    summary = agg(res)
    (OUT / "ISSUE03_300S_110_VERIFICATION.json").write_text(json.dumps({
        "fix": "Energy-deficit-aware ICU TX cap <= 0 dBm when sinr_min >= 14 dB + immediate duty=0.90 when infeasible",
        "eval_seeds": "100401-100430 (300s, all 3 MAHDRL seeds, 9,900 patient-seeds)",
        "mahdrl_ddm_v4": summary,
        "elapsed_s": round(time.monotonic() - t0, 2),
    }, indent=2))
    print(json.dumps(summary, indent=2), flush=True)
