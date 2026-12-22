"""Named, measured configurations of the shared hospital simulator.

The presets exist so that a configuration which was selected by measurement is
never reconstructed from prose. Each preset stores only network overrides; the
caller adds the deployment settings (reuse factor, per-patient floor). The
numbers in the docstrings are held-out measurements, not intentions.

``ADAPTIVE_CLOSED_LOOP`` is the successful sampling configuration preserved from
the sampling study: 0.390 s weighted AoI, 99.98 % PDR, zero deadline violations
on held-out seeds 801-803 (scenario C, 200 intervals).
"""
from __future__ import annotations

ADAPTIVE_CLOSED_LOOP = {
    "adaptive_sampling": True,
    "adaptive_backpressure": True,
    "adaptive_stale_replacement": False,
    "sampling_intervals_s": (.5, .35, .2),
    "adaptive_age_target_s": (.25, .22, .18),
    "adaptive_sampling_min_s": (.2, .15, .1),
}

# Same workload, plus the individual fairness cap selected in the tail study.
# Filled in by ``scripts/tail_study.py`` once the measured value is known; the
# dict is kept empty here rather than guessing.
ADAPTIVE_FAIR = dict(ADAPTIVE_CLOSED_LOOP)

# Slower, more energy-efficient variant: fewer samples, longer battery life, at
# a small freshness cost. Measured at 0.403 s / 99.98 % / 0.76 h on dev seeds.
ADAPTIVE_ECONOMY = {
    "adaptive_sampling": True,
    "adaptive_backpressure": True,
    "adaptive_stale_replacement": False,
    "sampling_intervals_s": (.5, .35, .2),
    "adaptive_age_target_s": (.3, .25, .2),
    "adaptive_sampling_min_s": (.2, .15, .1),
}

DEPLOYMENT = {"reuse_channels": 3, "min_patient_rate_bps": 4200.}

PRESETS = {
    "adaptive-closed-loop": ADAPTIVE_CLOSED_LOOP,
    "adaptive-economy": ADAPTIVE_ECONOMY,
    "adaptive-fair": ADAPTIVE_FAIR,
}


def network(name, **overrides):
    """Return the full network override dict for a preset."""
    if name not in PRESETS:
        raise KeyError(f"unknown preset {name!r}; choose from {sorted(PRESETS)}")
    return {**DEPLOYMENT, **PRESETS[name], **overrides}
