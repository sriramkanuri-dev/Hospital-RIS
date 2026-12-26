"""Per-episode and per-step data for the final report figures (evaluation only, no training).

Runs the frozen final evaluation protocol (seeds 100801-100830, frozen checkpoints, canonical
configuration) through wardrl.mahdrl and keeps every episode row, plus extra counters that
the frozen script did not store: packets generated/received, retransmissions and mean SINR.
The counters are read through observe-only wrappers around the BLE process() call and the
channel step() call; the wrappers return the original results unchanged.

Check: the aggregated rows must equal outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json.

Outputs: episodes.csv, aggregate_check.json, trace_mahdrl_s0_100801_{30,300}s.npz, trace_fixed_100801_30s.npz
"""
import csv
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from wardrl.mahdrl import HospitalEnv, SCENARIOS, load_controller  # noqa: E402
from wardrl.mahdrl.checkpoints import BASELINES, LEARNED, TRAIN_SEEDS, canonical_name  # noqa: E402
from wardrl.mahdrl.evaluation import FINAL_EVAL_SEEDS, aggregate  # noqa: E402

CWC = "combined_worst_case"


def instrument(env):
    stats = {"tx": 0, "retry": 0, "sinr_sum": 0.0, "sinr_n": 0, "icu_tx": 0, "icu_retry": 0}
    icu_lo, icu_hi = env.icu_ward * env.beds, (env.icu_ward + 1) * env.beds
    orig_process = env.ble.transmit_step

    def process(*a, **k):
        res = orig_process(*a, **k)
        pid = k.get("patient_id", a[0] if a else None)
        stats["tx"] += res["tx_attempts"]; stats["retry"] += res["retry_attempts"]
        if pid is not None and icu_lo <= int(pid) < icu_hi:
            stats["icu_tx"] += res["tx_attempts"]; stats["icu_retry"] += res["retry_attempts"]
        return res
    env.ble.transmit_step = process
    orig_step = env.channel.step
    snaps = []

    def step(*a, **k):
        s = orig_step(*a, **k)
        stats["sinr_sum"] += float(np.sum(s.sinr_db)); stats["sinr_n"] += int(np.size(s.sinr_db))
        snaps.append(s)
        return s
    env.channel.step = step
    return stats, snaps


def episode(task, trace=False):
    name, ts, es, dur, scen = task
    torch.set_num_threads(1)
    env = HospitalEnv(scenario=scen, episode_duration_s=dur)
    agent = load_controller(name, ts, env.agent_obs_dim, env.n_agents)
    stats, snaps = instrument(env)
    obs, info = env.reset(seed=es)
    if hasattr(agent, "prev_duty"):
        agent.prev_duty[:] = 0.85
    mask, total, done = info["action_mask"], 0.0, False
    tr = {k: [] for k in ("aoi_s", "battery_j", "harv_uw", "cons_uw", "sinr_db", "rf_incident_uw", "ris", "gw", "duty", "tx_dbm", "reward")}
    while not done:
        d, c = agent.act(obs, mask, greedy=True)
        obs, r, te, tu, info = env.step(d, c)
        mask, total, done = info["action_mask"], total + r, te or tu
        if trace:
            tr["aoi_s"].append(env.last_aoi_s.copy()); tr["battery_j"].append(env.ledger.battery_j.copy())
            tr["harv_uw"].append(env.last_harv_uw.copy()); tr["cons_uw"].append(env.last_cons_uw.copy())
            tr["sinr_db"].append(np.asarray(env.last_sinr_db).reshape(-1).copy())
            tr["rf_incident_uw"].append(np.asarray(snaps[-1].rf_harv_power_w).reshape(-1) * 1e6)
            tr["ris"].append(env.last_ris_codes.copy()); tr["gw"].append(env.last_gw_modes.copy())
            tr["duty"].append(np.asarray(env.last_duty).copy()); tr["tx_dbm"].append(np.asarray(env.last_tx_dbm).copy())
            tr["reward"].append(r)
    s = env.episode_summary()
    s.update({"ctrl": canonical_name(name), "ts": ts, "es": es, "dur": dur, "scen": scen, "return": float(total),
              "unserved_j": float(np.sum(env.ledger.unserved_demand_j)),
              "generated": int(np.sum(env.ble.generated)), "received": int(np.sum(env.ble.received)),
              "icu_generated": int(np.sum(env.ble.generated[env.icu_ward * env.beds:(env.icu_ward + 1) * env.beds])),
              "icu_received": int(np.sum(env.ble.received[env.icu_ward * env.beds:(env.icu_ward + 1) * env.beds])),
              "tx_attempts": stats["tx"], "retransmissions": stats["retry"], "icu_tx_attempts": stats["icu_tx"],
              "icu_retransmissions": stats["icu_retry"], "mean_sinr_db": stats["sinr_sum"] / max(1, stats["sinr_n"]),
              "failover_events": int(np.sum(env.ble.failover_events)),
              "rf_received_j": float(np.sum(env.ledger.rf_received_j)), "stored_j": float(np.sum(env.ledger.stored_j)),
              "demand_j": float(np.sum(env.ledger.total_demand_j()))})
    if trace:
        meta = {"icu_ward": env.icu_ward, "beds": env.beds, "dt_s": env.dt_s,
                "icu_aoi_limit_s": env.icu_aoi_limit_s, "summary": s}
        return s, {k: np.asarray(v) for k, v in tr.items()}, meta
    return s


def main():
    seeds = list(FINAL_EVAL_SEEDS)
    order = BASELINES + LEARNED
    t30 = [(n, 0, es, 30.0, CWC) for n in BASELINES for es in seeds]
    t30 += [(n, ts, es, 30.0, CWC) for n in LEARNED for ts in TRAIN_SEEDS for es in seeds]
    t300 = [("mahdrl-ddm", ts, es, 300.0, CWC) for ts in TRAIN_SEEDS for es in seeds]
    trob = [("mahdrl-ddm", ts, es, 30.0, sc) for sc in SCENARIOS if sc != CWC for ts in TRAIN_SEEDS for es in seeds]
    with Pool(12) as pool:
        rows = pool.map(episode, t30 + t300 + trob, chunksize=1)
    keys = list(rows[0].keys())
    with open(OUT / "episodes.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=keys); w.writeheader(); w.writerows(rows)
    frozen = json.loads((ROOT / "outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json").read_text())
    fk = {canonical_name(k): v for k, v in frozen["controllers_30s"].items()}
    check = {}
    for n in order:
        a = aggregate([r for r in rows if r["ctrl"] == n and r["dur"] == 30.0 and r["scen"] == CWC])
        check[n] = all(a[k] == fk[n][k] for k in a if k in fk[n])
    a300 = aggregate([r for r in rows if r["dur"] == 300.0])
    check["mahdrl_300s"] = all(a300[k] == frozen["mahdrl_300s"][k] for k in a300 if k in frozen["mahdrl_300s"])
    for sc in SCENARIOS:
        if sc == CWC:
            continue
        a = aggregate([r for r in rows if r["scen"] == sc and r["dur"] == 30.0])
        f = frozen["robustness_11_scenarios_30s"][sc]
        check[sc] = all(a[k] == f[k] for k in a if k in f)
    (OUT / "aggregate_check.json").write_text(json.dumps({"all_equal_frozen": all(check.values()), "per_group": check}, indent=2))
    print("aggregates equal frozen:", all(check.values()), check)
    for name, dur, tag in (("mahdrl-ddm", 30.0, "trace_mahdrl_s0_100801_30s"), ("mahdrl-ddm", 300.0, "trace_mahdrl_s0_100801_300s"),
                           ("fixed", 30.0, "trace_fixed_100801_30s")):
        s, tr, meta = episode((name, 0, 100801, dur, CWC), trace=True)
        np.savez_compressed(OUT / f"{tag}.npz", **tr)
        (OUT / f"{tag}.json").write_text(json.dumps(meta, indent=2, default=float))
    print("done")


if __name__ == "__main__":
    main()
