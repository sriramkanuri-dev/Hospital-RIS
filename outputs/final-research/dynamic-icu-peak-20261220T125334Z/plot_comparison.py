"""Before/after matched comparison plot (300 DPI) from trace2-/fixed-trace-seed-results.csv in this directory."""
from pathlib import Path
import csv
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
OUT = Path(__file__).resolve().parent
target = OUT / 'matched-before-after.png'
assert not target.exists()
rows = {tag: list(csv.DictReader((OUT / f'{tag}-seed-results.csv').open())) for tag in ('trace2', 'fixed-trace')}
fig, axes = plt.subplots(1, 2, figsize=(9, 3.6), layout='constrained')
seeds = [r['seed'] for r in rows['trace2']]; x = range(len(seeds)); w = .38
for ax, key, scale, label in [(axes[0], 'icu_peak_s', 1, 'ICU maximum AoI (s)'), (axes[1], 'icu_mean_aoi_s', 1000, 'ICU mean AoI (ms)')]:
    for i, (tag, name, color) in enumerate([('trace2', 'Before (retained 11:22Z fix)', '#9ac9db'), ('fixed-trace', 'After lost-association fix', '#2878b5')]):
        vals = [float(r[key]) * scale for r in rows[tag]]
        bars = ax.bar([j + (i - .5) * w for j in x], vals, w, color=color, label=name)
        ax.bar_label(bars, fmt='%.3f' if scale == 1 else '%.1f', fontsize=7)
    ax.set_xticks(list(x), seeds); ax.set_xlabel('Seed'); ax.set_ylabel(label)
axes[0].axhline(.5, color='black', ls='--', lw=.8, label='500 ms target')
axes[0].legend(frameon=False, fontsize=7)
fig.suptitle('Matched 60 s dynamic 110-bed scenario, ICU ward (ns-3 packet simulation)', fontsize=9)
fig.savefig(target, dpi=300)
