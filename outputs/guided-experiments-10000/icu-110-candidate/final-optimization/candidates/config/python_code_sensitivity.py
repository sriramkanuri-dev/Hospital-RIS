"""Python mathematical simulator: identical seeds and actions except the RIS code (6 vs 7).
Usage: python_code_sensitivity.py OUT.json"""
import json, sys
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import WardAction
s = HospitalSettings.load(sys.argv[2] if len(sys.argv) > 2 else 'configs/hospital_v2_selected.json')
out = {}
for code in (6, 7):
    per_seed = []
    for seed in (95602, 95603, 95604):
        sim = s.simulation(seed); snap = sim.snapshot(); peak = 0.; icu_peak = 0.
        for _ in range(600):   # 600 x 0.05 s = 30 s, matching the ns-3 diagnostics
            snap = sim.step(actions={w.id: WardAction(code=code) for w in sim.topology.wards})
            for r in snap['patients']:
                peak = max(peak, r['aoi_s'])
                if r['ward'] == 11: icu_peak = max(icu_peak, r['aoi_s'])
        rows = snap['patients']; icu = [r for r in rows if r['ward'] == 11]
        per_seed.append({'seed': seed,
            'pdr': sum(r['received'] for r in rows) / max(1, sum(r['offered'] for r in rows)),
            'icu_pdr': sum(r['received'] for r in icu) / max(1, sum(r['offered'] for r in icu)),
            'icu_lost': sum(r['offered'] - r['received'] for r in icu),
            'icu_peak_aoi_s': icu_peak, 'peak_aoi_s': peak,
            'icu_min_sinr': min(r.get('sinr', 0) for r in icu)})
    out[f'code{code}'] = per_seed
json.dump(out, open(sys.argv[1], 'w'), indent=1); print(json.dumps(out, indent=1))
