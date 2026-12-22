"""300-DPI held-out comparison (dynamic scenario, final binary): per-seed values per arm."""
import csv
from pathlib import Path
import numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
D = Path(__file__).resolve().parents[1]
rows = list(csv.DictReader((D / 'statistics' / 'heldout-runs.csv').open()))
ARMS = ['heuristic', 'fixed-geometry', 'frozen-best', 'selected']
LABELS = ['Heuristic', 'Fixed\ngeometry', 'Frozen\nMAHDRL', 'Selected\nMAHDRL']
COLORS = ['#2a6fb0', '#8a8a8a', '#e07b24', '#b23a48']
panels = [('weighted_aoi_ms', 'Priority-weighted AoI (ms)', None), ('icu_pdr', 'ICU PDR (%)', 99.99),
          ('icu_max_inst_aoi_ms', 'ICU max instantaneous AoI (ms)', 500), ('ap_changes_discretionary', 'Discretionary AP changes / 60 s', None)]
fig, axes = plt.subplots(1, 4, figsize=(13, 3.8))
rng = np.random.default_rng(0)
for ax, (key, label, target) in zip(axes, panels):
    for i, (arm, color) in enumerate(zip(ARMS, COLORS)):
        v = np.array([float(r[key]) for r in rows if r['run'].startswith(arm + '-s')])
        if key == 'icu_pdr': v = 100 * v
        ax.scatter(i + rng.uniform(-.12, .12, len(v)), v, s=14, color=color, alpha=.8, edgecolor='none')
        ax.hlines(v.mean(), i - .25, i + .25, color='#222', lw=1.4)
    if target is not None:
        ax.axhline(target, color='#c0392b', ls='--', lw=.9)
        if key == 'icu_pdr': lo, hi = ax.get_ylim(); ax.set_ylim(lo, max(hi, 100.1))
        ax.text(3.45, target, 'target', color='#c0392b', fontsize=7, va='bottom', ha='right')
    if key in ('icu_max_inst_aoi_ms',): ax.set_yscale('log')
    ax.set_xticks(range(4)); ax.set_xticklabels(LABELS, fontsize=7); ax.set_ylabel(label, fontsize=8); ax.grid(axis='y', lw=.3, alpha=.5)
fig.suptitle('Held-out dynamic scenario (10 fresh seeds, 60 s, persistent ns-3.44, 50 J); bars = mean', fontsize=9)
fig.tight_layout(); fig.savefig(D / 'graphs' / 'g03-heldout-comparison.png', dpi=300)
