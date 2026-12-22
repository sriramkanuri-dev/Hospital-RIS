"""Summarise persistent ns-3 runs against the mandatory acceptance metrics.
Usage: summarize.py RUN.json [...] [--csv out.csv]"""
import csv, json, math, sys
from pathlib import Path

def summary(path):
    d = json.loads(Path(path).read_text())
    pp = d['per_patient']; icu = [p for p in pp if p['ward'] == 11]
    e = d['energy']; n = len(pp); dur = d['duration_s']
    gen = sum(p['generated'] for p in pp)
    dv = d.get('deadline_validation') or {}
    row = {
        'run': Path(path).stem, 'controller': d['controller'], 'profile': d['sampling_profile'],
        'ris_policy': d.get('ris_policy'), 'seed': d['seed'], 'duration_s': dur,
        'final_codes': ','.join(sorted(set(str(v) for v in d['final_ris_codes'].values()))),
        'hospital_pdr': d['pdr'], 'icu_pdr': sum(p['received'] for p in icu) / max(1, sum(p['generated'] for p in icu)),
        'icu_lost': sum(p['generated'] - p['received'] for p in icu),
        'weighted_aoi_ms': 1e3 * d['priority_weighted_aoi_s'],
        'icu_mean_aoi_ms': 1e3 * sum(p['mean_aoi_s'] for p in icu) / len(icu),
        'worst_patient_mean_aoi_ms': 1e3 * max(p['mean_aoi_s'] for p in pp),
        'icu_max_inst_aoi_ms': 1e3 * max(p['peak_aoi_s'] for p in icu),
        'hospital_max_inst_aoi_ms': 1e3 * max(p['peak_aoi_s'] for p in pp),
        'worst_patient_pdr': min(p['pdr'] for p in pp),
        'starved_patients': sum(p['received'] == 0 for p in pp),
        'deadline_violation_fraction': dv.get('violation_fraction', dv.get('deadline_violation_fraction')),
        'packets_per_sensor_s': gen / n / dur,
        'mac_final_failures': d['mac_final_failures'], 'icu_mac_final_failures': sum(p['mac_final_failed'] for p in icu),
        'retries': sum(p['retries'] for p in pp), 'data_mpdu_tx': sum(p['data_mpdu_tx'] for p in pp),
        'assoc_events': d['assoc_events'], 'handover_confirmations': sum(p.get('handover_confirmations', 0) for p in pp),
        'mean_tx_power_ratio': d['mean_tx_power_ratio'],
        'energy_spent_j': e['spent_j'], 'mean_sensor_power_mw': 1e3 * e['spent_j'] / n / dur,
        'max_sensor_power_mw': 1e3 * max(p['energy_totals_j']['spent_j'] for p in pp) / dur,
        'radio_data_j': e['radio_data_j'], 'radio_overhead_j': e['radio_overhead_j'],
        'sampling_j': e['sampling_j'], 'floor_j': e['floor_j'], 'leakage_j': e['leakage_j'],
        'stored_j': e['stored_j'], 'unserved_j': e['unserved_j'], 'residual_j': e['residual_j'],
        'battery_min_j': e['battery_min_ever_j'], 'below_cold_start': e['patients_below_cold_start'],
        'wall_s': d['wall_s'], 'speed_x': d['simulated_s_per_wall_s'],
    }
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
        print(f'{k:28s}' + ''.join(f'{(f"{r[k]:.6g}" if isinstance(r[k], float) else str(r[k]))[:22]:>24s}' for r in rows))
