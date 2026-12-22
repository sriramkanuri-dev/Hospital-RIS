"""Convergence, plateau and divergence monitoring for a long episode series.

The monitor never stops a run by itself.  It writes a small JSON document that
the operator, the status script and the notifier can read, and it raises a
flag once so the trainer can send exactly one notification.  Automatic stopping
on a statistical flag would silently truncate an expensive experiment, which is
the failure mode this package is meant to remove.
"""
from __future__ import annotations

import math
from statistics import fmean


def _slope(values: list[float]) -> float:
    """Least-squares slope per episode for an equally spaced series."""
    count = len(values)
    if count < 2:
        return 0.0
    mean_x = (count - 1) / 2
    mean_y = fmean(values)
    numerator = sum((index - mean_x) * (value - mean_y) for index, value in enumerate(values))
    denominator = sum((index - mean_x) ** 2 for index in range(count))
    return numerator / denominator


def analyse(rows: list[dict], *, window: int = 50, divergence_factor: float = 2.0,
            plateau_slope: float = 1e-4) -> dict:
    """Summarise the last ``window`` episodes of a metrics series.

    ``rows`` are the per-episode dictionaries written to ``metrics.jsonl``.
    ``weighted_aoi_s`` is the training objective exposed to the policy;
    ``validation_aoi_s`` is the rotating held-out probe and is only used when
    present.  The function tolerates a short series and missing fields.
    """
    usable = [row for row in rows if isinstance(row.get("weighted_aoi_s"), (int, float))
              and math.isfinite(float(row["weighted_aoi_s"]))]
    flags: list[str] = []
    if not usable:
        return {"episodes": 0, "state": "empty", "flags": ["no_finite_metrics"]}
    recent = usable[-window:]
    values = [float(row["weighted_aoi_s"]) for row in recent]
    latest = values[-1]
    rolling = fmean(values)
    slope = _slope(values)
    best = min(float(row["weighted_aoi_s"]) for row in usable)
    best_episode = next(int(row.get("episode", index + 1)) for index, row in enumerate(usable)
                        if float(row["weighted_aoi_s"]) == best)

    validation = [float(row["validation_aoi_s"]) for row in recent
                  if isinstance(row.get("validation_aoi_s"), (int, float))
                  and math.isfinite(float(row["validation_aoi_s"]))]
    validation_mean = fmean(validation) if validation else None

    tail = rows[-window:]
    non_finite = sum(1 for row in tail
                     if not isinstance(row.get("weighted_aoi_s"), (int, float))
                     or not math.isfinite(float(row["weighted_aoi_s"])))
    if non_finite:
        flags.append("non_finite_metric")
    if len(recent) >= window and rolling > divergence_factor * max(best, 1e-9):
        flags.append("diverging")
    if len(recent) >= window and slope > 2 * plateau_slope:
        flags.append("worsening")
    if len(recent) >= window and abs(slope) <= plateau_slope:
        flags.append("plateau")

    if "diverging" in flags or "non_finite_metric" in flags:
        state = "diverged"
    elif "plateau" in flags:
        state = "plateau"
    elif "worsening" in flags:
        state = "worsening"
    else:
        state = "learning"

    return {
        "episodes": len(usable),
        "window": min(window, len(recent)),
        "latest_weighted_aoi_s": latest,
        "rolling_weighted_aoi_s": rolling,
        "slope_per_episode": slope,
        "best_weighted_aoi_s": best,
        "best_episode": best_episode,
        "episodes_since_best": int(usable[-1].get("episode", len(usable))) - best_episode,
        "validation_aoi_mean_s": validation_mean,
        "state": state,
        "flags": flags,
    }


def threshold_crossed(previous: dict | None, current: dict) -> bool:
    """True once when the run first enters the diverged state."""
    return current.get("state") == "diverged" and (previous or {}).get("state") != "diverged"
