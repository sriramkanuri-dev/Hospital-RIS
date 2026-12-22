"""Classify every paired-field difference as start-up (before Python's first delivery) or other.
Usage: .venv/bin/python classify.py <deterministic-dir> [<deterministic-dir> ...]"""
import json, sys
from pathlib import Path
for root in map(Path, sys.argv[1:]):
    out = {}
    for d in sorted(root.glob('rate-*')):
        c = json.load(open(d / 'comparison.json'))
        for pid, v in c.items():
            first = min(v['delivered_receive_times']['python'], default=float('inf'))
            mm = v['per_tick']['mismatches']
            other = [m for m in mm if m['t'] > first + 1e-9]
            gp = [g for g in v['delivered_generation_times']['python']]
            gn = [g for g in v['delivered_generation_times']['ns3'] if g > 0]
            out[f'{d.name}/patient-{pid}'] = dict(
                tick_mismatches=len(mm), after_first_python_delivery=len(other), examples=other[:3],
                ticks_compared=v['per_tick']['compared'],
                delivered_generation_times_equal_excl_startup=gp == gn,
                python_discarded=v['dropped']['python_discarded'],
                ns3_dropped_plus_superseded=v['dropped']['ns3_service_queue_dropped'] + v['dropped']['ns3_service_superseded'],
                received=dict(python=v['delivered']['python'], ns3=v['delivered']['ns3']),
                queued_end=v['queued_at_end'], conservation=v['conservation'])
    (root / 'classification.json').write_text(json.dumps(out, indent=1))
    for k, v in out.items():
        print(root.name, k, {x: v[x] for x in ('tick_mismatches', 'after_first_python_delivery', 'ticks_compared', 'delivered_generation_times_equal_excl_startup', 'python_discarded', 'ns3_dropped_plus_superseded', 'received', 'queued_end', 'conservation')})
