"""RF energy-neutrality feasibility bounds (no model parameter is changed; all improvements are hypothetical bounds).
Inputs: dynamic-20261214/rf-audit/rf-final-audit.json (per-patient demand and best-code incident RF from the project
model: 4 W EIRP 5.8 GHz charger, 512-element RIS, reflection 0.8, ngspice-calibrated rectenna)."""
import json, math, sys
from pathlib import Path
here = Path(__file__).resolve().parents[1]
audit = json.loads((here.parent / 'dynamic-20261214/rf-audit/rf-final-audit.json').read_text())
P = audit['patients']
demand = [p['demand_w'] for p in P]; rf = [p['rf_w_best_code'] for p in P]; stored = [p['stored_w_best_code_full_duty'] for p in P]
n = len(P)
def count(pred): return sum(1 for i in range(n) if pred(i))
eff_now = [stored[i] / rf[i] if rf[i] else 0. for i in range(n)]
out = {'patients': n,
 'demand_w_median': sorted(demand)[n // 2], 'demand_w_min': min(demand),
 'incident_rf_w_best_code_max': max(rf), 'incident_rf_w_best_code_median': sorted(rf)[n // 2],
 'model_end_to_end_efficiency_at_best_code_median': sorted(eff_now)[n // 2],
 # Bound 1: perfect rectenna + matching + PMU (100 % RF->stored), each patient at its own best code, 100 % duty.
 'neutral_patients_if_conversion_were_100pct': count(lambda i: rf[i] >= demand[i]),
 'median_deficit_db_if_conversion_were_100pct': sorted(10 * math.log10(demand[i] / rf[i]) for i in range(n))[n // 2],
 'min_deficit_db_if_conversion_were_100pct': min(10 * math.log10(demand[i] / rf[i]) for i in range(n)),
}
# Bound 2: sensor demand reduced to sampling + processing only (zero radio energy) - physically impossible lower bound.
sampling_share = 3.2034120000006374 / 7.897251280443708   # heuristic s97301 ledger: sampling / spent
out['demand_sampling_only_share'] = sampling_share
out['neutral_patients_100pct_conversion_and_zero_radio_energy'] = count(lambda i: rf[i] >= demand[i] * sampling_share)
# Bound 3: geometry. Line-of-sight Friis from one 4 W EIRP 5.8 GHz source, 2 dBi rectenna antenna.
lam = 299792458 / 5.8e9; eirp = 4.0; gr = 10 ** (2 / 10)
med = sorted(demand)[n // 2]
rows = []
for eta in (0.1, 0.3, 0.5, 1.0):
    need = med / eta
    d = lam / (4 * math.pi) * math.sqrt(eirp * gr / need)
    s = eirp / (4 * math.pi * d * d)
    rows.append({'end_to_end_efficiency': eta, 'incident_w_needed': need, 'max_distance_m': d,
                 'power_density_w_m2_at_that_distance': s, 'icnirp2020_general_public_whole_body_w_m2': 10.0,
                 'exceeds_reference_level': s > 10.0})
out['dedicated_source_distance_for_median_patient'] = rows
out['conclusion'] = ('Even with lossless rectenna, matching and PMU, no patient reaches neutrality at the existing geometry '
                     'and 4 W EIRP (incident RF at the best code is below demand for every patient). Neutrality needs '
                     'the RF source within the distances above of each sensor - one source per bed, not one per ward - '
                     'and at those distances the incident power density approaches or exceeds the ICNIRP 2020 '
                     'general-public whole-body reference level. Rectenna sensitivity, matching and PMU improvements '
                     'cannot close the gap; neither can MAHDRL training.')
Path(here / 'rf-feasibility/rf-feasibility.json').write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
