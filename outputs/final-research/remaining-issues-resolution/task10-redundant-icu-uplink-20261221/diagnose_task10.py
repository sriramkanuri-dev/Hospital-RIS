"""Task 10 diagnosis from stored Task 9 raw traces (no new simulation).
(1) patient 41 stall on seed 97303, arm E_all; (2) classification of the 8 ICU peaks > 500 ms in E_all
with per-AP predicted RSSI during each outage window (controller CSI = modeled signal, not packet evidence)."""
import json, pathlib
T9 = pathlib.Path(__file__).resolve().parents[1] / 'task9-icu-mbb-20261220T233936Z'
out = {}
# --- (1) patient 41 ---
rows = {arm: [json.loads(l) for l in open(T9 / f'{arm}-97303.patients.jsonl') if f'"patient_id":41,' in l] for arm in ('B0', 'E2', 'E_all')}
e = rows['E_all']
stall = [r for r in e if r['aoi_s'] > 1.0]
t0, t1 = stall[0]['time_s'], stall[-1]['time_s']
pre = [r for r in e if r['time_s'] < stall[0]['time_s']][-1]
out['patient41'] = dict(
    arm='E_all', seed=97303,
    outage_first_tick_over_1s=t0, outage_last_tick_over_1s=t1, recovery_tick=[r['time_s'] for r in e if r['time_s'] > t1][0],
    peak_aoi_s={a: max(r['aoi_s'] for r in v) for a, v in rows.items()},
    mean_aoi_s={a: sum(r['aoi_s'] for r in v) / len(v) for a, v in rows.items()},
    handover_request_at=[r['time_s'] for r in e if r['handover_requests'] > pre['handover_requests']][:1],
    ghost_ticks=[r['time_s'] for r in e if r['ap_id'] is not None and r['ap_has_station'] == 0],
    reassociate_actions=[r['time_s'] for r in e if r['reassociate_action']],
    submitted_frozen_at=max(r['application_submitted'] for r in e if r['time_s'] <= t1 and r['aoi_s'] > 1.0),
    requested_target_pred_rx_dbm=[r['requested_ap_predicted_rx_dbm'] for r in e if r['time_s'] == 53.25],
    ticks_with_pending_1=sum(1 for r in e if r['application_pending_packets'] == 1 and r['aoi_s'] > 1.0),
)
# --- (2) ICU peaks > 500 ms ---
cls = json.load(open(T9 / 'E_alldiag2-onset-classification.json'))['peaks']
diag = {}
for seed in (97301, 97302, 97303):
    for l in open(T9 / f'E_alldiag2-{seed}.assoc-diag.jsonl'):
        r = json.loads(l); diag[(seed, r['patient_id'], r['time_s'])] = r
peaks = []
for p in cls:
    if p['peak_s'] <= 0.5: continue
    ticks = []
    for t, c, *_ in p['ticks']:
        r = diag.get((p['seed'], p['patient'], t))
        if not r: continue
        rs = dict(zip(r['ap_ids'], r['predicted_rssi_dbm'])); fe = dict(zip(r['ap_ids'], r['feasible'] or []))
        cur = r['current_ap']
        alt = {a: v for a, v in rs.items() if a != cur}
        ticks.append(dict(t=t, cls=c, current_ap=cur, target_ap=r['target_ap'], rssi=rs, feasible=fe,
                          best_alt_ap=max(alt, key=alt.get), best_alt_rssi=max(alt.values()),
                          best_alt_feasible=fe.get(max(alt, key=alt.get)), in_residence=r['in_residence']))
    peaks.append(dict(seed=p['seed'], patient=p['patient'], peak_s=p['peak_s'], onset=p['onset'], window=[p['start'], p['end']], ticks=ticks))
out['peaks_over_500ms'] = peaks
out['counts'] = dict(total=len(peaks),
                     A_current_infeasible_other_feasible=sum(p['onset'] == 'A' for p in peaks),
                     B_no_ap_feasible=sum(p['onset'] == 'B' for p in peaks))
json.dump(out, open(pathlib.Path(__file__).with_name('diagnosis.json'), 'w'), indent=1)
print(json.dumps(out['patient41'], indent=1)); print(out['counts'])
for p in peaks:
    print(p['seed'], p['patient'], p['peak_s'], p['onset'], [(k['t'], k['cls'], k['current_ap'], {a: round(v, 1) for a, v in k['rssi'].items()}, k['feasible']) for k in p['ticks']][:2])
