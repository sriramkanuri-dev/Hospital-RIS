"""Collect the idle-machine performance measurements into metrics/performance-summary.json."""
import csv, json
from pathlib import Path
import numpy as np
EVID = Path(__file__).resolve().parents[1]; MET = EVID / 'metrics'; RUNS = EVID / 'runs'
J = lambda p: json.loads(Path(p).read_text())
rows = []


def add(label, measure, simulated_s, extra=None):
    m = J(measure)
    rows.append({'label': label, 'simulated_s': simulated_s, 'wall_s': m['wall_s'], 'cpu_s': m['cpu_total_s'],
                 'mean_cores_busy': m['mean_cores_busy'], 'peak_rss_mib': m['peak_sampled_tree_rss_mib'],
                 'peak_single_process_rss_mib': m['peak_single_process_rss_mib'], 'exit_code': m['exit_code'],
                 'simulated_s_per_wall_s': simulated_s / m['wall_s'], **(extra or {})})


scaling = J(MET / 'perf-ns3-scaling.json')['rows']
r8 = next(r for r in scaling if r['duration_s'] == 8 and abs(r['interval_s'] - .25) < 1e-9)
rows.append({'label': 'Epoch-mode ns-3, 3 groups sequential, 8 s', 'simulated_s': 8., 'wall_s': r8['python_plus_ns3_wall_s'],
             'cpu_s': r8['ns3_cpu_s_sum'], 'mean_cores_busy': r8['ns3_cpu_s_sum'] / r8['python_plus_ns3_wall_s'],
             'peak_rss_mib': r8['ns3_peak_rss_mib'], 'peak_single_process_rss_mib': r8['ns3_peak_rss_mib'], 'exit_code': 0,
             'simulated_s_per_wall_s': 8. / r8['python_plus_ns3_wall_s']})
add('Epoch closed loop, heuristic, 25 x 2 s', MET / 'perf/closed-loop-heuristic-25x2s.json', 50.)
add('Epoch closed loop, MAHDRL, 10 x 2 s', MET / 'perf/closed-loop-mahdrl-10x2s.json', 20.)
P = MET / 'perf-persistent'
add('Persistent hospital, fixed, 1 s ticks, 120 s', P / 'persistent-fixed-120s-tick1.json', 120.)
add('Persistent hospital, fixed, 10 s ticks, 600 s', P / 'persistent-fixed-600s-tick10.json', 600.)
add('Persistent hospital, MAHDRL, 1 s ticks, 120 s', P / 'persistent-mahdrl-120s-tick1.json', 120.)
add('Persistent hospital, 0.05 s sampling, 120 s', P / 'persistent-fixed-120s-interval50ms.json', 120.,
    {'pdr': J(RUNS / 'perf-persistent/persistent-fixed-120s-interval50ms.json')['pdr']})
add('Python model, fair scheduler, 32 s', MET / 'perf/python-fair-32s.json', 32.)


def growth_per_epoch(samples, epochs, wall):
    t, rss = [], []
    with open(samples, newline='') as f:
        for r in csv.DictReader(f):
            keys = [k for k in r if 'rss' in k.lower()]
            t.append(float(r.get('t_s') or r.get('elapsed_s') or r[next(iter(r))])); rss.append(float(r[keys[0]]) / (2 ** 20 if 'bytes' in keys[0] else 1))
    t, rss = np.array(t), np.array(rss); keep = t > 5
    slope = np.polyfit(t[keep], rss[keep], 1)[0]
    return float(slope), float(slope * wall / epochs)


cl = J(MET / 'perf/closed-loop-heuristic-25x2s.json')
slope_s, per_epoch = growth_per_epoch(MET / 'perf/closed-loop-heuristic-25x2s-samples.csv', 25, cl['wall_s'])
earlier = {'source': 'SMOKE_TEST_PERFORMANCE_REPORT.docx (earlier session, original code; raw files later overwritten by Nemotron)',
           'epoch_ns3_8s_wall_s': 4.54, 'closed_loop_25x2s_wall_s': 41.1, 'closed_loop_25x2s_peak_rss_mib': 120,
           'closed_loop_rss_growth_mib_per_epoch': .41, 'python_fair_32s_wall_s': 1.71}
summary = {'machine': '16 logical CPUs, idle apart from the measured job', 'rows': rows,
           'epoch_closed_loop_rss_growth': {'mib_per_wall_s': slope_s, 'mib_per_epoch': per_epoch},
           'earlier_session_reference': earlier,
           'note': (f'Epoch closed-loop memory now grows {per_epoch:.3f} MiB per epoch (earlier 0.41 MiB per epoch, before the '
                    'streaming AoI accumulator). Persistent runs report the whole hospital; wall time includes Python control.')}
(MET / 'performance-summary.json').write_text(json.dumps(summary, indent=2))
for r in rows: print(f"{r['label']:50s} wall {r['wall_s']:7.1f} s  cpu {r['cpu_s']:7.1f} s  cores {r['mean_cores_busy']:.2f}  rss {r['peak_rss_mib']:6.0f} MiB  speed {r['simulated_s_per_wall_s']:.2f}x")
print(summary['note'])
