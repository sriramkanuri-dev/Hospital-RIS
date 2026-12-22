import csv,json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
run=Path(__file__).resolve().parents[1]
j=json.loads((run/'raw-results/repeated-roaming-stress.json').read_text())
s=j['station']; rows=list(csv.DictReader(Path(j['packet_events_csv']).open()))
pid=str(j['patient_id']);rows=[r for r in rows if r['patient_id']==pid]
cut=float(j['controller_confirmations'][-1]['time_s'])
post=[r for r in rows if float(r['generation_s'])>=cut]
g=sum(r['event']=='generated' for r in post);rx=sum(r['event']=='received' for r in post)
summary={'seed':j['seed'],'simulated_duration_s':j['duration_s'],
 'handovers_confirmed':s['handover_confirmations'],'disassociation_acks':s['disassociation_frames_acked'],
 'old_ap_aid_releases':s['old_ap_association_releases'],'handover_rejections':s['handover_rejections'],
 'generated_total':s['generated'],'received_total':s['received'],'aggregate_pdr':s['received']/s['generated'],
 'final_confirmed_association_time_s':cut,'packets_generated_after_final_association':g,
 'packets_received_after_final_association':rx,'post_final_association_pdr':rx/g if g else None,
 'interpretation':'AID exhaustion stress only; rapid roaming losses are retained and aggregate PDR is not a hospital performance benchmark.'}
(run/'raw-results/a_id-exhaustion-stress-summary.json').write_text(json.dumps(summary,indent=2)+'\n')
with (run/'raw-results/a_id-exhaustion-stress-summary.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=summary.keys());w.writeheader();w.writerow(summary)
names=['Confirmed\nhandovers','Disassociation\nMAC ACKs','Old-AP AID\nreleases']
vals=[s['handover_confirmations'],s['disassociation_frames_acked'],s['old_ap_association_releases']]
fig,ax=plt.subplots(figsize=(7.3,4.4),layout='constrained')
bars=ax.bar(names,vals,color=['#4976a8','#48a078','#8756a0'])
ax.set_ylabel('Count');ax.set_title('AID release remains correct beyond the former exhaustion threshold')
ax.grid(axis='y',alpha=.2)
for b,v in zip(bars,vals):ax.text(b.get_x()+b.get_width()/2,v+45,str(v),ha='center')
ax.text(.99,.92,f"Post-final-roam service: {rx}/{g} packets received\nAggregate PDR includes transition losses: {summary['aggregate_pdr']:.1%}",
        transform=ax.transAxes,ha='right',va='top',fontsize=9,bbox={'facecolor':'white','alpha':.85,'edgecolor':'#cccccc'})
fig.savefig(run/'graphs/a_id-exhaustion-stress.png',dpi=300,bbox_inches='tight')
print(json.dumps(summary,indent=2))
