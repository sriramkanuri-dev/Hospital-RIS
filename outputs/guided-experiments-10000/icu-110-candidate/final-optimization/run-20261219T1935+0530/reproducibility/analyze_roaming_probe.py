"""Summarize actual station packet rows around final confirmed roaming event."""
import csv,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
run=Path(__file__).resolve().parents[1]
result=json.loads((run/'raw-results/repeated-roaming-probe.json').read_text())
packet=Path(result['packet_events_csv']); rows=list(csv.DictReader(packet.open()))
pid=str(result['patient_id']); station=[r for r in rows if r['patient_id']==pid]
cut=float(result['controller_confirmations'][-1]['time_s'])
records=[]
for label,pred in [('Before final confirmed roam',lambda r:float(r['generation_s'])<cut),('After final confirmed roam',lambda r:float(r['generation_s'])>=cut)]:
    part=[r for r in station if pred(r)]
    g=sum(r['event']=='generated' for r in part); rx=sum(r['event']=='received' for r in part)
    records.append({'window':label,'generation_cut_s':cut,'generated':g,'received':rx,'lost_by_horizon':g-rx,'pdr':rx/g if g else None})
(run/'raw-results/repeated-roaming-window-summary.json').write_text(json.dumps({'patient_id':result['patient_id'],'cut_s':cut,'windows':records},indent=2)+'\n')
with (run/'raw-results/repeated-roaming-window-summary.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=records[0].keys());w.writeheader();w.writerows(records)
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
fig,ax=plt.subplots(figsize=(8,4.6),layout='constrained')
x=range(2); width=.34
ax.bar([i-width/2 for i in x],[r['generated'] for r in records],width,label='Generated',color='#4976a8')
ax.bar([i+width/2 for i in x],[r['received'] for r in records],width,label='Received',color='#48a078')
ax.set_xticks(list(x),[r['window'] for r in records]);ax.set_ylabel('Patient packets (count)')
ax.set_title('Actual packet service across six confirmed AP handovers (seed 4410)')
ax.legend(frameon=False);ax.grid(axis='y',alpha=.22)
for i,r in enumerate(records):
    ax.text(i, max(r['generated'],r['received'])+1, f"PDR {100*r['pdr']:.1f}%",ha='center',fontsize=9)
fig.text(.01,.005,'Two-bed roaming regression; packet losses during transition are retained. Post-roam window begins at last confirmed association (4.5 s).',fontsize=8)
fig.savefig(run/'graphs/repeated-roaming-packet-service.png',dpi=300,bbox_inches='tight')
print(json.dumps(records,indent=2))
