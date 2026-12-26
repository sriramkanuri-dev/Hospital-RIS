"""Paired analysis of the matched controller comparison (same seeds, ticks, TPC and energy settings)."""
import json, math, sys
from pathlib import Path
import numpy as np
from scipy import stats
EVID = Path(__file__).resolve().parents[1]
NAME = sys.argv[1] if len(sys.argv) > 1 else 'controller-comparison'
RUNS = EVID / 'runs' / NAME
CONTROLLERS = ('fixed', 'heuristic', 'mahdrl')
METRICS = {'pdr': 'PDR', 'priority_weighted_aoi_s': 'priority-weighted AoI (s)', 'mean_aoi_s': 'mean AoI (s)',
           'maximum_peak_aoi_s': 'maximum peak AoI (s)', 'worst_patient_pdr': 'worst-patient PDR',
           'generated': 'generated packets', 'energy_per_rx_uj': 'sensor energy per delivered packet (uJ)',
           'battery_final_min_j': 'minimum final battery (J)', 'mean_tx_power_ratio': 'mean TX power ratio'}
rows = {}
for path in sorted(RUNS.glob('*-seed*.json')):
    if path.name.endswith('-live.json'): continue
    d = json.loads(path.read_text())
    rows.setdefault(d['controller'], {})[d['seed']] = {
        **{k: d[k] for k in ('pdr', 'priority_weighted_aoi_s', 'mean_aoi_s', 'maximum_peak_aoi_s', 'worst_patient_pdr',
                             'generated', 'received', 'mean_tx_power_ratio', 'wall_s', 'python_peak_rss_mib')},
        'energy_per_rx_uj': d['energy']['sensor_energy_per_received_packet_uj'],
        'battery_final_min_j': d['energy']['battery_final_min_j'],
        'intervals': sorted(set(round(v, 4) for v in d['final_intervals_s'].values())),
        'codes': d['final_ris_codes']}
seeds = sorted(set.intersection(*(set(rows[c]) for c in CONTROLLERS)))
summary = {'runs': NAME, 'seeds': seeds, 'duration_s': 120, 'tick_s': 1, 'per_controller': {}, 'paired': {}}
for c in CONTROLLERS:
    summary['per_controller'][c] = {m: {'mean': float(np.mean([rows[c][s][m] for s in seeds])),
                                        'sd': float(np.std([rows[c][s][m] for s in seeds], ddof=1)),
                                        'min': float(np.min([rows[c][s][m] for s in seeds])),
                                        'max': float(np.max([rows[c][s][m] for s in seeds]))} for m in METRICS}
    summary['per_controller'][c]['per_seed'] = {s: rows[c][s] for s in seeds}
for base in ('fixed', 'heuristic'):
    for m in METRICS:
        diff = np.array([rows['mahdrl'][s][m] - rows[base][s][m] for s in seeds])
        n = len(diff); mean = float(diff.mean()); sd = float(diff.std(ddof=1)) if n > 1 else 0.
        half = float(stats.t.ppf(.975, n - 1) * sd / math.sqrt(n)) if n > 1 and sd > 0 else 0.
        try: p = float(stats.wilcoxon(diff, zero_method='zsplit').pvalue) if np.any(diff) else 1.
        except ValueError: p = float('nan')
        summary['paired'][f'mahdrl_minus_{base}:{m}'] = {'mean_difference': mean, 'ci95': [mean - half, mean + half],
                                                         'wilcoxon_p': p, 'n_seeds': n,
                                                         'mahdrl_better_seeds': int(np.sum(diff > 0) if m in ('pdr', 'worst_patient_pdr', 'battery_final_min_j') else np.sum(diff < 0))}
(EVID / 'metrics').mkdir(exist_ok=True)
(EVID / f'metrics/{NAME}.json').write_text(json.dumps(summary, indent=2))
for c in CONTROLLERS:
    pc = summary['per_controller'][c]
    print(f"{c:9s} PDR {100*pc['pdr']['mean']:.4f}% (min {100*pc['pdr']['min']:.4f})  wAoI {1000*pc['priority_weighted_aoi_s']['mean']:.2f} ms "
          f"(sd {1000*pc['priority_weighted_aoi_s']['sd']:.2f})  peak {1000*pc['maximum_peak_aoi_s']['mean']:.0f} ms  gen {pc['generated']['mean']:.0f}  "
          f"E/pkt {pc['energy_per_rx_uj']['mean']:.1f} uJ  minB {pc['battery_final_min_j']['mean']:.3f} J")
for key in ('pdr', 'priority_weighted_aoi_s', 'energy_per_rx_uj', 'generated'):
    for base in ('fixed', 'heuristic'):
        r = summary['paired'][f'mahdrl_minus_{base}:{key}']
        print(f"MAHDRL - {base:9s} {key:24s} diff {r['mean_difference']:+.6g}  95% CI [{r['ci95'][0]:+.6g}, {r['ci95'][1]:+.6g}]  Wilcoxon p={r['wilcoxon_p']:.3f}  better on {r['mahdrl_better_seeds']}/{r['n_seeds']} seeds")
print('MAHDRL final intervals per seed:', {s: rows['mahdrl'][s]['intervals'] for s in seeds})
print('heuristic final intervals per seed:', {s: rows['heuristic'][s]['intervals'] for s in seeds})
