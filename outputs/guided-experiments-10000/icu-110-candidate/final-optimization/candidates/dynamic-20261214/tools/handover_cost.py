"""Calibrate the cost of one confirmed AP change in persistent ns-3 from held-out patient traces.
For every handover/deassociation event, the following WIN seconds are a 'handover window'. The excess
undelivered packets per event = (loss rate in windows - loss rate elsewhere) * window patient-ticks / events.
The equivalent transmission interruption = excess packets * mean generation interval in windows."""
import json, sys, glob, collections
from pathlib import Path
WIN = float(sys.argv[1]); files = sys.argv[2:]
ev = 0; wt = ot = 0; wl = ol = 0; wg = og = 0
for path in files:
    prev = {}; until = collections.defaultdict(lambda: -1.)
    for line in open(path):
        r = json.loads(line); pid = r['patient_id']; t = r['time_s']; p = prev.get(pid); prev[pid] = r
        if not p or t < 2.: continue
        if r['assoc_events'] > p['assoc_events'] or r['deassoc_events'] > p['deassoc_events']:
            ev += 1; until[pid] = t + WIN
        g = r['generated_total'] - p['generated_total']; lost = max(0, g - (r['received_total'] - p['received_total']))
        if t <= until[pid]: wt += 1; wl += lost; wg += g
        else: ot += 1; ol += lost; og += g
rate_w, rate_o = wl / max(1, wt), ol / max(1, ot)
excess = (rate_w - rate_o) * wt / max(1, ev)
interval = .5 * wt / max(1, wg)   # seconds per generated packet in windows (0.5 s ticks)
out = {'files': len(files), 'window_s': WIN, 'association_events': ev, 'loss_per_tick_window': rate_w,
       'loss_per_tick_elsewhere': rate_o, 'excess_lost_packets_per_event': excess,
       'mean_generation_interval_s': interval, 'equivalent_interruption_s': excess * interval}
print(json.dumps(out, indent=1))
