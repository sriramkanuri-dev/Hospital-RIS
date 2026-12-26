"""Exact 3-gap diagnostic on frozen Issue 04 checkpoint (seeds 100601-100630).
1. Exact reward decomposition: MAHDRL-DDM vs DQN vs Fixed (30 s).
2. Exact extraction of the single 300 s ICU AoI violation (causal event trace).
3. Physical feasibility of 30 s energy neutrality (fixed 0.90 duty vs min-TX -8 dBm).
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

from wardrl.version4 import DQNAgentV4, FixedBestController, HospitalV4Env, MAHDRLDDMV4Agent

CFG = ROOT / "configs/version4/hospital_v4_5charger.json"
CK = ROOT / "outputs/mahdrl-5hz-final-20261225/trained"
OUT = ROOT / "outputs/mahdrl-final-precision-20261225"
SEEDS = list(range(100601, 100631))


def decomp_30s(args: tuple[str, int]) -> dict:
    kind, ts = args
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG, scenario="combined_worst_case", episode_duration_s=30.0)
    if kind == "fixed":
        a = FixedBestController(env.n_agents)
    elif kind == "dqn":
        a = DQNAgentV4(env.agent_obs_dim, env.n_agents, seed=ts)
        a.load_state_dict(torch.load(CK / f"hz5-dqn-s{ts}/final.pt", map_location="cpu", weights_only=False))
    else:
        a = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=ts, energy_projection=True, use_lagrangian=True)
        a.load_state_dict(torch.load(CK / f"hz5-mahdrl-ddm-v4-s{ts}/final.pt", map_location="cpu", weights_only=False))
    parts = {k: 0.0 for k in ("aoi", "viol", "ho", "ris", "energy", "tx")}
    tot_r = 0.0; viols = 0; pdrs = []; neuts = []; hos = []; riss = []
    mean_tx_all = []; mean_tx_norm = []; mean_tx_icu = []; mean_duty = []
    neg_by_patient: dict[str, int] = {}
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
            norm_sl = slice(0, env.icu_ward * env.beds)
            icu_aoi = env.last_aoi_s[icu_sl]
            parts["aoi"] += 0.5 * float(np.mean(env.last_aoi_s)) + 1.5 * float(np.mean(icu_aoi))
            parts["viol"] += 2.0 * int(np.sum(icu_aoi > env.icu_aoi_limit_s))
            parts["ho"] += 0.08 * float(np.sum(env.last_gw_modes != pg))
            parts["ris"] += 0.02 * float(np.sum(env.last_ris_codes != pr))
            parts["energy"] += 0.35 * float(np.mean(np.maximum(0.0, env.last_cons_uw - env.last_harv_uw) / 500.0))
            parts["tx"] += 0.02 * float(np.mean((env.last_tx_dbm + 8.0) / 12.0))
            mean_tx_all.append(float(np.mean(env.last_tx_dbm)))
            mean_tx_norm.append(float(np.mean(env.last_tx_dbm[norm_sl])))
            mean_tx_icu.append(float(np.mean(env.last_tx_dbm[icu_sl])))
            mean_duty.append(float(np.mean(c[:, 0])))
            done = t or tr
        sm = env.episode_summary()
        viols += sm["icu_violations"]; pdrs.append(sm["icu_pdr"]); neuts.append(sm["all_neutral_count"])
        hos.append(sm["total_gw_handovers"]); riss.append(sm["total_ris_switches"])
        net = (env.ledger.stored_j + env.ledger.overflow_discarded_j) - env.ledger.total_demand_j()
        for p_idx in np.flatnonzero(net < 0.0):
            pid = f"P{int(p_idx)+1:03d}"
            neg_by_patient[pid] = neg_by_patient.get(pid, 0) + 1
    n = len(SEEDS)
    dp = (-tot_r - sum(parts.values())) / n
    return {
        "kind": kind, "ts": ts, "ret": tot_r / n, "drop": dp,
        **{k: v / n for k, v in parts.items()},
        "viol": viols, "pdr": float(np.mean(pdrs)), "neut": float(np.mean(neuts)),
        "ho": float(np.mean(hos)), "ris": float(np.mean(riss)),
        "mean_tx_all": float(np.mean(mean_tx_all)),
        "mean_tx_norm": float(np.mean(mean_tx_norm)),
        "mean_tx_icu": float(np.mean(mean_tx_icu)),
        "mean_duty": float(np.mean(mean_duty)),
        "neg_by_patient": neg_by_patient,
    }


def find_300s_viol(args: tuple[int, int]) -> dict | None:
    ts, es = args
    torch.set_num_threads(1)
    env = HospitalV4Env(config_path=CFG, scenario="combined_worst_case", episode_duration_s=300.0)
    a = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=ts, energy_projection=True, use_lagrangian=True)
    a.load_state_dict(torch.load(CK / f"hz5-mahdrl-ddm-v4-s{ts}/final.pt", map_location="cpu", weights_only=False))
    obs, info = env.reset(seed=es)
    a.prev_duty[:] = 0.85
    mask = info["action_mask"]; done = False
    icu_sl = slice(env.icu_ward * env.beds, (env.icu_ward + 1) * env.beds)
    history = []
    step_idx = 0
    found = None
    while not done:
        d, c = a.act(obs, mask, greedy=True)
        w = env.icu_ward
        obs_pre = obs[w].copy()
        obs, r, t, tr, info = env.step(d, c)
        mask = info["action_mask"]
        icu_aoi = env.last_aoi_s[icu_sl].copy()
        icu_sinr = env.last_sinr_db[icu_sl].copy() if hasattr(env, "last_sinr_db") else None
        rec = {
            "step": step_idx,
            "t_s": round((step_idx + 1) * env.dt_s, 3),
            "ris": int(env.last_ris_codes[w]),
            "gw_mode": int(env.last_gw_modes[w]),
            "duty": round(float(c[w, 0]), 4),
            "tx_dbm": round(float(c[w, 1]), 2),
            "obs_sinr_min_db": round(float(obs_pre[8]) * 30.0, 2),
            "obs_pri_up": int(float(obs_pre[11]) > 0.5),
            "max_icu_aoi_s": round(float(np.max(icu_aoi)), 4),
            "max_icu_pid": f"P{env.icu_ward * env.beds + int(np.argmax(icu_aoi)) + 1:03d}",
        }
        history.append(rec)
        if np.any(icu_aoi > env.icu_aoi_limit_s) and found is None:
            found = {
                "ts": ts, "es": es, "step": step_idx,
                "t_s": rec["t_s"],
                "viol_pids": [f"P{env.icu_ward * env.beds + int(i) + 1:03d}" for i in np.flatnonzero(icu_aoi > env.icu_aoi_limit_s)],
                "viol_aoi_s": [round(float(icu_aoi[i]), 4) for i in np.flatnonzero(icu_aoi > env.icu_aoi_limit_s)],
                "window": history[max(0, step_idx - 8): step_idx + 1],
            }
        step_idx += 1
        done = t or tr
    if found is not None:
        sm = env.episode_summary()
        found["ep_icu_violations"] = sm["icu_violations"]
        found["ep_icu_pdr"] = round(float(sm["icu_pdr"]), 6)
    return found


def check_30s_phys_upper_bound(es: int) -> tuple[int, list[str]]:
    """Constant max duty (0.90) + minimum TX (-8.0 dBm) — lower bound on energy consumption."""
    env = HospitalV4Env(config_path=CFG, scenario="combined_worst_case", episode_duration_s=30.0)
    obs, info = env.reset(seed=es)
    mask = info["action_mask"]; done = False
    while not done:
        disc = np.zeros(env.n_agents, dtype=np.int64)
        for w in range(env.n_agents):
            pref = 2 * 2 + 0
            disc[w] = pref if mask[w, pref] else int(np.flatnonzero(mask[w])[0])
        cont = np.tile(np.array([0.90, -8.0], dtype=np.float32), (env.n_agents, 1))
        obs, r, t, tr, info = env.step(disc, cont)
        mask = info["action_mask"]; done = t or tr
    net = (env.ledger.stored_j + env.ledger.overflow_discarded_j) - env.ledger.total_demand_j()
    neg_pids = [f"P{int(i)+1:03d}" for i in np.flatnonzero(net < 0.0)]
    return int(np.sum(net >= 0.0)), neg_pids


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    ctx = mp.get_context("spawn")
    with ctx.Pool(12) as pool:
        d_rows = list(pool.imap_unordered(decomp_30s, [("fixed", 0)] + [(k, s) for k in ("dqn", "mahdrl") for s in (0, 1, 2)]))
        v_rows = [r for r in pool.imap_unordered(find_300s_viol, [(ts, es) for ts in (0, 1, 2) for es in SEEDS]) if r is not None]
        pb_rows = list(pool.imap_unordered(check_30s_phys_upper_bound, SEEDS))

    d_summary = {}
    print("=== 1. EXACT 30s REWARD DECOMPOSITION (100601-100630) ===", flush=True)
    for k in ("fixed", "dqn", "mahdrl"):
        sub = [r for r in d_rows if r["kind"] == k]
        s = {
            "ret": round(float(np.mean([r["ret"] for r in sub])), 4),
            "parts": {p: round(float(np.mean([r[p] for r in sub])), 4) for p in ("aoi", "viol", "drop", "ho", "ris", "energy", "tx")},
            "viol": int(sum(r["viol"] for r in sub)),
            "pdr": round(float(np.mean([r["pdr"] for r in sub])), 6),
            "neut": round(float(np.mean([r["neut"] for r in sub])), 2),
            "ho": round(float(np.mean([r["ho"] for r in sub])), 2),
            "ris": round(float(np.mean([r["ris"] for r in sub])), 2),
            "mean_tx_all": round(float(np.mean([r["mean_tx_all"] for r in sub])), 3),
            "mean_tx_norm": round(float(np.mean([r["mean_tx_norm"] for r in sub])), 3),
            "mean_tx_icu": round(float(np.mean([r["mean_tx_icu"] for r in sub])), 3),
            "mean_duty": round(float(np.mean([r["mean_duty"] for r in sub])), 4),
        }
        neg_agg: dict[str, int] = {}
        for r in sub:
            for pid, cnt in r["neg_by_patient"].items():
                neg_agg[pid] = neg_agg.get(pid, 0) + cnt
        s["top_neg_patients"] = dict(sorted(neg_agg.items(), key=lambda kv: -kv[1])[:12])
        d_summary[k] = s
        print(f"  {k:6s} ret={s['ret']:.4f} neut={s['neut']:.2f} tx={s['mean_tx_all']:+.2f}(norm={s['mean_tx_norm']:+.2f},icu={s['mean_tx_icu']:+.2f}) duty={s['mean_duty']:.3f} parts={s['parts']}", flush=True)
        print(f"         top_neg={s['top_neg_patients']}", flush=True)

    print("\n=== 1b. EXACT GAP: MAHDRL - DQN ===", flush=True)
    gap = {p: round(d_summary["mahdrl"]["parts"][p] - d_summary["dqn"]["parts"][p], 4) for p in ("aoi", "viol", "drop", "ho", "ris", "energy", "tx")}
    print("  penalty diffs (+ hurts MAHDRL, - helps MAHDRL):", gap, "sum_pen_diff=", round(sum(gap.values()), 4), flush=True)

    print(f"\n=== 2. 300s ICU AoI VIOLATIONS FOUND: {len(v_rows)} ===", flush=True)
    for vr in v_rows:
        print(json.dumps(vr, indent=2), flush=True)

    pb_neuts = [x[0] for x in pb_rows]
    pb_neg: dict[str, int] = {}
    for _, pids in pb_rows:
        for pid in pids:
            pb_neg[pid] = pb_neg.get(pid, 0) + 1
    pb_summary = {
        "avg_neutral": round(float(np.mean(pb_neuts)), 2),
        "min_neutral": int(np.min(pb_neuts)),
        "max_neutral": int(np.max(pb_neuts)),
        "total_neg_obs": int(sum(110 - x for x in pb_neuts)),
        "neg_by_patient": dict(sorted(pb_neg.items(), key=lambda kv: -kv[1])),
    }
    print("\n=== 3. 30s PHYSICAL BOUND (duty=0.90, TX=-8.0 dBm) ===", flush=True)
    print(json.dumps(pb_summary, indent=2), flush=True)

    (OUT / "DIAGNOSIS_100601.json").write_text(json.dumps({
        "reward_decomposition_30s": d_summary,
        "penalty_diff_mahdrl_minus_dqn": gap,
        "violations_300s": v_rows,
        "phys_bound_30s_duty090_tx_m8": pb_summary,
    }, indent=2))
