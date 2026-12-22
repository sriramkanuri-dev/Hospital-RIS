"""Attribute ICU (beds 101-110) undelivered packets per 0.5 s tick to: ICU AP failure window,
association event window (2 s after assoc/deassoc), low uplink (mean data-frame RSSI < -79 dBm) or other."""
import json, sys, collections
for path in sys.argv[1:]:
    run = json.load(open(path.replace('.patients.jsonl', '.json')))
    fails = [(e['time_s'], e['ap']) for e in run['dynamic_scenario'].get('ap_failure_events', []) if e.get('ward') == 11]
    windows = []; down = {}
    for e in run['dynamic_scenario'].get('ap_failure_events', []):
        if e.get('ward') != 11: continue
        if e['event'] == 'failed': down[e['ap']] = e['time_s']
        else: windows.append((down.pop(e['ap'], 0.), e['time_s']))
    windows += [(t, 1e9) for t in down.values()]
    cats = collections.Counter(); prev = {}; until = collections.defaultdict(lambda: -1.)
    for line in open(path):
        r = json.loads(line); pid = r['patient_id']
        if pid <= 100: continue
        p = prev.get(pid); prev[pid] = r; t = r['time_s']
        if not p: continue
        if r['assoc_events'] > p['assoc_events'] or r['deassoc_events'] > p['deassoc_events']: until[pid] = t + 2.
        lost = max(0, (r['generated_total'] - p['generated_total']) - (r['received_total'] - p['received_total']))
        if not lost: continue
        n = r.get('sinr_samples_delta') or 0
        rssi = r['rx_signal_dbm_sum_delta'] / n if n else None
        if any(a <= t <= b + 2. for a, b in windows): cats['icu_ap_failure'] += lost
        elif t <= until[pid]: cats['association_event'] += lost
        elif rssi is None or rssi < -79.: cats['low_uplink_or_no_decode'] += lost
        else: cats['other'] += lost
    print(path.split('/')[-1], dict(cats), 'icu_failures', len([w for w in windows]))
