#!/usr/bin/env python3
"""Create PNG-only 300-DPI plots from stored measured run JSON."""
import json,sys
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'graphs';OUT.mkdir(exist_ok=True)
files=[Path(x) for x in sys.argv[1:]] or sorted((ROOT/'results').glob('*.json'))
rows=[]
for f in files:
 try:
  d=json.loads(f.read_text());
  if 'pdr' in d:rows.append((f.stem,d))
 except (OSError,json.JSONDecodeError):pass
if not rows:raise SystemExit('No measured JSON result with PDR found; run a simulation first.')
labels=[x[0] for x in rows];pdr=[100*x[1]['pdr'] for x in rows];goodput=[x[1].get('goodput_bps',x[1].get('mean_goodput_bps',0)) for x in rows]
energy=[x[1].get('net_battery_energy_j',x[1].get('paired_python_energy_ledger',{}).get('net_battery_energy_j')) for x in rows]
for name,values,ylabel,title in [('pdr',pdr,'Packet delivery ratio (%)','Measured packet delivery ratio'),('goodput',goodput,'Goodput (bit/s)','Measured application goodput'),('net-energy',[0 if v is None else v for v in energy],'Net battery energy over run (J)','Python-model net battery energy (negative means discharge)')]:
 fig,ax=plt.subplots(figsize=(max(7,len(labels)*1.1),4.5));bars=ax.bar(labels,values,color='#167d91');ax.set_ylabel(ylabel);ax.set_title(title);ax.tick_params(axis='x',rotation=25);ax.grid(axis='y',alpha=.25)
 for bar,v in zip(bars,values):ax.text(bar.get_x()+bar.get_width()/2,bar.get_height(),f'{v:.3g}',ha='center',va='bottom',fontsize=8)
 fig.tight_layout();fig.savefig(OUT/f'{name}.png',dpi=300,bbox_inches='tight');plt.close(fig)
(OUT/'plot-manifest.json').write_text(json.dumps({'files':[str((OUT/f'{x}.png').resolve()) for x in ('pdr','goodput','net-energy')],'inputs':[str((ROOT/'results'/f'{name}.json').resolve()) for name,_ in rows],'dpi':300},indent=2)+'\n')
print(f'wrote 300-DPI PNG graphs from {len(rows)} result files to {OUT}')
