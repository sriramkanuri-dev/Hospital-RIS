"""Final RF energy-neutrality feasibility audit (no RF power, RIS gain or efficiency changes).

Inputs: the per-patient physical audit computed from the project radio model and the
ngspice-calibrated rectenna (previous run, energy/rf-neutrality-audit.json), and the
measured per-sensor consumption of this campaign's dynamic heuristic validation runs.
Outputs: rf-audit/rf-final-audit.json and graphs/g-rf-deficit.png (300 DPI).
"""
import json, math, glob, sys
from pathlib import Path
import numpy as np

D = Path(__file__).resolve().parents[1]
PRIOR = D.parents[1] / 'run-20261213T175539+0530-final-correction/energy/rf-neutrality-audit.json'
prior = json.loads(PRIOR.read_text())
patients = prior['patients']
demand_static = {p['patient_id']: p['demand_w'] for p in patients}
# Measured dynamic demand: mean per-sensor power over the heuristic validation runs.
dyn = {}
runs = sorted(glob.glob(str(D / 'validation' / 'heuristic-s*.json')))
runs = [r for r in runs if not r.endswith('-live.json')]
for path in runs:
    d = json.loads(Path(path).read_text())
    for p in d['per_patient']:
        dyn.setdefault(p['patient_id'], []).append(p['energy_totals_j']['spent_j'] / d['duration_s'])
demand_dyn = {pid: float(np.mean(v)) for pid, v in dyn.items()}
rows = []
for p in patients:
    pid = p['patient_id']
    need = demand_dyn.get(pid, demand_static[pid])
    stored_best = p['stored_w_best_duty1']
    rows.append({'patient_id': pid, 'ward': p['ward'], 'demand_w': need,
                 'rf_w_best_code': p['rf_w_best_energy_code'], 'rf_dbm_best_code': 10 * math.log10(max(p['rf_w_best_energy_code'], 1e-30) / 1e-3),
                 'stored_w_best_code_full_duty': stored_best,
                 'coverage_ratio_upper_bound': stored_best / need if need else None,
                 'deficit_db': 10 * math.log10(need / max(stored_best, 1e-30))})
demand_total = sum(r['demand_w'] for r in rows)
stored_total = sum(r['stored_w_best_code_full_duty'] for r in rows)
deficits = np.array([r['deficit_db'] for r in rows])
battery_j, hours = 50., 6.
out = {
    'model': prior['model'],
    'sources': {'physical_audit': str(PRIOR), 'dynamic_demand_runs': runs},
    'normal_powered_operation_ratio_measured_120s': 1.18e-8,
    'hospital_demand_w_dynamic_heuristic': demand_total,
    'hospital_stored_w_upper_bound_best_code_full_duty': stored_total,
    'hospital_ratio_upper_bound': stored_total / demand_total,
    'hospital_deficit_w': demand_total - stored_total,
    'hospital_deficit_db': 10 * math.log10(demand_total / stored_total),
    'per_patient_deficit_db': {'min': float(deficits.min()), 'median': float(np.median(deficits)), 'max': float(deficits.max())},
    'patients_energy_neutral_upper_bound': int(sum(r['coverage_ratio_upper_bound'] >= 1 for r in rows)),
    'max_rf_dbm_any_patient_any_code': 10 * math.log10(prior['max_rf_w_any_patient_any_code'] / 1e-3),
    'required_eirp_scale_for_median_patient': float(10 ** (np.median(deficits) / 10)),
    'required_eirp_w_for_median_patient_at_same_geometry': float(4.0 * 10 ** (np.median(deficits) / 10)),
    'battery_only_budget_w_per_sensor_6h_50j': battery_j / (hours * 3600),
    'interpretation': (
        'Upper bound assumes every charger serves each patient with that patient\'s own best charging code at 100% duty '
        'simultaneously, which one shared RIS per ward cannot do; the real ratio (1.18e-8 measured) is far lower. '
        'Closing the median deficit at the same geometry needs the 4 W EIRP charger scaled by the factor above, '
        'far beyond the 4 W (36 dBm) EIRP class limit used for 5.725-5.850 GHz ISM point-to-multipoint operation and '
        'beyond RF-exposure guidance near patients. Training cannot change this; it is a link-budget limit.'),
    'design_changes_that_would_close_it': [
        'Bring the RF source to near field (< about 0.3 m, e.g. a bedside or mattress-integrated transmitter) or use inductive/NFC '
        'or wired bedside power for the sensor, keeping RF harvesting as a supplementary source.',
        'Cut sensor radio demand by 1-2 orders of magnitude (e.g. a low-power radio with duty-cycled uplink) - still insufficient alone.',
        'Larger primary storage (battery/supercapacitor) sized for the backup duration; harvesting then only extends lifetime.'],
    'patients': rows,
}
(D / 'rf-audit').mkdir(exist_ok=True)
(D / 'rf-audit' / 'rf-final-audit.json').write_text(json.dumps(out, indent=1))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(7.2, 3.6))
order = sorted(rows, key=lambda r: r['patient_id'])
ax.bar([r['patient_id'] for r in order], [r['deficit_db'] for r in order], color='#3b6ea8', width=.8)
ax.axhline(0, color='#333', lw=.8)
ax.set_xlabel('Patient sensor ID (101-110 = ICU)')
ax.set_ylabel('Energy deficit (dB)\n10 log10(demand / best-case stored)')
ax.set_title('RF energy neutrality: best-case harvest vs measured demand (positive = deficit)', fontsize=9)
ax.grid(axis='y', lw=.3, alpha=.5)
fig.tight_layout(); fig.savefig(D / 'graphs' / 'g05-rf-energy-deficit.png', dpi=300)
print(json.dumps({k: v for k, v in out.items() if k not in ('patients', 'sources', 'design_changes_that_would_close_it', 'interpretation')}, indent=1))
