"""Evaluation of frozen controllers: single episodes, aggregates and the final protocol.

``run_final_validation`` repeats the protocol of
``outputs/mahdrl-final-gap0093-20261225/run_final_100801.py`` (seeds 100801-100830):

* 30 s ``combined_worst_case``: all 9 controllers, 3 training seeds for learned ones;
* paired comparisons of MAHDRL-DDM against the other 8 with Holm-Bonferroni;
* 300 s ``combined_worst_case`` for MAHDRL-DDM (3 training seeds x 30 seeds);
* the other 10 robustness scenarios at 30 s for MAHDRL-DDM.

Results are written only to a new output folder chosen by the caller; frozen evidence
folders are refused. Rows are sorted before aggregation so the output does not depend
on worker scheduling.
"""
from __future__ import annotations

import json
import multiprocessing as mp
import time
from pathlib import Path
from typing import Sequence

import numpy as np
import torch

from .checkpoints import BASELINES, LEARNED, TRAIN_SEEDS, canonical_name, load_controller
from .config import CANONICAL_CONFIG, ROOT
from .environment import SCENARIOS, HospitalEnv
from .hybrid import ENV_ABLATION_KEYS
from .statistics import holm_bonferroni, paired_stats

FINAL_EVAL_SEEDS = tuple(range(100801, 100831))
HYBRID = "mahdrl-ddm"
#: Folders that hold frozen evidence; evaluation output may not be written into them.
PROTECTED_OUTPUTS = (
    ROOT / "outputs/mahdrl-final-gap0093-20261225",
    ROOT / "outputs/mahdrl-5hz-final-20261225",
)


def assert_writable_output(out: Path) -> Path:
    out = Path(out).resolve()
    for p in PROTECTED_OUTPUTS:
        if out == p.resolve() or p.resolve() in out.parents:
            raise PermissionError(f"refusing to write into frozen evidence folder {p}")
    return out


def run_episode(name: str, train_seed: int, eval_seed: int, duration_s: float = 30.0,
                scenario: str = "combined_worst_case", config_path: str | Path = CANONICAL_CONFIG,
                ablation: dict | None = None) -> dict:
    """One greedy evaluation episode; returns the environment's episode summary plus return."""
    torch.set_num_threads(1)
    ablation = dict(ablation or {})
    env_kw = {k: ablation.pop(k) for k in list(ablation) if k in ENV_ABLATION_KEYS}
    env = HospitalEnv(config_path=config_path, scenario=scenario, episode_duration_s=duration_s, **env_kw)
    agent = load_controller(name, train_seed, env.agent_obs_dim, env.n_agents, **ablation)
    obs, info = env.reset(seed=eval_seed)
    if hasattr(agent, "prev_duty"):
        agent.prev_duty[:] = 0.85
    mask = info["action_mask"]
    total_r, done = 0.0, False
    while not done:
        d, c = agent.act(obs, mask, greedy=True)
        obs, r, term, trunc, info = env.step(d, c)
        mask = info["action_mask"]
        total_r += r
        done = term or trunc
    s = env.episode_summary()
    s.update({
        "ctrl": canonical_name(name), "ts": train_seed, "es": eval_seed, "dur": duration_s, "scen": scenario,
        "return": float(total_r), "unserved_j": float(np.sum(env.ledger.unserved_demand_j)),
    })
    return s


def _run_task(task: tuple) -> dict:
    return run_episode(*task)


def aggregate(rows: list[dict]) -> dict:
    """Aggregate episode summaries exactly as the final validation did."""
    neuts = [r["all_neutral_count"] for r in rows]
    return {
        "n_episodes": len(rows),
        "mean_return": round(float(np.mean([r["return"] for r in rows])), 4),
        "std_return": round(float(np.std([r["return"] for r in rows], ddof=1)) if len(rows) > 1 else 0.0, 4),
        "avg_neutral": round(float(np.mean(neuts)), 2),
        "min_neutral": int(np.min(neuts)),
        "neg_obs": int(sum(110 - x for x in neuts)),
        "icu_violations": int(sum(r["icu_violations"] for r in rows)),
        "icu_pairs": len(rows) * 10,
        "mean_icu_pdr": round(float(np.mean([r["icu_pdr"] for r in rows])), 6),
        "mean_gw_handovers": round(float(np.mean([r["total_gw_handovers"] for r in rows])), 2),
        "mean_ris_switches": round(float(np.mean([r["total_ris_switches"] for r in rows])), 2),
        "total_unserved_j": float(np.sum([r["unserved_j"] for r in rows])),
        "max_ledger_residual_j": float(np.max([r["max_ledger_residual_j"] for r in rows])),
        "rf_exposure_max_wm2": round(float(np.max([r["rf_exposure_max_wm2"] for r in rows])), 4),
    }


def _key(r: dict) -> tuple:
    return (r["ctrl"], r["scen"], r["dur"], r["ts"], r["es"])


def run_tasks(tasks: Sequence[tuple], workers: int = 12) -> list[dict]:
    if workers <= 1:
        rows = [_run_task(t) for t in tasks]
    else:
        with mp.get_context("spawn").Pool(workers) as pool:
            rows = list(pool.imap_unordered(_run_task, tasks))
    return sorted(rows, key=_key)


def run_final_validation(out_dir: str | Path, eval_seeds: Sequence[int] = FINAL_EVAL_SEEDS, workers: int = 12,
                         include_300s: bool = True, include_robustness: bool = True,
                         controllers: Sequence[str] | None = None) -> dict:
    """Run the final evaluation protocol and write ``FINAL_VALIDATION.json`` into ``out_dir``."""
    out = assert_writable_output(Path(out_dir))
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    order = [canonical_name(c) for c in (controllers or (BASELINES + LEARNED))]
    seeds = list(eval_seeds)
    cwc = "combined_worst_case"
    t30 = [(n, 0, es, 30.0, cwc) for n in order if n in BASELINES for es in seeds]
    t30 += [(n, ts, es, 30.0, cwc) for n in order if n in LEARNED for ts in TRAIN_SEEDS for es in seeds]
    r30 = run_tasks(t30, workers)
    by_ctrl = {k: [r for r in r30 if r["ctrl"] == k] for k in order}
    result: dict = {
        "eval_seeds": f"{seeds[0]}-{seeds[-1]}",
        "controllers_30s": {k: aggregate(by_ctrl[k]) for k in order},
    }
    if HYBRID in order and len(order) > 1:
        comps = {f"mahdrl_vs_{k}": paired_stats(by_ctrl[HYBRID], by_ctrl[k], seeds) for k in order if k != HYBRID}
        result["statistical_comparisons_30s"] = holm_bonferroni(comps)
    if include_300s and HYBRID in order:
        r300 = run_tasks([(HYBRID, ts, es, 300.0, cwc) for ts in TRAIN_SEEDS for es in seeds], workers)
        result["mahdrl_300s"] = aggregate(r300)
    if include_robustness and HYBRID in order:
        tr = [(HYBRID, ts, es, 30.0, sc) for sc in SCENARIOS if sc != cwc for ts in TRAIN_SEEDS for es in seeds]
        rr = run_tasks(tr, workers)
        rob = {cwc: result["controllers_30s"][HYBRID]}
        for sc in SCENARIOS:
            if sc != cwc:
                rob[sc] = aggregate([r for r in rr if r["scen"] == sc])
        result["robustness_11_scenarios_30s"] = rob
    result["elapsed_s"] = round(time.monotonic() - t0, 2)
    (out / "FINAL_VALIDATION.json").write_text(json.dumps(result, indent=2))
    return result
