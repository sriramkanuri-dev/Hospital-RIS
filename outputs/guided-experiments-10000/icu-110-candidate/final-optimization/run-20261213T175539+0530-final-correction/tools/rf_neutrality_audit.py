"""RF energy-neutrality audit with the project's own radio and rectenna models (no parameter changes).
Writes energy/rf-neutrality-audit.json. Usage: rf_neutrality_audit.py RUN_DIR PERIODIC_RUN.json"""
import json, math, sys
from pathlib import Path
import numpy as np
from wardrl.hospital.settings import HospitalSettings

run_dir, periodic = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text())
s = HospitalSettings.load('configs/hospital_v2_selected.json'); sim = s.simulation(95602)
net, radio = s.network, s.radio
demand = {p['patient_id']: p['energy_totals_j']['spent_j'] / periodic['duration_s'] for p in periodic['per_patient']}
rect = sim.rectenna
# invert the DC curve numerically for the RF input that would supply a given DC power
grid = np.logspace(-9, 1, 4001); dcgrid = np.array([rect.dc_power_w(x) for x in grid])
def rf_needed(dc_w):
    ok = np.nonzero(dcgrid >= dc_w)[0]
    return float(grid[ok[0]]) if len(ok) else None
rows = []
for w in sim.topology.wards:
    r = sim.radios[w.id]
    for i, bed in enumerate(w.beds):
        best_code = int(r.energy_gain[:, i].argmax())
        for label, code in (('code7', 7), ('best_energy_code', best_code)):
            pass
        rf7 = radio.max_charging_w * 10 ** (radio.charger_gain_db / 10) * float(r.energy_gain[7, i])
        rfb = radio.max_charging_w * 10 ** (radio.charger_gain_db / 10) * float(r.energy_gain[best_code, i])
        stored = lambda rf, duty: float(rect.dc_power_w(rf)) * duty * net.pmu_efficiency * net.charge_efficiency
        need_dc = demand[bed.id] / (net.pmu_efficiency * net.charge_efficiency)
        dist = float(np.linalg.norm(np.asarray(w.charger) - np.asarray(bed.rectenna)))
        lam = 299792458 / radio.charging_hz
        friis_los = radio.max_charging_w * (lam / (4 * math.pi * dist)) ** 2  # isotropic 0 dBi, ideal LOS, no RIS
        rows.append({'patient_id': bed.id, 'ward': w.id, 'demand_w': demand[bed.id],
                     'rf_w_code7': rf7, 'rf_dbm_code7': 10 * math.log10(max(rf7, 1e-30) / 1e-3),
                     'rf_w_best_energy_code': rfb, 'best_energy_code': best_code,
                     'stored_w_code7_duty0.6': stored(rf7, .6), 'stored_w_best_duty1': stored(rfb, 1.),
                     'charger_to_rectenna_m': dist, 'friis_los_rf_w': friis_los,
                     'friis_los_dc_w': float(rect.dc_power_w(friis_los)),
                     'dc_needed_w_full_duty': need_dc, 'rf_needed_w_full_duty': rf_needed(need_dc)})
dem = sum(r['demand_w'] for r in rows)
out = {
    'model': 'wardrl radio + project rectenna (ngspice-calibrated curve) exactly as configured; charger %.1f W EIRP at %.2f GHz, %d-element RIS, reflection %.2f' % (
        radio.max_charging_w * 10 ** (radio.charger_gain_db / 10), radio.charging_hz / 1e9, radio.elements, radio.reflection),
    'rectenna_sensitivity_w': getattr(rect, 'sensitivity_w', None),
    'consumption_source': 'measured per-patient ledger power, heuristic priority-config 30 s ns-3 run',
    'hospital_demand_w': dem,
    'stored_w_code7_duty0.6': sum(r['stored_w_code7_duty0.6'] for r in rows),
    'stored_w_best_code_full_duty_upper_bound': sum(r['stored_w_best_duty1'] for r in rows),
    'ratio_code7_duty0.6': sum(r['stored_w_code7_duty0.6'] for r in rows) / dem,
    'ratio_best_code_full_duty_upper_bound': sum(r['stored_w_best_duty1'] for r in rows) / dem,
    'max_rf_w_any_patient_any_code': max(r['rf_w_best_energy_code'] for r in rows),
    'friis_los_ratio_upper_bound': sum(r['friis_los_dc_w'] * net.pmu_efficiency * net.charge_efficiency for r in rows) / dem,
    'median_rf_needed_w': float(np.median([r['rf_needed_w_full_duty'] or np.nan for r in rows])),
    'median_eirp_needed_w_free_space': float(np.median([(r['rf_needed_w_full_duty'] or np.nan) / ((299792458 / radio.charging_hz) / (4 * math.pi * r['charger_to_rectenna_m'])) ** 2 for r in rows])),
    'patients': rows}
(run_dir / 'energy').mkdir(exist_ok=True)
(run_dir / 'energy' / 'rf-neutrality-audit.json').write_text(json.dumps(out, indent=1))
print(json.dumps({k: v for k, v in out.items() if k != 'patients'}, indent=1))
