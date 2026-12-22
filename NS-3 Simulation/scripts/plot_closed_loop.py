#!/usr/bin/env python3
"""Plot epoch telemetry from measured closed-loop JSON files (PNG, 300 DPI)."""
from pathlib import Path
import json,sys
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[1]
files=[Path(x) for x in sys.argv[2:]] or sorted((ROOT/'results/closed-loop').glob('heuristic-seed*.json'))
rows=[]
for path in files:
 d=json.loads(path.read_text());rows.append((path.stem,d['epochs']))
if not rows:raise SystemExit('No closed-loop results to plot')
out=ROOT/'graphs';out.mkdir(parents=True,exist_ok=True)
series=[('pdr','Packet delivery ratio (%)',lambda r:100*r['aoi']['pdr']),
        ('aoi','Priority-weighted mean AoI (ms)',lambda r:1000*r['aoi']['priority_weighted_mean_aoi_s']),
        ('battery','Net battery energy per control epoch (J)',lambda r:r['energy']['net_energy_j'])]
for name,label,get in series:
 fig,ax=plt.subplots(figsize=(7.2,4.4))
 for run,epochs in rows:ax.plot([x['epoch']+1 for x in epochs],[get(x) for x in epochs],marker='o',label=run)
 ax.set_xlabel('Controller epoch');ax.set_ylabel(label);ax.grid(alpha=.25);ax.legend(fontsize=7);fig.tight_layout()
 fig.savefig(out/f'closed-loop-{name}.png',dpi=300,bbox_inches='tight');plt.close(fig)
manifest={'inputs':[str(p.resolve()) for p in files],'figures':[str((out/f'closed-loop-{n}.png').resolve()) for n,_,_ in series],'dpi':300}
(out/'closed-loop-manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(f'Wrote {len(series)} PNG plots from {len(rows)} measured closed-loop runs')
