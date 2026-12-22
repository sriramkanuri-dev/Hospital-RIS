"""Paired held-out statistics per statistics/PROTOCOL.json. Usage: analyze_heldout.py RAW_DIR OUT.json"""
import json, math, sys
from pathlib import Path
import numpy as np
from scipy import stats
sys.path.insert(0, str(Path(__file__).parent))
from summarize import summary

raw, out = Path(sys.argv[1]), Path(sys.argv[2])
proto = json.loads((Path(__file__).parents[1] / 'statistics/PROTOCOL.json').read_text())
seeds, arms = proto['evaluation_seeds'], list(proto['arms'])
rows = {a: {} for a in arms}
for a in arms:
    for s in seeds:
        p = raw / f'{a}-s{s}.json'
        if p.is_file():
            rows[a][s] = summary(p)
metrics = ['icu_pdr', 'icu_max_inst_aoi_ms', 'icu_mean_aoi_ms', 'weighted_aoi_ms', 'worst_patient_mean_aoi_ms',
           'hospital_pdr', 'hospital_max_inst_aoi_ms', 'worst_patient_pdr', 'mean_sensor_power_mw',
           'max_sensor_power_mw', 'mac_final_failures', 'handover_confirmations', 'starved_patients']
rng = np.random.default_rng(20261213)

def cp(k, n, a=.05):
    lo = stats.beta.ppf(a / 2, k, n - k + 1) if k > 0 else 0.
    hi = stats.beta.ppf(1 - a / 2, k + 1, n - k) if k < n else 1.
    return float(lo), float(hi)

res = {'protocol': proto, 'arms': {}, 'paired_vs_heuristic': {}}
for a in arms:
    r = rows[a]
    if not r: continue
    entry = {'n_seeds': len(r)}
    for m in metrics:
        v = np.array([r[s][m] for s in sorted(r)], float)
        entry[m] = {'mean': float(v.mean()), 'sd': float(v.std(ddof=1)) if len(v) > 1 else 0., 'min': float(v.min()), 'max': float(v.max())}
    # pooled ICU PDR (packets) with Clopper-Pearson, plus seed-cluster bootstrap
    files = [json.loads((raw / f'{a}-s{s}.json').read_text()) for s in sorted(r)]
    gen = [sum(p['generated'] for p in f['per_patient'] if p['ward'] == 11) for f in files]
    rec = [sum(p['received'] for p in f['per_patient'] if p['ward'] == 11) for f in files]
    G, R = sum(gen), sum(rec); lo, hi = cp(R, G)
    boot = []
    for _ in range(10000):
        idx = rng.integers(0, len(gen), len(gen)); boot.append(sum(rec[i] for i in idx) / sum(gen[i] for i in idx))
    entry['icu_pooled'] = {'generated': G, 'received': R, 'lost': G - R, 'pdr': R / G, 'clopper_pearson_95': [lo, hi],
                           'cluster_bootstrap_95': [float(np.percentile(boot, 2.5)), float(np.percentile(boot, 97.5))],
                           'supports_99_99': lo >= .9999}
    hg = sum(f['generated'] for f in files); hr = sum(f['received'] for f in files)
    entry['hospital_pooled'] = {'generated': hg, 'received': hr, 'pdr': hr / hg, 'clopper_pearson_95': list(cp(hr, hg))}
    res['arms'][a] = entry
base = rows.get('heuristic', {})
for a in arms:
    if a == 'heuristic' or not rows[a]: continue
    common = sorted(set(rows[a]) & set(base)); comp = {}
    for m in metrics:
        x = np.array([rows[a][s][m] for s in common]); y = np.array([base[s][m] for s in common]); d = x - y
        if np.allclose(d, 0):
            comp[m] = {'mean_diff': 0., 'ci95': [0., 0.], 'wilcoxon_p': 1., 'cohen_dz': 0., 'identical': True}; continue
        bs = [d[rng.integers(0, len(d), len(d))].mean() for _ in range(10000)]
        try: p = float(stats.wilcoxon(x, y, zero_method='wilcox', method='exact' if len(d) <= 25 else 'auto').pvalue)
        except ValueError: p = 1.
        sd = d.std(ddof=1)
        comp[m] = {'mean_diff': float(d.mean()), 'ci95': [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))],
                   'wilcoxon_p': p, 'cohen_dz': float(d.mean() / sd) if sd > 0 else None, 'n': len(d)}
    res['paired_vs_heuristic'][a] = comp
# predefined superiority rule for MAHDRL arms
for a in ('mahdrl-best', 'mahdrl-latest'):
    c = res['paired_vs_heuristic'].get(a)
    if not c: continue
    hb = res['arms']['heuristic']
    aoi = c['weighted_aoi_ms']; pdr = c['icu_pdr']
    aoi_win = aoi['ci95'][1] < 0 and aoi['wilcoxon_p'] < .05 and -aoi['mean_diff'] >= .05 * hb['weighted_aoi_ms']['mean']
    pdr_win = pdr['ci95'][0] > 0 and pdr['wilcoxon_p'] < .05 and pdr['mean_diff'] >= 1e-4
    worse = any(c[m]['wilcoxon_p'] < .05 and ((c[m]['mean_diff'] > 0) if m not in ('icu_pdr', 'hospital_pdr') else (c[m]['mean_diff'] < 0))
                for m in ('icu_pdr', 'icu_max_inst_aoi_ms', 'weighted_aoi_ms', 'hospital_pdr', 'mean_sensor_power_mw'))
    res['paired_vs_heuristic'][a]['superiority_rule_met'] = bool((aoi_win or pdr_win) and not worse)
out.write_text(json.dumps(res, indent=1, default=float))
for a, e in res['arms'].items():
    print(f"{a:15s} n={e['n_seeds']} ICU {e['icu_pooled']['received']}/{e['icu_pooled']['generated']} pdr={e['icu_pooled']['pdr']:.6f} CP={e['icu_pooled']['clopper_pearson_95'][0]:.6f} "
          f"ICUmax={e['icu_max_inst_aoi_ms']['max']:.0f}ms wAoI={e['weighted_aoi_ms']['mean']:.1f} hospPDR={e['hospital_pooled']['pdr']:.5f} P={e['mean_sensor_power_mw']['mean']:.3f}/{e['max_sensor_power_mw']['max']:.3f}mW HO={e['handover_confirmations']['mean']:.1f}")
for a, c in res['paired_vs_heuristic'].items():
    print(a, 'superiority' , c.get('superiority_rule_met'), {m: (round(c[m]['mean_diff'], 5), round(c[m]['wilcoxon_p'], 4)) for m in ('weighted_aoi_ms', 'icu_pdr', 'icu_max_inst_aoi_ms', 'mean_sensor_power_mw')})
