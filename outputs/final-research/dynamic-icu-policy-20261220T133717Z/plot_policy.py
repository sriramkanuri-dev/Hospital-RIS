"""300-DPI figures: dev one-parameter diagnostic and matched baseline vs opt-in trigger (packet simulation)."""
from pathlib import Path
import csv, json
import numpy as np
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
OUT = Path(__file__).resolve().parent
B = OUT.parent / 'dynamic-icu-peak-20261220T125334Z'
for name in ('dev-diagnostic.png', 'matched-baseline-vs-trigger5.png'): assert not (OUT / name).exists()
cfgs = ['D0-baseline', 'D1-control-0.25', 'D2-missed-beacons-5', 'D3-missed-beacons-3', 'D4-watchdog-1']
labels = ['Baseline', 'Control 0.25 s', 'Missed beacons 5', 'Missed beacons 3', 'Watchdog 1 tick']
fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), layout='constrained')
peaks = [[float(p['peak_s']) for p in csv.DictReader((OUT / f'dev-{c}-icu-patient-peaks.csv').open())] for c in cfgs]
axes[0].boxplot(peaks, whis=(0, 100)); axes[0].set_yscale('log')
axes[0].set_xticks(range(1, 6), labels, rotation=20, fontsize=7); axes[0].axhline(.5, color='black', ls='--', lw=.8)
axes[0].set_ylabel('Per-patient ICU peak AoI (s, log)'); axes[0].set_title('Dev seeds 97411-97413: 30 patient peaks each', fontsize=8)
phases = None; bottoms = np.zeros(len(cfgs))
names = ['cadence', 'assoc., before request', 'assoc., disassoc. pending', 'unassoc., no target scan', 'scan + association', 'post-association']
colors = ['#bbbbbb', '#2878b5', '#9ac9db', '#c82423', '#f8ac8c', '#55a868']
att = [json.loads((OUT / f'dev-{c}-phase-attribution.json').read_text()) for c in cfgs]
keys = [k for k in att[0] if k.startswith('phase_')]
for k, n, col in zip(keys, names, colors):
    v = np.array([a[k]['total_s'] for a in att]); axes[1].bar(range(5), v, bottom=bottoms, color=col, label=n); bottoms += v
axes[1].set_xticks(range(5), labels, rotation=20, fontsize=7); axes[1].set_ylabel('Summed peak time over 30 peaks (s)')
axes[1].legend(fontsize=6, frameon=False); axes[1].set_title('Peak-time attribution', fontsize=8)
fig.savefig(OUT / 'dev-diagnostic.png', dpi=300)
fig, axes = plt.subplots(1, 3, figsize=(11, 3.6), layout='constrained')
base = json.loads((B / 'fixed-trace-seed-results.json').read_text()); trig = json.loads((OUT / 'matched-trigger5-trace-seed-results.json').read_text())
seeds = [r['seed'] for r in base]; x = np.arange(3); w = .38
for ax, key, scale, lab in [(axes[0], 'icu_peak_s', 1, 'ICU maximum AoI (s)'), (axes[1], 'icu_mean_aoi_s', 1000, 'ICU mean AoI (ms)'),
                            (axes[2], 'hospital_discretionary_handovers', 1, 'Hospital discretionary handovers')]:
    for i, (rows, n, col) in enumerate([(base, 'Baseline (fixed)', '#9ac9db'), (trig, 'Opt-in --beacon-loss-trigger 5', '#2878b5')]):
        b = ax.bar(x + (i - .5) * w, [r[key] * scale for r in rows], w, color=col, label=n)
        ax.bar_label(b, fmt='%.3f' if key == 'icu_peak_s' else '%.0f' if 'handover' in key else '%.1f', fontsize=7)
    ax.set_xticks(x, seeds); ax.set_ylabel(lab); ax.set_xlabel('Seed')
axes[0].axhline(.5, color='black', ls='--', lw=.8, label='500 ms target'); axes[0].set_ylim(0, 3.1); axes[0].legend(fontsize=7, frameon=False, loc='upper left')
fig.suptitle('Matched 60 s dynamic 110-bed scenario, ICU (ns-3 packet simulation)', fontsize=9)
fig.savefig(OUT / 'matched-baseline-vs-trigger5.png', dpi=300)
