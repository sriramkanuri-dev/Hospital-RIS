"""Dynamic-scenario summary: the static acceptance metrics plus handover classes and scenario events.
Usage: dyn_summarize.py RUN.json [...] [--csv out.csv]"""
import csv, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from summarize import summary as base_summary

def summary(path):
    row = base_summary(path)
    d = json.loads(Path(path).read_text())
    ch = d.get('ap_changes') or {}
    log = d.get('ap_change_log') or []
    ds = d.get('dynamic_scenario') or {}
    row.update({
        'ap_changes_startup': ch.get('startup', 0), 'ap_changes_forced': ch.get('forced', 0),
        'ap_changes_discretionary': ch.get('discretionary', 0),
        'icu_ap_changes_discretionary': sum(1 for e in log if e['kind'] == 'discretionary' and e['patient_id'] > 100),
        'watchdog_reassociations': d.get('watchdog_reassociations', 0),
        'ap_failures': sum(1 for e in ds.get('ap_failure_events', []) if e['event'] == 'failed'),
        'escalations': sum(1 for e in ds.get('escalation_events', []) if e['event'] == 'escalated'),
    })
    return row

if __name__ == '__main__':
    args = sys.argv[1:]; out = None
    if '--csv' in args:
        i = args.index('--csv'); out = args[i + 1]; del args[i:i + 2]
    rows = [summary(a) for a in args]
    keys = list(rows[0])
    if out:
        with open(out, 'w', newline='') as f:
            w = csv.DictWriter(f, keys); w.writeheader(); w.writerows(rows)
    for k in keys:
        print(f'{k:30s}' + ''.join(f'{(f"{r[k]:.6g}" if isinstance(r[k], float) else str(r[k]))[:20]:>22s}' for r in rows))
