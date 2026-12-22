"""Task 9 diagnosis: do ICU peak windows start at a tick where the ward-11 RIS code changed?
Usage: ris_coincidence.py <trace-arm> <plain-arm>  (uses <trace-arm>-peak-windows.jsonl and <plain-arm>-<seed>.raw-icu.jsonl)."""
import json, sys, collections
trace, plain = sys.argv[1:3]
out = {'arm': plain, 'peaks': []}
for seed in (97301, 97302, 97303):
    code, ap = {}, collections.defaultdict(dict)
    for line in open(f'{plain}-{seed}.raw-icu.jsonl'):
        r = json.loads(line); c = r.get('applied_ris_codes') or {}
        code[r['time_s']] = c.get('11', c.get(11)); ap[r['time_s']][r['patient_id']] = r.get('ap_id')
    ticks = sorted(code)
    changes = {t for a, t in zip(ticks, ticks[1:]) if code[a] is not None and code[t] != code[a]}  # applied at action a, visible at t
    out.setdefault('base_rate', {})[seed] = len(changes) / max(1, len(ticks) - 1)
    for line in open(f'{trace}-peak-windows.jsonl'):
        w = json.loads(line)
        if w['seed'] != seed: continue
        start = w['segments'][0][0]
        # failure-onset tick: first controller action at or after the last delivered generation
        onset = [t for t in ticks if start - 1e-9 <= t - 0.5 <= start + 0.5]
        a = onset[0] - 0.5 if onset else None; vis = onset[0] if onset else None
        changed = vis in changes
        out['peaks'].append(dict(seed=seed, patient=w['patient_id'], peak_s=round(w['peak_s'], 3), window_start=round(start, 3),
            onset_action_s=a, ris_changed_at_onset=changed, code_before=code.get(a), code_after=code.get(vis),
            ap_before=ap.get(a, {}).get(w['patient_id']), ap_after=ap.get(vis, {}).get(w['patient_id'])))
p = out['peaks']; out['coincident'] = sum(x['ris_changed_at_onset'] for x in p); out['n'] = len(p)
out['coincident_over_500ms'] = sum(x['ris_changed_at_onset'] for x in p if x['peak_s'] > .5)
out['n_over_500ms'] = sum(x['peak_s'] > .5 for x in p)
json.dump(out, open(f'{plain}-ris-coincidence.json', 'x'), indent=1)
print({k: v for k, v in out.items() if k != 'peaks'})
for x in p: print(x)
