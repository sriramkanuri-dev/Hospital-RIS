"""Task 10 MODELED evaluation from stored Task 9 ns-3 traces (no new packet simulation was possible on this host).
Candidates: BASE (B0), T9E (Task 9 arm E_all), RU_HOT (E_all + hot-standby duplicated ICU uplink on a distinct feasible AP),
RU_FAILOVER (E_all + single-link failover to a pre-associated secondary). RU_* rows are controller-CSI counterfactual
ESTIMATES, not packet-level results. Identical workloads/seeds 97301-97303 as Task 9."""
import csv, json, statistics as st, pathlib, collections
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
H = pathlib.Path(__file__).resolve().parent; T9 = H.parent / 'task9-icu-mbb-20261220T233936Z'
rows = list(csv.DictReader(open(T9 / 'icu-patients-B0_A_mbb_G_guard_R_risaware_GR_AG_AGR_AD_E_all_E2_E_C.csv')))
by = collections.defaultdict(dict)
for r in rows: by[r['arm']][(int(r['seed']), int(r['patient']))] = r
diag = json.load(open(H / 'diagnosis.json'))
cls = {(p['seed'], p['patient']): p for p in diag['peaks_over_500ms']}
E = {k: float(v['peak_ms']) for k, v in by['E_all'].items()}
healthy = sorted(v for v in E.values() if v <= 500)
p95_healthy = healthy[int(.95 * (len(healthy) - 1))]
def covered(p):   # on EVERY outage tick some AP is predicted feasible (current, or a different AP the secondary link could use)
    return all(t['cls'] == 'U' or any(t['feasible'].values()) for t in p['ticks'])
hot, fo = {}, {}
CAD, CTRL, SWITCH = 200., 250., 100.   # ICU cadence, control interval, assumed pre-associated switch cost (ms)
for k, v in E.items():
    if k in cls and covered(cls[k]): hot[k] = p95_healthy; fo[k] = CAD + CTRL + SWITCH
    else: hot[k] = v; fo[k] = v
    if k in cls and not covered(cls[k]): pass
def summ(d):
    vals = list(d.values()); n = sum(x > 500 for x in vals)
    return dict(patient_seeds_over_500ms=n, of=len(vals), max_peak_ms=round(max(vals), 1), mean_peak_ms=round(st.mean(vals), 1))
res = dict(evidence='MODELED counterfactual from stored ns-3 traces + controller CSI; not packet-level validated',
           assumptions=dict(hot_modeled_peak_ms=f'p95 of non-violating E_all patient-seed peaks = {p95_healthy:.1f}',
                            failover_modeled_peak_ms=CAD + CTRL + SWITCH,
                            covered_rule='on every outage tick at least one AP is predicted feasible (a distinct secondary link then exists while the primary is infeasible)'),
           BASE=summ({k: float(v['peak_ms']) for k, v in by['B0'].items()}), T9E=summ(E), RU_HOT=summ(hot), RU_FAILOVER=summ(fo))
res['uncovered_patient_seeds'] = [dict(seed=k[0], patient=k[1], peak_ms=E[k], reason='no AP predicted feasible (both/all ICU AP links unusable); tx already at 17 dBm cap')
                                  for k in E if k in cls and not covered(cls[k])]
res['covered_patient_seeds'] = [dict(seed=k[0], patient=k[1], peak_ms=E[k]) for k in E if k in cls and covered(cls[k])]
# overhead from stored data
T9R = json.load(open(T9 / 'RESULTS.json'))
def ru_cost():
    out = []
    for seed in (97301, 97302, 97303):
        d = json.load(open(T9 / f'E_all-{seed}.json'))
        ib, ng = {}, {}
        for l in open(T9 / f'E_all-{seed}.patients.jsonl'):
            r = json.loads(l)
            ib.setdefault(r['patient_id'], r['battery_j']); ng[r['patient_id']] = r['battery_j']
        icu = [ib[p] - ng[p] for p in ng if 101 <= p <= 110]
        norm = [ib[p] - ng[p] for p in ng if p < 101]
        out.append(dict(seed=seed, icu_gen=sum(int(r['generated']) for r in csv.DictReader(open(T9 / 'icu-patients-B0_A_mbb_G_guard_R_risaware_GR_AG_AGR_AD_E_all_E2_E_C.csv')) if r['arm'] == 'E_all' and r['seed'] == str(seed)),
                        hospital_gen=[x['hospital_gen'] for x in T9R['per_arm_seed'] if x['arm']=='E_all' and x['seed']==seed][0],
                        icu_drain_j_mean=st.mean(icu), normal_drain_j_mean=st.mean(norm)))
    return out
res['overhead_inputs'] = ru_cost()
tot_icu = sum(o['icu_gen'] for o in res['overhead_inputs'])
try:
    tot_h = sum(o['hospital_gen'] for o in res['overhead_inputs'])
    res['hot_standby_bandwidth_overhead'] = dict(extra_uplink_frames_fraction_of_hospital=round(tot_icu / tot_h, 4),
        extra_icu_uplink_fraction=1.0, note='duplicating every ICU sample once; packet-level airtime/handover impact not measured')
except TypeError:
    res['hot_standby_bandwidth_overhead'] = dict(note='hospital generated count not in result JSON')
res['hot_standby_energy_upper_bound'] = dict(icu_energy_increase_upper_bound_pct=100,
    note='if all ICU drain were uplink transmission; real value lower (idle/sensing share unknown from traces)')
json.dump(res, open(H / 'RESULTS.model.json', 'w'), indent=1)
print(json.dumps({k: res[k] for k in ('BASE', 'T9E', 'RU_HOT', 'RU_FAILOVER', 'uncovered_patient_seeds', 'hot_standby_bandwidth_overhead')}, indent=1))
print(res['overhead_inputs'])
fig, ax = plt.subplots(figsize=(7, 4))
names = ['BASE', 'T9E', 'RU_FAILOVER', 'RU_HOT']; vals = [res[n]['patient_seeds_over_500ms'] for n in names]
ax.bar(names, vals, color=['#888', '#4c72b0', '#dd8452', '#55a868'])
for i, v in enumerate(vals): ax.text(i, v + .3, str(v), ha='center')
ax.set_ylabel('ICU patient-seeds with peak AoI > 500 ms (of 30)'); ax.set_title('Task 10: baseline vs Task 9 arm E vs MODELED redundant uplink')
ax.set_xlabel('RU_* = modeled estimates, not packet-level results'); fig.tight_layout(); fig.savefig(H / 'task10-icu-peak-violations.png', dpi=150)
