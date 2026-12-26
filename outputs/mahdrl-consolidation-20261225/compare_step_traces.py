"""Per-step equivalence: frozen path vs canonical path, selected final evaluation episodes.

Frozen path: HospitalV4Env(configs/version4/hospital_v4_5charger.json) + build_agent from
outputs/mahdrl-final-gap0093-20261225/run_final_100801.py (imported unchanged).
Canonical path: wardrl.mahdrl.HospitalEnv (configs/mahdrl/hospital.json) + load_controller.
Every step's discrete and continuous actions, reward, per-patient AoI, battery energy,
RIS codes, gateway modes, duty and TX power must be bitwise equal, and so must the
episode summary.
"""
import json
import sys
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "outputs/mahdrl-final-gap0093-20261225"))
import run_final_100801 as frozen  # noqa: E402
from wardrl.mahdrl import HospitalEnv, load_controller  # noqa: E402
from wardrl.version4 import HospitalV4Env  # noqa: E402

torch.set_num_threads(1)


def trace(env, agent):
    obs, info = env.reset(seed=EVAL_SEED)
    if hasattr(agent, "prev_duty"):
        agent.prev_duty[:] = 0.85
    steps, done = [], False
    while not done:
        d, c = agent.act(obs, info["action_mask"], greedy=True)
        obs, r, t, tr, info = env.step(d, c)
        steps.append({"d": np.asarray(d).tolist(), "c": np.asarray(c).tolist(), "r": r,
                      "aoi": env.last_aoi_s.tolist(), "batt": env.ledger.battery_j.tolist(),
                      "ris": env.last_ris_codes.tolist(), "gw": env.last_gw_modes.tolist(),
                      "duty": np.asarray(env.last_duty).tolist(), "tx": np.asarray(env.last_tx_dbm).tolist(),
                      "obs": np.asarray(obs).tolist()})
        done = t or tr
    return steps, env.episode_summary()


cases = [(n, 0, "combined_worst_case", 30.0) for n in ("random", "fixed", "heuristic", "greedy", "dqn", "ddpg", "qmix", "dueling-per-dqn")]
cases += [("mahdrl-ddm-v4", ts, "combined_worst_case", 30.0) for ts in (0, 1, 2)]
cases += [("mahdrl-ddm-v4", 0, sc, 30.0) for sc in ("gateway_failure", "battery_depletion", "changing_positions")]
cases += [("mahdrl-ddm-v4", 1, "combined_worst_case", 300.0)]
EVAL_SEED = 100801
results = []
for name, ts, scen, dur in cases:
    fe = HospitalV4Env(config_path=frozen.CFG, scenario=scen, episode_duration_s=dur)
    fa = frozen.build_agent(name, ts, fe.agent_obs_dim, fe.n_agents)
    ce = HospitalEnv(scenario=scen, episode_duration_s=dur)
    ca = load_controller(name, ts, ce.agent_obs_dim, ce.n_agents)
    a, sa = trace(fe, fa)
    b, sb = trace(ce, ca)
    mism = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    ok = (len(a) == len(b)) and not mism and sa == sb
    results.append({"controller": name, "train_seed": ts, "scenario": scen, "duration_s": dur, "eval_seed": EVAL_SEED,
                    "steps": len(a), "step_mismatches": len(mism), "summary_identical": sa == sb,
                    "identical": ok, "return": float(sum(s["r"] for s in a)),
                    "icu_max_peak_s": sa["icu_max_peak_s"], "mean_aoi_s": sa["mean_aoi_s"], "icu_pdr": sa["icu_pdr"]})
    print(json.dumps(results[-1]), flush=True)
out = {"cases": results, "all_identical": all(r["identical"] for r in results),
       "fields_per_step": ["discrete action", "continuous action", "reward", "AoI (110)", "battery J (110)",
                           "RIS codes (11)", "gateway modes (11)", "duty (11)", "TX dBm (11)", "next observation"]}
Path(sys.argv[1]).write_text(json.dumps(out, indent=2))
print("ALL IDENTICAL" if out["all_identical"] else "MISMATCH")
sys.exit(0 if out["all_identical"] else 1)
