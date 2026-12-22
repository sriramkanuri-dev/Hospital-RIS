"""Task 9: classify each ICU peak by the controller's own CSI over the outage ticks.
Usage: classify_onsets.py <trace-arm> <diag-arm>. Reads <trace-arm>-peak-windows.jsonl and <diag-arm>-<seed>.assoc-diag.jsonl.
Per tick in the window (first tick >= window start .. last tick < delivery):
  A current AP predicted infeasible while another AP is feasible (stranded; residence-held if in_residence)
  B no AP predicted feasible (CSI-predicted outage)
  C current AP predicted feasible (failure not predicted by controller CSI)
  U unassociated at the decision tick."""
import json, sys, collections
trace, diag = sys.argv[1:3]
out = []
for seed in (97301, 97302, 97303):
    d = collections.defaultdict(dict)
    for line in open(f'{diag}-{seed}.assoc-diag.jsonl'):
        r = json.loads(line); d[r['patient_id']][r['time_s']] = r
    for line in open(f'{trace}-peak-windows.jsonl'):
        w = json.loads(line)
        if w['seed'] != seed: continue
        start, end = w['segments'][0][0], w['segments'][-1][1]
        cats = []
        for t in sorted(d[w['patient_id']]):
            if start - 1e-9 <= t < end:
                r = d[w['patient_id']][t]; ids = r['ap_ids']; f = r['feasible']
                if r['current_ap'] not in ids: c = 'U'
                elif f is None: c = '?'
                elif not f[ids.index(r['current_ap'])]: c = ('A-held' if r['in_residence'] and r['target_ap'] == r['current_ap'] else 'A') if any(f) else 'B'
                else: c = 'C'
                margin = r['predicted_rssi_dbm'][ids.index(r['current_ap'])] if r['current_ap'] in ids else None
                cats.append((t, c, r['code'], r['current_ap'], r['target_ap'], margin))
        out.append(dict(seed=seed, patient=w['patient_id'], peak_s=round(w['peak_s'], 3), start=round(start, 3), end=round(end, 3),
                        onset=cats[0][1] if cats else 'none', ticks=cats))
summary = dict(arm=diag, n=len(out), onset_counts=dict(collections.Counter(x['onset'] for x in out)),
               tick_counts=dict(collections.Counter(c[1] for x in out for c in x['ticks'])))
json.dump(dict(summary=summary, peaks=out), open(f'{diag}-onset-classification.json', 'x'), indent=1)
print(summary)
for x in out: print(x['seed'], x['patient'], x['peak_s'], x['onset'], [(c[0], c[1], c[2], c[3], c[4], c[5]) for c in x['ticks']])
