"""PNG: per-ICU-patient peak AoI for baseline and each single-factor arm on matched seeds."""
import csv, sys
from pathlib import Path
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
OUT = Path(__file__).resolve().parent
rows = list(csv.DictReader((OUT / 'icu-patients-B0_F1beacon5_F2ctl025.csv').open()))
arms = [('B0', 'Baseline (current code)', '#4c72b0'), ('F1beacon5', 'Earlier link-failure trigger (5 beacons)', '#dd8452'), ('F2ctl025', 'Control interval 0.25 s', '#55a868')]
fig, axes = plt.subplots(1, 3, figsize=(15, 4.6), sharey=True)
for ax, seed in zip(axes, ('97301', '97302', '97303')):
    for i, (arm, label, color) in enumerate(arms):
        r = sorted((x for x in rows if x['arm'] == arm and x['seed'] == seed), key=lambda x: int(x['patient']))
        ax.bar([int(x['patient']) - 101 + (i - 1) * .27 for x in r], [float(x['peak_ms']) for x in r], .27, color=color, label=label)
    ax.axhline(500, color='#c44e52', ls='--', lw=1.2, label='500 ms target')
    ax.set_title(f'Seed {seed}'); ax.set_xticks(range(10)); ax.set_xticklabels(range(101, 111)); ax.set_xlabel('ICU patient')
axes[0].set_ylabel('Maximum AoI (ms)'); axes[0].legend(fontsize=8, loc='upper left')
fig.suptitle('Task 8: ICU maximum AoI per patient, one factor at a time (ns-3, 60 s dynamic, matched seeds)')
fig.tight_layout(); fig.savefig(OUT / 'task8-icu-peaks.png', dpi=200)
