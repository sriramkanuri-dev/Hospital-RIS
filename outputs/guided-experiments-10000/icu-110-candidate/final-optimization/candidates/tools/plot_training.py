import json, sys
from pathlib import Path
import numpy as np
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
C = Path(sys.argv[1]); T = C / 'ns3-rxfloor-50j-seed42001'
rows = [json.loads(l) for l in open(T / 'metrics.jsonl')]
u = np.array([r['update'] for r in rows])
def sm(x, w=50): x = np.asarray(x, float); return np.convolve(x, np.ones(w) / w, mode='valid')
fig, ax = plt.subplots(2, 3, figsize=(13, 6.5))
for a, (k, lab, scale) in zip(ax.flat, [('episode_reward', 'Episode reward', 1), ('weighted_aoi_s', 'Weighted AoI (ms)', 1e3),
        ('pdr', 'Training PDR (%)', 100), ('entropy', 'Policy entropy (nats)', 1), ('evaluation_aoi_s', 'Trainer evaluation AoI (ms)', 1e3),
        ('cpu_percent', 'Trainer CPU (% of one core)', 1)]):
    y = np.array([r[k] for r in rows]) * scale
    a.plot(u, y, color='#9aa4b1', lw=.6, label='per update')
    if len(y) > 50: a.plot(u[49:], sm(y), color='#2c6fbb', lw=1.6, label='50-update mean')
    a.set_title(lab, fontsize=10); a.set_xlabel('Fine-tuning update'); a.grid(alpha=.3)
ax[0, 0].legend(fontsize=8)
fig.suptitle('Warm-start fine-tuning from best.pt (update 4,830): 1,000 PPO updates, lr 1e-5, seed 42001, receiver-floor model, 50 J', fontsize=10)
fig.tight_layout(); fig.savefig(C / 'graphs/g01-finetuning-curves.png', dpi=300); plt.close(fig)
