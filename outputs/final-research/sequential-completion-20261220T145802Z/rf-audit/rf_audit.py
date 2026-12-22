"""RF energy-neutrality audit (modeled RF + preserved ngspice rectenna lookup; no hardware data).
No parameter is inflated: every scenario uses the deployed config; 'what would be needed' values are
derived by inverting the unchanged models. Usage (PROJECT root): .venv/bin/python rf_audit.py
Writes rf-audit-patients.csv, rf-audit-summary.json, rf-audit.png in this folder (refuses to overwrite)."""
import csv, json, math
from pathlib import Path
import numpy as np
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.radio import _path, _attenuation, LIGHT_SPEED
OUT = Path(__file__).resolve().parent
for n in ('rf-audit-patients.csv', 'rf-audit-summary.json', 'rf-audit.png'): assert not (OUT / n).exists()
CFG = Path('outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/config/hospital_v2_candidate_50j_rxfloor.json')
RUN = Path('outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/six-hour-50j/heuristic-50j-s98101-21600s.json')
s = HospitalSettings.load(CFG); sim = s.simulation(98101); rad, net = s.radio, s.network
run = json.loads(RUN.read_text()); demand = {p['patient_id']: p['energy_totals_j']['spent_j'] / run['duration_s'] for p in run['per_patient']}
rect = sim.rectenna; chain = net.pmu_efficiency * net.charge_efficiency
eirp = rad.max_charging_w * 10 ** (rad.charger_gain_db / 10)
lam = LIGHT_SPEED / rad.charging_hz
duty = 1.0 if rad.coexistence != 'time_switching' else rad.charging_duty
table_max_in, table_max_dc = float(rect.available_w[-1]), float(rect.dc_w[-1])
def stored(rf_w): return rect.dc_power_w(rf_w) * chain * duty
def rf_needed_calibrated(target_stored):
    """Invert the calibrated lookup (monotone); None if beyond the simulated table (no extrapolation)."""
    dc = target_stored / (chain * duty)
    if dc > table_max_dc: return None
    return float(np.interp(dc, rect.dc_w, rect.available_w))
rows = []
for ward in sim.topology.wards:
    radio = sim.radios[ward.id]
    harvesting = np.asarray([radio._coefficients(ward.charger, bed.rectenna, lam) for bed in ward.beds])
    for i, bed in enumerate(ward.beds):
        g_code = float(radio.energy_gain[:, i].max())               # best stored code, as modeled
        g_ideal = float(np.abs(harvesting[i]).sum() ** 2)           # continuous-phase coherent RIS bound
        g_los = float(abs(_path(ward.charger, bed.rectenna, lam)) ** 2 * _attenuation(ward.charger, bed.rectenna, ward) ** 2)
        d = demand[bed.id]; rf_code = eirp * g_code
        need_rf = rf_needed_calibrated(d)
        rows.append(dict(patient_id=bed.id, ward=ward.id, kind=ward.config.kind, demand_w=d,
            rf_w_best_code=rf_code, rf_w_ideal_ris=eirp * g_ideal, rf_w_direct_los_sensitivity=eirp * g_los,
            stored_w_best_code=stored(rf_code), stored_w_ideal_ris=stored(eirp * g_ideal),
            stored_w_ideal_ris_plus_los=stored(eirp * (g_ideal + g_los)),
            coverage_best_code=stored(rf_code) / d,
            perfect_conversion_deficit_db=10 * math.log10(d / (rf_code * duty)),
            calibrated_rf_needed_w=need_rf,
            calibrated_eirp_needed_w=(need_rf / g_code if need_rf is not None and g_code > 0 else None),
            ris_elements_needed_far_field=(rad.elements * math.sqrt(need_rf / rf_code) if need_rf is not None else None),
            demand_reduction_factor_needed=d / stored(rf_code) if stored(rf_code) > 0 else None,
            required_dc_conversion_eff_at_best_code=d / (chain * duty * rf_code)))
with (OUT / 'rf-audit-patients.csv').open('x', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
med = lambda k: float(np.median([r[k] for r in rows if r[k] is not None]))
tot = lambda k: float(sum(r[k] for r in rows))
summary = dict(
    evidence='modeled RF propagation (Friis RIS legs, 2-bit stored codebook) + preserved ngspice rectenna lookup; no hardware measurement',
    config=str(CFG), demand_source=f'{RUN} (heuristic, 6 h, 110/110 sensors; spent_j / 21600 s)',
    eirp_w=eirp, regulatory_note='4 W EIRP = FCC 15.247 5.725-5.85 GHz point-to-multipoint ceiling (1 W conducted + 6 dBi); not raised',
    charging_duty=duty, pmu_x_charge_efficiency=chain, ris_elements=rad.elements, wavelength_m=lam,
    rectenna_table=dict(points=len(rect.available_w), max_input_w=table_max_in, max_dc_w=table_max_dc,
        efficiency_at_minus20dbm=float(rect.dc_power_w(1e-5) / 1e-5), efficiency_at_0dbm=float(rect.dc_power_w(1e-3) / 1e-3),
        note='circuit simulation; absorbed/available ~6% at low power (input mismatch); no extrapolation beyond table'),
    patients=len(rows), total_demand_w=tot('demand_w'), mean_demand_mw=1e3 * tot('demand_w') / len(rows),
    total_stored_best_code_w=tot('stored_w_best_code'), coverage_best_code=tot('stored_w_best_code') / tot('demand_w'),
    total_stored_ideal_ris_w=tot('stored_w_ideal_ris'), coverage_ideal_ris=tot('stored_w_ideal_ris') / tot('demand_w'),
    total_stored_ideal_ris_plus_los_w=tot('stored_w_ideal_ris_plus_los'),
    coverage_ideal_ris_plus_los_sensitivity=tot('stored_w_ideal_ris_plus_los') / tot('demand_w'),
    neutral_best_code=sum(r['stored_w_best_code'] >= r['demand_w'] for r in rows),
    neutral_ideal_ris=sum(r['stored_w_ideal_ris'] >= r['demand_w'] for r in rows),
    neutral_ideal_ris_plus_los_sensitivity=sum(r['stored_w_ideal_ris_plus_los'] >= r['demand_w'] for r in rows),
    neutral_perfect_conversion_best_code=sum(r['rf_w_best_code'] * duty * chain >= r['demand_w'] for r in rows),
    median_rf_dbm_best_code=10 * math.log10(1e3 * med('rf_w_best_code')),
    median_rf_dbm_direct_los_sensitivity=10 * math.log10(1e3 * med('rf_w_direct_los_sensitivity')),
    median_perfect_conversion_deficit_db=med('perfect_conversion_deficit_db'),
    patients_needing_rf_beyond_calibrated_table=sum(r['calibrated_rf_needed_w'] is None for r in rows),
    median_calibrated_eirp_needed_w=med('calibrated_eirp_needed_w') if any(r['calibrated_eirp_needed_w'] for r in rows) else None,
    min_calibrated_eirp_needed_w=min((r['calibrated_eirp_needed_w'] for r in rows if r['calibrated_eirp_needed_w']), default=None),
    median_ris_elements_needed_far_field=med('ris_elements_needed_far_field') if any(r['ris_elements_needed_far_field'] for r in rows) else None,
    median_demand_reduction_factor_needed=med('demand_reduction_factor_needed'),
    median_required_conversion_efficiency=med('required_dc_conversion_eff_at_best_code'),
    six_hour_battery_backup_distinct=dict(source=str(RUN), sensors_enabled=110, min_battery_j=13.997672003048109,
        stored_rf_j=0.0, note='charger off: battery-only backup PASS (heuristic); says nothing about RF neutrality'))
(OUT / 'rf-audit-summary.json').write_text(json.dumps(summary, indent=1))
print(json.dumps(summary, indent=1))
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
fig, ax = plt.subplots(figsize=(10, 4.6)); x = np.arange(len(rows))
mw = lambda k: [1e3 * r[k] for r in rows]
ax.semilogy(x, mw('demand_w'), 'k-', lw=1.5, label='Measured demand (6 h heuristic)')
ax.semilogy(x, mw('rf_w_best_code'), '.', color='#4c72b0', label='RF at rectenna, best stored code (perfect-conversion bound)')
ax.semilogy(x, mw('stored_w_ideal_ris'), '.', color='#55a868', label='Stored DC, ideal continuous-phase RIS (calibrated rectenna)')
ax.semilogy(x, mw('stored_w_best_code'), '.', color='#c44e52', label='Stored DC, best stored code (calibrated rectenna)')
ax.set_xlabel('Patient (ward order, 11 wards x 10)'); ax.set_ylabel('Power (mW, log)'); ax.legend(fontsize=8, loc='lower left')
ax.set_title('RF energy neutrality audit at 4 W EIRP, 5.8 GHz (modeled; no hardware)'); fig.tight_layout(); fig.savefig(OUT / 'rf-audit.png', dpi=200)
