"""Statistical analysis used by the final study: paired comparisons with bootstrap CI,
Cohen's d, Wilcoxon signed-rank p-values and Holm-Bonferroni correction.

Same procedure as ``outputs/mahdrl-final-gap0093-20261225/run_final_100801.py``.
"""
from __future__ import annotations

from typing import Iterable, Sequence

import numpy as np
from scipy import stats


def paired_stats(hyb_rows: list[dict], base_rows: list[dict], eval_seeds: Sequence[int]) -> dict:
    """Paired comparison of episode returns, averaged over training seeds per evaluation seed."""
    def by_ep(rs):
        d: dict[int, list[float]] = {}
        for r in rs:
            d.setdefault(r["es"], []).append(r["return"])
        return np.array([np.mean(d[s]) for s in eval_seeds], dtype=np.float64)

    diff = by_ep(hyb_rows) - by_ep(base_rows)
    rng = np.random.default_rng(2026)
    ci_l, ci_h = np.percentile(rng.choice(diff, size=(5000, len(diff)), replace=True).mean(axis=1), [2.5, 97.5])
    sd = float(np.std(diff, ddof=1))
    d_eff = float(np.mean(diff) / sd) if sd > 1e-12 else 0.0
    w = stats.wilcoxon(diff) if not np.allclose(diff, 0.0) else None
    return {
        "mean_diff": round(float(np.mean(diff)), 4),
        "ci95_low": round(float(ci_l), 4),
        "ci95_high": round(float(ci_h), 4),
        "cohens_d": round(d_eff, 4),
        "p_value": float(w.pvalue) if w else 1.0,
    }


def holm_bonferroni(comparisons: dict[str, dict], alpha: float = 0.05) -> dict[str, dict]:
    """Add ``p_holm`` and ``significant_005`` to each comparison (step-down, monotone)."""
    items = sorted(comparisons.items(), key=lambda kv: kv[1]["p_value"])
    m, running = len(items), 0.0
    for idx, (key, val) in enumerate(items):
        adj = min(1.0, (m - idx) * val["p_value"])
        running = max(running, adj)
        comparisons[key]["p_holm"] = running
        comparisons[key]["significant_005"] = bool(running < alpha)
    return comparisons


def mean_std(values: Iterable[float]) -> tuple[float, float]:
    v = np.asarray(list(values), dtype=np.float64)
    return float(v.mean()), float(v.std(ddof=1)) if len(v) > 1 else 0.0
