"""Per-patient ICU peak AoI decomposition for the matched dynamic scenario (seeds 97301-97303).

Usage: .venv/bin/python analyze_peaks.py <prefix> [<reference-prefix>]
  <prefix>: run prefix in this directory (e.g. trace, fixed-trace). Needs <prefix>-<seed>.json,
            its packet-event CSVs and <prefix>-<seed>-lifecycle/lifecycle-*.csv.
  <reference-prefix>: optional; physics outputs must be identical to it (observation-only check).
Writes <prefix>-* analysis files; refuses to overwrite.

For every ICU patient the server-side peak is recomputed from server receive events and the
latest valid generation timestamp, then the interval [previous latest generation, server receive]
is decomposed using exact ns-3 event times from the observation-only lifecycle trace.
"""
import os
from pathlib import Path
import csv, json, sys, glob, re
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

OUT = Path(__file__).resolve().parent
prefix = sys.argv[1]
reference = sys.argv[2] if len(sys.argv) > 2 else None
SEEDS = tuple(int(s) for s in os.environ.get('SEEDS', '97301,97302,97303').split(','))
PHYS = ('generated', 'received', 'per_patient', 'ap_changes', 'energy', 'deadline_validation')


def out(name):
    p = OUT / f'{prefix}-{name}'
    assert not p.exists(), f'refusing to overwrite {p}'
    return p


def load_lifecycle(seed, packet_csvs):
    """Lifecycle file lifecycle-packet-events-<k>.csv belongs to the ns-3 process of channel group k.
    Station ids are local to that process; map them to patients through the same channel's packet CSV
    and verify the mapping by matching per-station application-retry counts exactly."""
    rows = []
    for path in packet_csvs:
        k = re.search(r'channel(\d+)\.csv$', path).group(1)
        with open(path, newline='') as h:
            pk = list(csv.DictReader(h))
        patient = {int(e['station']): int(e['patient_id']) for e in pk}
        icu = {st for st, pid in patient.items() if 101 <= pid <= 110}
        if not icu: continue
        lf = OUT / f'{prefix}-{seed}-lifecycle' / f'lifecycle-packet-events-{k}.csv'
        with open(lf, newline='') as h:
            life = list(csv.DictReader(h))
        for st in icu:
            a = sum(1 for e in pk if e['event'] == 'retry' and int(e['station']) == st)
            b = sum(1 for r in life if r['event'] == 'app_retry' and int(r['station']) == st)
            assert a == b, (seed, k, st, a, b)
        for r in life:
            st = int(r['station'])
            if st in icu:
                r['time_s'] = float(r['time_s']); r['station'] = st; r['patient_id'] = patient[st]
                rows.append(r)
    rows.sort(key=lambda r: r['time_s'])  # stable: keeps emission order at equal times
    return rows


LABELS = ['cadence (generation gap)', 'associated, before handover request',
          'associated, handover/disassociation pending', 'unassociated, target scan withheld',
          'target scan and association', 'post-association delivery']
COLORS = ['#bbbbbb', '#2878b5', '#9ac9db', '#c82423', '#f8ac8c', '#55a868']

summary, peaks, windows = [], [], []
for seed in SEEDS:
    r = json.loads((OUT / f'{prefix}-{seed}.json').read_text())
    if reference:
        ref = json.loads((OUT / f'{reference}-{seed}.json').read_text())
        same = {k: r[k] == ref[k] for k in PHYS}
        assert all(same.values()), (seed, same)
    events = []
    for path in r['packet_event_csv']:
        with Path(path).open(newline='') as f:
            events.extend(e for e in csv.DictReader(f) if 101 <= int(e['patient_id']) <= 110)
    life = load_lifecycle(seed, r['packet_event_csv'])
    icu = [p for p in r['per_patient'] if p['ward'] == 11]
    deadlines = r['deadline_validation']['by_patient']
    summary.append(dict(
        seed=seed, icu_peak_s=max(p['peak_aoi_s'] for p in icu),
        icu_mean_aoi_s=float(np.mean([p['mean_aoi_s'] for p in icu])),
        icu_generated=sum(p['generated'] for p in icu), icu_received=sum(p['received'] for p in icu),
        icu_pdr=sum(p['received'] for p in icu) / sum(p['generated'] for p in icu),
        icu_deadline_matured=sum(deadlines[str(p['patient_id'])]['matured'] for p in icu),
        icu_deadline_violations=sum(deadlines[str(p['patient_id'])]['violations'] for p in icu),
        hospital_generated=r['generated'], hospital_received=r['received'], hospital_pdr=r['pdr'],
        hospital_discretionary_handovers=r['ap_changes']['discretionary'],
        hospital_forced_handovers=r['ap_changes']['forced'],
        icu_handover_confirmations=sum(p['handover_confirmations'] for p in icu),
        icu_mac_retries=sum(p['retries'] for p in icu),
        icu_mac_final_failures=sum(p['mac_final_failed'] for p in icu)))
    for patient in icu:
        pid = patient['patient_id']
        own = [e for e in events if int(e['patient_id']) == pid]
        station = int(own[0]['station'])
        gen_ts = {int(e['sequence']): float(e['generation_s']) for e in own if e['event'] == 'generated'}
        received = sorted((e for e in own if e['event'] == 'received'), key=lambda e: float(e['server_receive_s']))
        # Accounting check: every received packet carries its original generation timestamp.
        for e in received:
            assert abs(gen_ts[int(e['sequence'])] - float(e['generation_s'])) < 1e-9, (seed, pid, e)
        latest, peak, pe, g0 = 1., 0., None, 1.
        for e in received:
            rx, g = float(e['server_receive_s']), float(e['generation_s'])
            if rx - latest > peak: peak, pe, g0 = rx - latest, e, latest
            latest = max(latest, g)
        # The reported peak also includes the still-open age at the observation end
        # (no delivery since the latest valid generation). Count it, do not drop it.
        end = r['deadline_validation']['observation_end_s']
        open_at_end = end - latest > peak
        if open_at_end:
            peak, g0 = end - latest, latest
        assert abs(peak - patient['peak_aoi_s']) < 1e-6, (seed, pid, peak, patient['peak_aoi_s'])
        if open_at_end:
            nxt = sorted(float(e['generation_s']) for e in own if e['event'] == 'generated' and float(e['generation_s']) > latest)
            R, G1, seq = end, (nxt[0] if nxt else end), -1
        else:
            R, G1, seq = float(pe['server_receive_s']), float(pe['generation_s']), int(pe['sequence'])
        mine = [x for x in life if x['patient_id'] == pid]
        win = [x for x in mine if G1 <= x['time_s'] <= R]
        # STA state at G1 from the full trace.
        state = 'assoc'
        for x in mine:
            if x['time_s'] > G1: break
            if x['event'] == 'assoc': state = 'assoc'
            elif x['event'] == 'deassoc': state = 'unassoc'
            elif x['event'] in ('begin_target_scan', 'request_unassociated_recovery'): state = 'scan'
            elif x['event'] == 'queue_disassociation' and state == 'assoc': state = 'assoc_pending'
        # Walk events and accumulate phase durations (seconds) over [G1, R].
        lab = {'assoc': 1, 'assoc_pending': 2, 'unassoc': 3, 'scan': 4}
        durations = dict.fromkeys(LABELS, 0.); durations[LABELS[0]] = G1 - g0
        segs = [(g0, G1, 0)]
        t, cur = G1, state
        for x in win:
            nxt = cur
            if x['event'] == 'assoc': nxt = 'post'
            elif x['event'] == 'deassoc':
                # A local deassociation that the simulator itself started for the target scan
                # is followed at the same instant by begin_target_scan/recovery.
                nxt = 'unassoc'
            elif x['event'] in ('begin_target_scan', 'request_unassociated_recovery'): nxt = 'scan'
            elif x['event'] == 'queue_disassociation' and cur == 'assoc': nxt = 'assoc_pending'
            if nxt != cur:
                k = 5 if cur == 'post' else lab[cur]
                durations[LABELS[k]] += x['time_s'] - t; segs.append((t, x['time_s'], k))
                t, cur = x['time_s'], nxt
        k = 5 if cur == 'post' else lab[cur]
        durations[LABELS[k]] += R - t; segs.append((t, R, k))
        tx = [x for x in win if x['event'] == 'tx_data']
        dest = {}
        for x in tx:
            to = re.search(r'to=(\S+)', x['detail']).group(1); dest[to] = dest.get(to, 0) + 1
        row = dict(
            seed=seed, patient_id=pid, station=station, peak_s=peak, open_at_observation_end=open_at_end,
            previous_latest_generation_abs_s=g0, sample_sequence=seq, sample_generation_abs_s=G1,
            server_receive_abs_s=R, sample_sojourn_s=R - G1,
            **{f'phase_{i}_{LABELS[i].split(",")[0].split(" (")[0].replace(" ", "_")}{"_" + LABELS[i].split(", ")[1].replace(" ", "_").replace("/", "_") if ", " in LABELS[i] else ""}_s': durations[LABELS[i]] for i in range(6)},
            dominant_phase=max(LABELS, key=lambda k: durations[k]),
            data_tx_attempts=len(tx), data_tx_retries=sum('retry=1' in x['detail'] for x in tx),
            mac_data_failed=sum(x['event'] == 'mac_data_failed' for x in win),
            mac_final_failed=sum(x['event'] == 'mac_final_failed' for x in win),
            app_retries=sum(x['event'] == 'app_retry' for x in win),
            data_tx_by_destination=json.dumps(dest),
            handover_requests=sum(x['event'] == 'queue_disassociation' for x in win),
            disassociation_acked=sum(x['event'] == 'disassociation_acked' for x in win),
            local_deassociations=sum(x['event'] == 'deassoc' for x in win),
            associations=sum(x['event'] == 'assoc' for x in win),
            undelivered_generations_in_window=sum(1 for e in own if e['event'] == 'generated' and g0 < float(e['generation_s']) < R
                                                   and int(e['sequence']) != seq and not any(int(q['sequence']) == int(e['sequence']) and float(q['server_receive_s']) <= R for q in received)))
        peaks.append(row)
        compact = [dict(time_s=x['time_s'], event=x['event'], detail=x['detail']) for x in mine
                   if g0 - 0.5 <= x['time_s'] <= R + 0.05 and x['event'] not in ('beacon', 'tx_mgmt_ctrl')]
        beacons = [x for x in mine if g0 - 0.5 <= x['time_s'] <= R + 0.05 and x['event'] == 'beacon']
        windows.append(dict(seed=seed, patient_id=pid, station=station, peak_s=peak, segments=segs,
                            events=compact, beacon_count=len(beacons),
                            last_beacon_by_bssid={b['detail'].split()[0]: b['time_s'] for b in beacons}))


def write_csv(path, rows):
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)


write_csv(out('seed-results.csv'), summary)
out('seed-results.json').write_text(json.dumps(summary, indent=2))
write_csv(out('icu-patient-peaks.csv'), peaks)
out('peak-windows.jsonl').write_text(''.join(json.dumps(w) + '\n' for w in windows))
worst = [max((p for p in peaks if p['seed'] == s), key=lambda p: p['peak_s']) for s in SEEDS]
out('worst-peaks.json').write_text(json.dumps(worst, indent=2))
# Aggregate phase attribution over all 30 patient peaks.
phase_cols = [k for k in peaks[0] if k.startswith('phase_')]
agg = {k: dict(total_s=sum(p[k] for p in peaks), share=sum(p[k] for p in peaks) / sum(p['peak_s'] for p in peaks)) for k in phase_cols}
agg['dominant_phase_counts'] = {l: sum(p['dominant_phase'] == l for p in peaks) for l in LABELS}
out('phase-attribution.json').write_text(json.dumps(agg, indent=2))

fig, ax = plt.subplots(figsize=(10, 7), layout='constrained')
ylabels = []
for i, w in enumerate(sorted(windows, key=lambda w: (w['seed'], w['patient_id']))):
    for a, b, k in w['segments']:
        ax.barh(i, b - a, left=a - w['segments'][0][0], color=COLORS[k], height=.8)
    ylabels.append(f"{w['seed']}/{w['patient_id']}")
ax.axvline(.5, color='black', ls='--', lw=.8)
ax.set_yticks(range(len(ylabels)), ylabels, fontsize=6); ax.invert_yaxis()
ax.set_xlabel('Seconds from previous latest valid generation to server receive (= peak AoI)')
ax.set_title(f'ICU per-patient peak AoI decomposition ({prefix}; packet simulation)')
ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=c) for c in COLORS] + [plt.Line2D([], [], color='black', ls='--')],
          labels=LABELS + ['500 ms target'], fontsize=7, loc='lower right', frameon=False)
fig.savefig(out('peak-decomposition.png'), dpi=300)
print(json.dumps(summary, indent=1)); print(json.dumps(worst, indent=1)); print(json.dumps(agg, indent=1))
