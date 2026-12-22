"""Tabulate the matched multi-seed check. Usage: .venv/bin/python multiseed_table.py <out-dir>"""
import json, sys
from pathlib import Path
O = Path(sys.argv[1]); rows = []
for label in ('before', 'after'):
    for run in sorted((O / f'multiseed-{label}').glob('*-seed*')):
        if not run.is_dir(): continue
        for d in sorted(run.glob('rate-*')):
            c = json.load(open(d / 'comparison.json'))
            for pid, v in c.items():
                first = min(v['delivered_receive_times']['python'], default=float('inf'))
                after = [m for m in v['per_tick']['mismatches'] if m['t'] > first + 1e-9]
                gp = v['delivered_generation_times']['python']; gn = [g for g in v['delivered_generation_times']['ns3'] if g > 0]
                rp = [t for t, g in zip(v['delivered_receive_times']['python'], v['delivered_generation_times']['python']) if g > 0]
                rn = [t for t, g in zip(v['delivered_receive_times']['ns3'], v['delivered_generation_times']['ns3']) if g > 0]
                step = lambda t: int(round(t / .05, 6) // 1)
                rows.append(dict(binary=label, run=run.name, rate=d.name, patient=pid,
                    gen=(v['generated']['python'], v['generated']['ns3']),
                    received_excl_startup=(v['delivered']['python'], len(gn)),
                    delivered_generation_equal=gp == gn,
                    delivered_step_equal=[step(t) for t in rp] == [step(t) for t in rn],
                    max_receive_dt_ms=round(1000 * max((abs(a - b) for a, b in zip(rp, rn)), default=0), 3),
                    tick_mismatch_after_first_delivery=len(after),
                    discarded_py=v['dropped']['python_discarded'],
                    dropped_superseded_ns3=v['dropped']['ns3_service_queue_dropped'] + v['dropped']['ns3_service_superseded'],
                    queued_end=(v['queued_at_end']['python'], v['queued_at_end']['ns3']),
                    python_failed=v['mac']['python_failed_attempts'], ns3_mac_final=v['mac']['ns3_mac_final_failed'],
                    ns3_retries=v['mac']['ns3_retries'], ns3_injected=v['mac'].get('ns3_test_injected_drops'),
                    late=(v['deadline']['delivered_late']['python'], v['deadline']['delivered_late']['ns3'])))
(O / 'multiseed-table.json').write_text(json.dumps(rows, indent=1))
for label in ('before', 'after'):
    r = [x for x in rows if x['binary'] == label]
    print(label, 'cases', len(r), 'gen_equal', sum(x['gen'][0] == x['gen'][1] for x in r),
          'deliv_gen_equal', sum(x['delivered_generation_equal'] for x in r),
          'deliv_step_equal', sum(x['delivered_step_equal'] for x in r),
          'received_equal', sum(x['received_excl_startup'][0] == x['received_excl_startup'][1] for x in r),
          'queued_end_equal', sum(x['queued_end'][0] == x['queued_end'][1] for x in r),
          'ticks_clean_after_first', sum(x['tick_mismatch_after_first_delivery'] == 0 for x in r),
          'max_dt_ms', max(x['max_receive_dt_ms'] for x in r),
          'py_failed', sum(x['python_failed'] for x in r), 'ns3_mac_final', sum(x['ns3_mac_final'] for x in r),
          'ns3_retries', sum(x['ns3_retries'] for x in r), 'late', sum(x['late'][0] for x in r), sum(x['late'][1] for x in r))
bad = [x for x in rows if x['binary'] == 'after' and not (x['delivered_generation_equal'] and x['delivered_step_equal'] and x['tick_mismatch_after_first_delivery'] == 0)]
print('after non-matching cases:', json.dumps(bad, indent=0)[:3000])
