from pathlib import Path
import json, csv
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
OUT=Path(__file__).resolve().parent
plt.rcParams.update({'font.size':11})
fig,axes=plt.subplots(1,2,figsize=(10,4),layout='constrained')
rates=[0,512,2048]
before=[json.loads((OUT/'service-before'/str(r)/'result.json').read_text())['received'] for r in rates]
after=[json.loads((OUT/'service-paired-oracle'/str(r)/'result.json').read_text())['received'] for r in rates]
x=np.arange(3)
axes[0].bar(x-.18,before,.36,label='Prior executable')
axes[0].bar(x+.18,after,.36,label='Queued service')
axes[0].set_xticks(x,[str(r) for r in rates]);axes[0].set_xlabel('Service allocation per patient (bit/s)')
axes[0].set_ylabel('Packets received (2 patients, 6 s)');axes[0].legend(frameon=False)
data=list(csv.DictReader((OUT/'ris-geometry-scores.csv').open()))
unique=[r for r in data if r['code']=='0']
for label,key,offset in [('Learned','learned_code',-.18),('Geometry','geometry_code',.18)]:
    counts=[sum(int(r[key])==c for r in unique) for c in range(12)]
    axes[1].bar(np.arange(12)+offset,counts,.36,label=label)
axes[1].set_xlabel('Selected phase code');axes[1].set_ylabel('Ward/geometry cases');axes[1].legend(frameon=False)
fig.savefig(OUT/'service-and-ris-diagnostics.png',dpi=300);plt.close(fig)
rf=list(csv.DictReader((OUT/'rf-patient-bounds.csv').open()))
fig,ax=plt.subplots(figsize=(8,4),layout='constrained')
for field,label in [('demand_w','Modeled consumption'),('rf_w_best_individual_code','Incident RF, optimistic best code'),('stored_w_full_duty_upper','Stored DC, nonlinear calibration')]:
    ax.semilogy([int(r['patient_id']) for r in rf],[max(float(r[field]),1e-25) for r in rf],label=label)
ax.set_xlabel('Patient ID');ax.set_ylabel('Power (W)');ax.legend(frameon=False)
ax.set_title('One 4 W charger and shared passive RIS per ward; optimistic full duty')
fig.savefig(OUT/'rf-neutrality-bounds.png',dpi=300);plt.close(fig)
