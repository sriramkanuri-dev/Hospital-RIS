"""Paired held-out statistics per statistics/PROTOCOL.json. Usage: analyze_heldout.py RAW_DIR OUT.json"""
import json, math, sys
from pathlib import Path
import numpy as np
from scipy import stats
sys.path.insert(0, str(Path(__file__).parent))
from dyn_summarize import summary

raw, out = Path(sys.argv[1]), Path(sys.argv[2])
proto = json.loads((Path(__file__).parents[1] / 'HELDOUT_PROTOCOL.json').read_text())
seeds, arms = proto['heldout_seeds'], list(proto['arms'])
rows = {a: {} for a in arms}
for a in arms:
    for s in seeds:
        p = raw / f'{a}-s{s}.json'
        if p.is_file():
            rows[a][s] = summary(p)
metrics = ['icu_pdr', 'icu_max_inst_aoi_ms', 'weighted_aoi_ms', 'worst_patient_mean_aoi_ms',
           'hospital_pdr', 'hospital_max_inst_aoi_ms', 'worst_patient_pdr', 'mean_sensor_power_mw',
           'max_sensor_power_mw', 'mac_final_failures', 'handover_confirmations', 'starved_patients',
           'icu_mean_aoi_ms', 'ap_changes_discretionary', 'ap_changes_forced', 'icu_ap_changes_discretionary', 'watchdog_reassociations',
           'icu_lost']
rng = np.random.default_rng(20261214)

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
# predefined superiority rule (EVALUATION_PROTOCOL.json): Holm over 3 primary endpoints
prim = [('weighted_aoi_ms', -1), ('icu_max_inst_aoi_ms', -1), ('icu_pdr', +1)]
for a, c in res['paired_vs_heuristic'].items():
    hb = res['arms']['heuristic']; ps = sorted((c[m]['wilcoxon_p'], m) for m, _ in prim)
    holm = {}
    for k, (p, m) in enumerate(ps):
        holm[m] = min(1., max([p * (len(ps) - i) for i, (p2, _) in enumerate(ps[:k + 1])]))
    better, worse = [], []
    for m, sign in prim:
        d = c[m]['mean_diff']; good = d * sign > 0; sig = holm[m] < .05
        if sig and not good: worse.append(m)
        if sig and good:
            if m == 'weighted_aoi_ms' and -d >= .05 * hb[m]['mean']: better.append(m)
            if m == 'icu_max_inst_aoi_ms' and -d >= .10 * hb[m]['mean']: better.append(m)
            if m == 'icu_pdr':
                hl = 1 - hb['icu_pooled']['pdr']; al = 1 - res['arms'][a]['icu_pooled']['pdr']
                if hl > 0 and al <= .5 * hl: better.append(m)
    c['holm_p'] = holm; c['practically_better'] = better; c['significantly_worse'] = worse
    c['superiority_rule_met'] = bool(better and not worse)
# handover rule (HELDOUT_PROTOCOL.json): discretionary AP changes only
for a, c in res['paired_vs_heuristic'].items():
    common = sorted(set(rows[a]) & set(base))
    x = sum(rows[a][s]['ap_changes_discretionary'] for s in common); y = sum(base[s]['ap_changes_discretionary'] for s in common)
    c['handover'] = {'selected_total': x, 'heuristic_total': y,
                     'reduction': (1 - x / y) if y > 0 else None,
                     'wilcoxon_p': c['ap_changes_discretionary']['wilcoxon_p'],
                     'rule_met': bool(y > 0 and 1 - x / y >= .5 and c['ap_changes_discretionary']['wilcoxon_p'] < .05)}
out.write_text(json.dumps(res, indent=1, default=float))
for a, e in res['arms'].items():
    print(f"{a:15s} n={e['n_seeds']} ICU {e['icu_pooled']['received']}/{e['icu_pooled']['generated']} pdr={e['icu_pooled']['pdr']:.6f} CP={e['icu_pooled']['clopper_pearson_95'][0]:.6f} "
          f"ICUmax={e['icu_max_inst_aoi_ms']['max']:.0f}ms wAoI={e['weighted_aoi_ms']['mean']:.1f} hospPDR={e['hospital_pooled']['pdr']:.5f} P={e['mean_sensor_power_mw']['mean']:.3f}/{e['max_sensor_power_mw']['max']:.3f}mW HOdisc={e['ap_changes_discretionary']['mean']:.1f}")
for a, c in res['paired_vs_heuristic'].items():
    print(a, 'superiority', c.get('superiority_rule_met'), 'handover', c['handover'], {m: (round(c[m]['mean_diff'], 5), round(c[m]['wilcoxon_p'], 4)) for m in ('weighted_aoi_ms', 'icu_pdr', 'icu_max_inst_aoi_ms', 'mean_sensor_power_mw')})
