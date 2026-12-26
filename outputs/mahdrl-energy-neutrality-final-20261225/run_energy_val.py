"""Independent Issue 03 Energy Neutrality Validation (30s 100201-100230 & 300s 100201-100205)."""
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

from wardrl.version4 import HospitalV4Env, MAHDRLDDMV4Agent

CFG = ROOT / "configs/version4/hospital_v4_5charger.json"
CK = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"
OUT = ROOT / "outputs/mahdrl-energy-neutrality-final-20261225"


def run_ep(args: tuple[int, int, float, str]) -> dict:
    ts, es, dur, sc = args
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG, scenario=sc, episode_duration_s=dur)
    a = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=ts, energy_projection=True, use_lagrangian=True)
    a.load_state_dict(torch.load(CK / f"hz5-mahdrl-ddm-v4-s{ts}/final.pt", map_location="cpu", weights_only=False))
    obs, info = env.reset(seed=es)
    a.prev_duty[:] = 0.85
    mask = info["action_mask"]
    done = False
    while not done:
        d, c = a.act(obs, mask, greedy=True)
        obs, _r, t, tr, info = env.step(d, c)
        mask = info["action_mask"]
        done = t or tr
    s = env.episode_summary()
    s["train_seed"] = ts
    s["eval_seed"] = es
    s["duration_s"] = dur
    return s


def main() -> None:
    t0 = time.monotonic()
    ctx = mp.get_context("spawn")
    tasks_300 = [(0, es, 300.0, "combined_worst_case") for es in range(100201, 100206)]
    tasks_30 = [(ts, es, 30.0, "combined_worst_case") for ts in (0, 1, 2) for es in range(100201, 100231)]
    with ctx.Pool(10) as pool:
        res_300 = list(pool.imap_unordered(run_ep, tasks_300))
        res_30 = list(pool.imap_unordered(run_ep, tasks_30))
    out = {
        "eval_seeds_30s": "100201-100230 (strictly unseen, all 3 training seeds)",
        "eval_seeds_300s": "100201-100205 (5-min long-duration, seed 0)",
        "cwc_30s": {
            "avg_neutral": round(float(np.mean([r["all_neutral_count"] for r in res_30])), 2),
            "min_neutral": int(np.min([r["all_neutral_count"] for r in res_30])),
            "icu_violations": int(sum(r["icu_violations"] for r in res_30)),
            "icu_pairs": len(res_30) * 10,
            "mean_icu_pdr": round(float(np.mean([r["icu_pdr"] for r in res_30])), 6),
            "max_ledger_residual_j": float(np.max([r["max_ledger_residual_j"] for r in res_30])),
            "rf_exposure_max_wm2": round(float(np.max([r["rf_exposure_max_wm2"] for r in res_30])), 4),
        },
        "cwc_300s": {
            "neutral_per_ep": [r["all_neutral_count"] for r in res_300],
            "avg_neutral": round(float(np.mean([r["all_neutral_count"] for r in res_300])), 2),
            "min_neutral": int(np.min([r["all_neutral_count"] for r in res_300])),
            "icu_violations": int(sum(r["icu_violations"] for r in res_300)),
            "mean_icu_pdr": round(float(np.mean([r["icu_pdr"] for r in res_300])), 6),
            "max_ledger_residual_j": float(np.max([r["max_ledger_residual_j"] for r in res_300])),
        },
        "elapsed_s": round(time.monotonic() - t0, 2),
    }
    (OUT / "ENERGY_INDEPENDENT_VALIDATION.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2), flush=True)


if __name__ == "__main__":
    main()
