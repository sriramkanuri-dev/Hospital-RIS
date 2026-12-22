from pathlib import Path
import csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
OUT=Path(__file__).resolve().parent
before=list(csv.DictReader((OUT/'seed-results.csv').open()))
after=list(csv.DictReader((OUT/'release-seed-results.csv').open()))
fig,axes=plt.subplots(1,2,figsize=(10,4),layout='constrained')
x=np.arange(3)
for ax,key,scale,label in [(axes[0],'icu_peak_s',1,'Maximum ICU AoI (s)'),(axes[1],'icu_mean_s',1000,'Mean ICU AoI (ms)')]:
 ax.bar(x-.18,[float(r[key])*scale for r in before],.36,label='Before')
 ax.bar(x+.18,[float(r[key])*scale for r in after],.36,label='Released STA scans')
 ax.set_xticks(x,[r['seed'] for r in before]);ax.set_xlabel('Development seed');ax.set_ylabel(label)
 ax.spines[['top','right']].set_visible(False)
axes[0].axhline(.5,color='black',ls='--',lw=1,label='500 ms target');axes[0].legend(frameon=False,fontsize=9)
fig.savefig(OUT/'matched-icu-comparison.png',dpi=300)
