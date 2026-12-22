import json, sys
from pathlib import Path
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
C = Path(sys.argv[1]); t = []; mn = []; me = []; en = []; pdr = []; rss = []
with open(C / 'six-hour-50j/heuristic-50j-s98101-21600s.ticks.jsonl') as f:
    for i, l in enumerate(f):
        if i % 20: continue
        d = json.loads(l); t.append(d['time_s'] / 3600); mn.append(d['battery_min_j']); me.append(d['battery_mean_j'])
        en.append(d['enabled_sensors']); pdr.append(100 * d['pdr']); rss.append(d['rss_mib'])
fig, ax = plt.subplots(1, 3, figsize=(13, 3.8))
ax[0].plot(t, me, color='#2c6fbb', label='mean of 110 sensors'); ax[0].plot(t, mn, color='#d9534f', label='weakest sensor')
ax[0].axhline(50 * 0, color='k', lw=.5); ax[0].set_ylim(0, 52); ax[0].set_xlabel('Simulated time (h)'); ax[0].set_ylabel('Battery energy (J)')
ax[0].set_title('Battery, 50 J start, chargers off'); ax[0].legend(fontsize=8)
ax[1].plot(t, en, color='#2c6fbb'); ax[1].set_ylim(0, 115); ax[1].set_xlabel('Simulated time (h)'); ax[1].set_ylabel('Operational sensors'); ax[1].set_title('Operational sensors (110/110 throughout)')
ax[2].plot(t, rss, color='#5b8c5a'); ax[2].set_ylim(0, max(rss) * 1.3); ax[2].set_xlabel('Simulated time (h)'); ax[2].set_ylabel('Controller RSS (MiB)'); ax[2].set_title('Controller memory')
for a in ax: a.grid(alpha=.3)
fig.suptitle('Complete 21,600 s persistent ns-3 battery validation (heuristic, seed 98101): 0 J unserved, cumulative PDR 99.99965 %', fontsize=10)
fig.tight_layout(); fig.savefig(C / 'graphs/g02-six-hour-battery-50j.png', dpi=300)
