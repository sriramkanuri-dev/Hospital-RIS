"""Six-hour energy-budget audit of one persistent ns-3 run (no parameter changes).
For each sensor: measured average power, budget 32 J / 21,600 s, and the physical lower bound
at the same packet rate and transmit-power ratio with ZERO retransmissions and ZERO management
overhead. Usage: energy_budget_audit.py RUN.json OUT.json"""
import json, sys
from pathlib import Path
from wardrl.hospital.settings import HospitalSettings
d = json.loads(Path(sys.argv[1]).read_text()); net = HospitalSettings.load('configs/hospital_v2_selected.json').network
T = d['duration_s']; budget = net.battery_capacity_j / 21600.
sampling = net.sample_j + net.processing_j + (net.active_w * net.sample_active_s if net.duty_cycling else 0.)
extra = net.active_w * net.tx_active_extra_s if net.duty_cycling else 0.
floor = net.sleep_w if net.duty_cycling else net.idle_w
rows = []
for p in d['per_patient']:
    e = p['energy_totals_j']; rate = p['generated'] / T; ratio = p['mean_tx_power_ratio']
    lower = floor + net.leakage_w + rate * (sampling + net.transmit_j * ratio + net.reception_j + extra)
    rows.append({'patient_id': p['patient_id'], 'ward': p['ward'], 'priority': p['priority'], 'packets_per_s': rate,
                 'tx_power_ratio': ratio, 'rssi_at_nominal_dbm': p['rx_signal_dbm_at_nominal_power'],
                 'measured_mw': 1e3 * (e['spent_j'] + e['leakage_j']) / T, 'lower_bound_mw': 1e3 * lower,
                 'retries': p['retries'], 'mac_final_failed': p['mac_final_failed'],
                 'components_mw': {k: 1e3 * e[k] / T for k in ('sampling_j', 'radio_data_j', 'radio_overhead_j', 'floor_j', 'leakage_j')},
                 'measured_lifetime_h': net.battery_capacity_j / ((e['spent_j'] + e['leakage_j']) / T) / 3600})
over = [r for r in rows if r['measured_mw'] > 1e3 * budget]; over_lb = [r for r in rows if r['lower_bound_mw'] > 1e3 * budget]
out = {'run': sys.argv[1], 'duration_s': T, 'budget_mw_for_6h_32j': 1e3 * budget,
       'model_constants': {'sample_j': net.sample_j, 'processing_j': net.processing_j, 'transmit_j_at_nominal_17dbm': net.transmit_j,
                           'reception_j': net.reception_j, 'retransmission_j': net.retransmission_j, 'active_w': net.active_w,
                           'sample_active_s': net.sample_active_s, 'tx_active_extra_s': net.tx_active_extra_s,
                           'sleep_w': net.sleep_w, 'leakage_w': net.leakage_w},
       'hospital_mean_mw': sum(r['measured_mw'] for r in rows) / len(rows),
       'sensors_over_budget_measured': len(over), 'sensors_over_budget_even_at_lower_bound': len(over_lb),
       'worst_measured': max(rows, key=lambda r: r['measured_mw']),
       'worst_lower_bound': max(rows, key=lambda r: r['lower_bound_mw']),
       'min_measured_lifetime_h': min(r['measured_lifetime_h'] for r in rows), 'sensors': rows}
Path(sys.argv[2]).write_text(json.dumps(out, indent=1))
print(json.dumps({k: v for k, v in out.items() if k != 'sensors'}, indent=1))
