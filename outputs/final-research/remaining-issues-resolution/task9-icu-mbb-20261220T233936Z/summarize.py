"""Task 9 (copied from Task 8) per-arm/seed/ICU-patient table. Usage: .venv/bin/python summarize.py <arm> [<arm> ...]"""
import json, sys, csv, math
from pathlib import Path
OUT = Path(__file__).resolve().parent; SEEDS = (97301, 97302, 97303)
rows, pts = [], []
for arm in sys.argv[1:]:
    for s in SEEDS:
        r = json.load(open(OUT / f'{arm}-{s}.json'))
        icu = [q for q in r['per_patient'] if q['ward'] == 11]
        dv = r.get('deadline_validation') or {}
        ap = r['ap_changes']
        ig, ir = sum(q['generated'] for q in icu), sum(q['received'] for q in icu)
        rows.append(dict(arm=arm, seed=s, icu_peak_ms=round(1000 * max(q['peak_aoi_s'] for q in icu), 3),
            icu_patients_over_500ms=sum(q['peak_aoi_s'] > .5 for q in icu),
            icu_mean_ms=round(1000 * sum(q['mean_aoi_s'] for q in icu) / len(icu), 3),
            icu_rx=ir, icu_gen=ig, hospital_rx=r['received'], hospital_gen=r['generated'],
            hospital_pdr=round(r['received'] / r['generated'], 6),
            weighted_aoi_ms=round(1000 * r['priority_weighted_aoi_s'], 3),
            worst_patient_mean_ms=round(1000 * max(q['mean_aoi_s'] for q in r['per_patient']), 3),
            deadline_violations=dv['counts']['deadline_violations'],
            deadline_matured=dv['counts']['matured_packets'],
            handovers_startup=ap.get('startup'), handovers_discretionary=ap.get('discretionary'), handovers_forced=ap.get('forced'),
            mac_final_failures=r.get('mac_final_failures')))
        for q in icu:
            pts.append(dict(arm=arm, seed=s, patient=q['patient_id'], peak_ms=round(1000 * q['peak_aoi_s'], 3),
                            mean_ms=round(1000 * q['mean_aoi_s'], 3), generated=q['generated'], received=q['received']))
tag = '_'.join(sys.argv[1:])
for name, data in ((f'summary-{tag}.csv', rows), (f'icu-patients-{tag}.csv', pts)):
    with (OUT / name).open('x', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(data[0])); w.writeheader(); w.writerows(data)
for x in rows: print(x)
