"""300-DPI training curves for the four dynamic-scenario candidates (Python simulator)."""
import json
from pathlib import Path
import numpy as np, matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
D = Path(__file__).resolve().parents[1]
NAMES = ['warm-lr1e-4', 'warm-lr3e-4', 'warm-lr3e-4-ent02', 'fresh-lr3e-4-ent01']
COLORS = ['#2a6fb0', '#e07b24', '#3a9c5a', '#b23a48']
fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.2))
for name, color in zip(NAMES, COLORS):
    m = [json.loads(l) for l in (D / 'training' / name / 'metrics.jsonl').read_text().splitlines()]
    u = np.array([x['update'] for x in m])
    def smooth(key, scale=1.):
        v = np.array([x[key] for x in m]) * scale
        return np.convolve(v, np.ones(20) / 20, mode='valid')
    for ax, (key, scale, label) in zip(axes, [('episode_reward', 1, 'Episode reward (20-update mean)'),
                                               ('weighted_aoi_s', 1e3, 'Weighted AoI, ms (20-update mean)'),
                                               ('entropy', 1, 'Policy entropy (20-update mean)')]):
        ax.plot(u[19:], smooth(key, scale), color=color, lw=1.2, label=name)
        ax.set_xlabel('PPO update'); ax.set_ylabel(label, fontsize=8); ax.grid(lw=.3, alpha=.5)
axes[0].legend(fontsize=7, frameon=False)
fig.suptitle('Dynamic-scenario fine-tuning candidates (Python simulator, 300 updates each)', fontsize=9)
fig.tight_layout(); fig.savefig(D / 'graphs' / 'g01-dynamic-training-curves.png', dpi=300)
