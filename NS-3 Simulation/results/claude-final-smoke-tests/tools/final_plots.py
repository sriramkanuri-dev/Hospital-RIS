#!/usr/bin/env python3
"""300-DPI PNG graphs for CLAUDE_FINAL_SMOKE_TEST_REPORT.docx, drawn only from recorded evidence files."""
from __future__ import annotations

import csv
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

EVID = Path(__file__).resolve().parents[1]
PKG = EVID.parents[1]
RUNS, MET, LOGS, OUT = EVID / 'runs', EVID / 'metrics', EVID / 'logs', EVID / 'graphs'
OUT.mkdir(exist_ok=True)
BLUE, ORANGE, AQUA, GREY, INK = '#257de0', '#f47230', '#00b894', '#8a94a6', '#1f2933'
plt.rcParams.update({'font.size': 9, 'axes.titlesize': 10.5, 'axes.titleweight': 'bold', 'axes.spines.top': False,
                     'axes.spines.right': False, 'axes.grid': True, 'grid.color': '#e4e7eb', 'grid.linewidth': .6,
                     'axes.grid.axis': 'y', 'axes.edgecolor': '#9aa5b1', 'axes.labelcolor': INK, 'xtick.color': INK, 'ytick.color': INK,
                     'legend.frameon': False, 'savefig.dpi': 300, 'savefig.bbox': 'tight'})
manifest = {}
J = lambda p: json.loads(Path(p).read_text())


def save(fig, name, sources, note):
    fig.savefig(OUT / name, dpi=300)
    plt.close(fig)
    manifest[name] = {'sources': [str(Path(s).relative_to(PKG)) if str(s).startswith(str(PKG)) else str(s) for s in sources],
                      'description': note}


def ticks(path):
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def junit(path):
    root = ET.parse(path).getroot(); s = root if root.tag == 'testsuite' else root[0]
    t, f, e, k = (int(s.get(x, 0)) for x in ('tests', 'failures', 'errors', 'skipped'))
    return t - f - e - k, f + e, k


# 1 ---- test status overview
def fig_tests():
    rows = []
    rows.append(('Repository suite (pytest)', *junit(LOGS / 'repository-suite-final.xml')))
    rows.append(('NS-3 package suite (pytest)', *junit(LOGS / 'package-tests-final.xml')))
    browser = [J(RUNS / f'browser/{m}-browser-results.json') for m in ('plain', 'replay', 'live')]
    rows.append(('Browser checks (Chrome, 3 modes)', sum(b['passed'] for b in browser), sum(b['failed'] for b in browser), 0))
    ws = J(RUNS / 'website-smoke/website-controls-smoke.json')
    rows.append(('Website control smoke', sum(bool(v) for v in ws.values()), sum(not v for v in ws.values()), 0))
    modes = [l.split() for l in (LOGS / 'campaign-modes.out').read_text().splitlines() if 'exit=' in l]
    ok = sum((n == 'static-rejection' and c == 'exit=1') or (n != 'static-rejection' and c == 'exit=0') for n, c in modes)
    rows.append(('Run modes and controllers', ok, len(modes) - ok, 0))
    rob = J(MET / 'robustness.json')
    cases = rob['invalid_inputs']
    good = sum(1 for c in cases if not c['traceback'] and c['exit_code'] in (1, 2) and not c['output_written'])
    cc = rob['ctrl_c']; cc_ok = cc['exit_code'] == 130 and cc['orphan_ns3_processes'] == 0 and cc['result_json_still_valid']
    rows.append(('Invalid inputs and Ctrl+C', good + cc_ok, len(cases) + 1 - good - cc_ok, 0))
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    names = [r[0] for r in rows][::-1]; p = np.array([r[1] for r in rows][::-1]); f = np.array([r[2] for r in rows][::-1]); k = np.array([r[3] for r in rows][::-1])
    ax.barh(names, p, color=AQUA, label='passed', height=.55)
    ax.barh(names, f, left=p, color=ORANGE, label='failed', height=.55)
    ax.barh(names, k, left=p + f, color=GREY, label='skipped', height=.55)
    for i, (a, b, c) in enumerate(zip(p, f, k)):
        ax.text(a + b + c + max(p) * .01, i, f'{a} passed' + (f', {b} failed' if b else '') + (f', {c} skipped' if c else ''), va='center', fontsize=8, color=INK)
    ax.set_xlim(0, max(p) * 1.35); ax.set_xlabel('Checks'); ax.grid(axis='y', visible=False); ax.grid(axis='x', visible=True)
    ax.set_title('Final status: every suite passes after the corrections')
    ax.legend(loc='lower right', ncol=3)
    save(fig, 'g01-test-status.png', [LOGS / 'repository-suite-final.xml', LOGS / 'package-tests-final.xml', RUNS / 'browser',
                                       RUNS / 'website-smoke', LOGS / 'campaign-modes.out', MET / 'robustness.json'],
         'Pass/fail/skip counts per test campaign after all corrections.')


# 2 ---- epoch resets vs persistent
def fig_epoch():
    study = J(MET / 'epoch-study.json')['rows']
    by = {}
    for r in study: by.setdefault(r['epochs'], []).append(r['pdr'])
    n = sorted(by); mean = [100 * np.mean(by[k]) for k in n]
    pers = [J(RUNS / f'persistent-vs-epoch/persistent-8s-seed{s}.json')['pdr'] for s in (2711, 2712, 2713)]
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    for k in n:
        ax.scatter([k] * len(by[k]), [100 * v for v in by[k]], color=BLUE, alpha=.35, s=14, zorder=2)
    ax.plot(n, mean, color=BLUE, marker='o', ms=6, lw=2, label='epoch mode: ns-3 rebuilt every epoch (mean of 3 seeds)', zorder=3)
    ax.axhline(100 * np.mean(pers), color=AQUA, lw=2, label=f'persistent mode: one network, 8 control ticks ({100*np.mean(pers):.2f}%)')
    for k, m in zip(n, mean):
        ax.annotate(f'{m:.2f}%', (k, m), textcoords='offset points', xytext=(6, -12), fontsize=8)
    ax.set_xscale('log', base=2); ax.set_xticks(n); ax.set_xticklabels([f'{k}\n({8/k:g} s)' for k in n])
    ax.set_xlabel('Number of controller epochs for the same 8 s of traffic (epoch length)'); ax.set_ylabel('Packet delivery ratio (%)')
    ax.set_title('Persistent ns-3 removes the epoch-reset delivery loss'); ax.legend(loc='lower left')
    save(fig, 'g02-epoch-vs-persistent-pdr.png', [MET / 'epoch-study.json', RUNS / 'persistent-vs-epoch'],
         'PDR for the same 8 s of traffic, seeds 2711-2713: epoch mode with 1-16 rebuilds vs persistent mode.')


# 3 ---- TPC rules: per-patient PDR and energy decomposition
def fig_tpc():
    base = RUNS / 'energy-consistency'
    runs = {'Python rule\nonly': 'python-rule', 'Receiver-aware\nTPC': 'receiver-aware', 'TPC off': 'tpc-off'}
    data = {k: J(base / f'seed1603-{v}.json') for k, v in runs.items()}
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.4, 3.5), gridspec_kw={'width_ratios': [1.1, 1]})
    for i, (name, d) in enumerate(data.items()):
        pdr = [100 * p['pdr'] for p in d['per_patient']]
        jitter = np.random.default_rng(1).uniform(-.18, .18, len(pdr))
        a.scatter(i + jitter, pdr, s=8, alpha=.55, color=[ORANGE, BLUE, GREY][i])
        a.text(i, 103, f"{100*d['pdr']:.2f}%", ha='center', fontsize=8.5, fontweight='bold')
    a.set_xticks(range(3)); a.set_xticklabels(list(data), fontsize=8); a.set_ylim(-5, 108)
    a.set_ylabel('Per-patient PDR (%)'); a.set_title('(a) Delivery per patient')
    comps = [('sampling_j', 'Sampling', GREY), ('radio_data_j', 'Data radio', BLUE), ('radio_overhead_j', 'Mgmt/control frames', ORANGE)]
    bottom = np.zeros(3)
    for key, label, colour in comps:
        vals = np.array([1e6 * d['energy'][key] / d['generated'] for d in data.values()])
        b.bar(range(3), vals, bottom=bottom, color=colour, label=label, width=.6, edgecolor='white', linewidth=1)
        bottom += vals
    for i, v in enumerate(bottom): b.text(i, v + 8, f'{v:.0f}', ha='center', fontsize=8.5, fontweight='bold')
    b.set_xticks(range(3)); b.set_xticklabels(list(data), fontsize=8); b.set_ylabel('Sensor energy per generated packet (µJ)')
    b.set_title('(b) Energy per packet'); b.legend(fontsize=7.5, loc='upper left'); b.set_ylim(0, max(bottom) * 1.25)
    fig.suptitle('Seed 1603, 8 s: the simulator TPC rule alone loses packets in ns-3', fontsize=10.5, fontweight='bold', y=1.02)
    save(fig, 'g03-tpc-rules.png', [base], 'Per-patient PDR and per-packet sensor energy for three TPC rules (persistent ns-3).')


# 4 ---- RSSI floor explanation
def fig_rssi():
    d = J(RUNS / 'persistent-dev/fixed-tpc-python-rule-seed9001.json')
    pts = [(p['rx_signal_dbm_at_nominal_power'] + p['final_tx_power_dbm'] - 10 * np.log10(50), 100 * p['pdr'])
           for p in d['per_patient'] if p['rx_signal_dbm_at_nominal_power'] is not None]
    x, y = np.array(pts).T
    fig, ax = plt.subplots(figsize=(7.2, 3.3))
    ax.axvspan(min(x) - 1, -82, color=ORANGE, alpha=.08)
    ax.axvline(-82, color=ORANGE, lw=1.5, ls='--')
    ax.text(-81.7, 50, '← ns-3 preamble-detection\n   minimum RSSI −82 dBm', ha='left', fontsize=8, color=ORANGE)
    ax.scatter(x, y, s=16, color=BLUE, alpha=.7)
    ax.set_xlabel('Predicted RSSI at the associated AP after the simulator TPC rule (dBm)')
    ax.set_ylabel('Patient PDR (%)')
    ax.set_title('Every patient pushed to −82 dBm or below stopped delivering')
    save(fig, 'g04-tpc-rssi-floor.png', [RUNS / 'persistent-dev/fixed-tpc-python-rule-seed9001.json'],
         'Seed 9001, 10 s, simulator SINR-only TPC rule: patient PDR against predicted post-TPC RSSI.')


# 5/6 ---- one-hour battery validation, stopped six-hour traces, six-hour ESTIMATE
ONE = {'Receiver-aware TPC, seed 9101': ('tpc-receiver-aware-seed9101', BLUE), 'Receiver-aware TPC, seed 9102': ('tpc-receiver-aware-seed9102', AQUA),
       'TPC off, seed 9101': ('notpc-seed9101', ORANGE), 'Simulator TPC rule, seed 9101': ('tpc-python-rule-seed9101', GREY)}
PARTIAL = {'Receiver-aware TPC, seed 9101': ('fixed-tpc-seed9101', BLUE), 'Receiver-aware TPC, seed 9102': ('fixed-tpc-seed9102', AQUA),
           'TPC off, seed 9101': ('fixed-notpc-seed9101', ORANGE)}


def fig_six_battery():
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.6, 3.6))
    for name, (stem, colour) in ONE.items():
        t = ticks(RUNS / f'one-hour/{stem}.ticks.jsonl')
        m = np.array([r['time_s'] for r in t]) / 60
        a.plot(m, [r['battery_min_j'] for r in t], color=colour, lw=1.8, label=name)
        final = J(RUNS / f'one-hour/{stem}.json')
        a.annotate(f"{final['energy']['battery_final_min_j']:.2f} J", (m[-1], t[-1]['battery_min_j']), xytext=(3, 0),
                   textcoords='offset points', fontsize=7.5, color=colour, va='center')
    a.set_xlabel('Simulated time (min)'); a.set_ylabel('Minimum sensor battery (J)'); a.set_xlim(0, 72)
    a.set_title('(a) Executed one-hour outage'); a.legend(fontsize=6.8, loc='lower left')
    for name, (stem, colour) in ONE.items():
        if 'Simulator' in name: continue
        d = J(RUNS / f'one-hour/{stem}.json')
        spent_1h = [32. - p['battery_final_j'] for p in d['per_patient']]
        est = 32. - 6 * max(spent_1h)
        b.plot([0, 1], [32, 32 - max(spent_1h)], color=colour, lw=2)
        b.plot([1, 6], [32 - max(spent_1h), est], color=colour, lw=1.4, ls='--')
        b.annotate(f'ESTIMATE {est:.1f} J', (6, est), xytext=(4, 0), textcoords='offset points', fontsize=7.5, color=colour, va='center')
    b.axhline(.01, color=INK, lw=.8, ls=':'); b.axhline(0, color=INK, lw=.5)
    b.text(.1, 1, 'cold start 0.01 J', fontsize=7)
    b.set_xlim(0, 7.6); b.set_xlabel('Time (h)'); b.set_ylabel('Weakest sensor battery (J)')
    b.set_title('(b) Six-hour ESTIMATE (not simulated)')
    b.text(3.3, 30, 'solid: executed 1 h\ndashed: linear projection', fontsize=7.5)
    save(fig, 'g05-one-hour-battery.png', [RUNS / 'one-hour'],
         'Executed one-hour outage (minimum battery) and a clearly labelled linear six-hour estimate from the measured per-sensor rate.')


def fig_six_qos():
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.4, 3.2))
    for name, (stem, colour) in ONE.items():
        t = ticks(RUNS / f'one-hour/{stem}.ticks.jsonl')
        m = np.array([r['time_s'] for r in t]) / 60
        a.plot(m, [100 * r['tick_pdr'] for r in t], color=colour, lw=.9, label=name)
        b.plot(m, [1000 * r['tick_weighted_aoi_s'] for r in t], color=colour, lw=.9, label=name)
    a.set_ylabel('PDR per 10 s tick (%)'); a.set_xlabel('Simulated time (min)'); a.set_title('(a) Delivery')
    b.set_ylabel('Weighted AoI per 10 s tick (ms)'); b.set_xlabel('Simulated time (min)'); b.set_title('(b) Freshness')
    b.set_yscale('log'); a.legend(fontsize=6.5)
    save(fig, 'g06-one-hour-qos.png', [RUNS / 'one-hour'], 'Per-tick PDR and priority-weighted AoI over the one-hour runs.')


def fig_partial():
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    for name, (stem, colour) in PARTIAL.items():
        t = ticks(RUNS / f'six-hour-stopped-partial/{stem}.ticks.jsonl')
        h = np.array([r['time_s'] for r in t]) / 3600
        ax.plot(h, [r['battery_min_j'] for r in t], color=colour, lw=1.8, label=f'{name} (stopped at {h[-1]:.2f} h)')
    ax.axvline(6, color=GREY, lw=.8, ls='--'); ax.text(5.95, 30, '6 h target (not reached)', ha='right', fontsize=7.5, color=GREY)
    ax.set_xlim(0, 6.2); ax.set_xlabel('Simulated time (h)'); ax.set_ylabel('Minimum sensor battery (J)')
    ax.set_title('Six-hour runs stopped on request: measured data up to the stop time only')
    ax.legend(fontsize=7.5, loc='lower left')
    save(fig, 'g13-stopped-six-hour-traces.png', [RUNS / 'six-hour-stopped-partial'],
         'Minimum battery of the stopped six-hour runs, measured up to the stop time (no extrapolation).')


# 7 ---- memory
def fig_memory():
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.4, 3.2))
    for stem, colour, label in (('before-fix', ORANGE, 'before fix'), ('after-fix', AQUA, 'after fix')):
        t = ticks(RUNS / f'memory-leak/{stem}.ticks.jsonl')
        a.plot([r['time_s'] for r in t], [r['rss_mib'] for r in t], color=colour, lw=2, marker='o', ms=3, label=label)
    a.set_xlabel('Simulated time (s), 10 s ticks'); a.set_ylabel('Runner resident memory (MiB)')
    a.set_title('(a) Reference-cycle leak, 300 s run'); a.legend()
    for name, (stem, colour) in PARTIAL.items():
        t = ticks(RUNS / f'six-hour-stopped-partial/{stem}.ticks.jsonl')
        h = np.array([r['time_s'] for r in t]) / 3600
        b.plot(h, [r['rss_mib'] for r in t], color=colour, lw=1.4, label=f'{name}: runner')
        b.plot(h, [r['ns3_rss_mib'] or np.nan for r in t], color=colour, lw=1, ls='--', label=f'{name}: 3 ns-3 groups')
    b.set_xlabel('Simulated time (h)'); b.set_ylabel('Resident memory (MiB)'); b.set_title('(b) Long runs after the fix (up to 4.7 h)')
    b.legend(fontsize=6.5); b.set_ylim(0, None)
    save(fig, 'g07-memory.png', [RUNS / 'memory-leak', RUNS / 'six-hour-stopped-partial'], 'Runner and ns-3 resident memory before/after the leak fix.')


# 8 ---- controller comparison
def fig_controllers():
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.4), sharey=True)
    for ax, folder, title in ((axes[0], 'controller-comparison', '(a) Watchdog off'), (axes[1], 'controller-comparison-watchdog3', '(b) Re-association watchdog, 3 ticks')):
        seeds = list(range(9201, 9207)); w = .26
        for i, (c, colour) in enumerate((('fixed', BLUE), ('heuristic', ORANGE), ('mahdrl', AQUA))):
            vals = [1000 * J(RUNS / f'{folder}/{c}-seed{s}.json')['priority_weighted_aoi_s'] for s in seeds]
            ax.bar(np.arange(6) + (i - 1) * w, vals, width=w, color=colour, label={'mahdrl': 'MAHDRL'}.get(c, c.capitalize()),
                   edgecolor='white', linewidth=.8)
        ax.set_xticks(range(6)); ax.set_xticklabels(seeds, fontsize=8); ax.set_yscale('log'); ax.set_title(title)
        ax.set_xlabel('Held-out seed (120 s each)')
    axes[0].set_ylabel('Priority-weighted AoI (ms, log scale)'); axes[0].legend(fontsize=8)
    fig.suptitle('MAHDRL equals the fixed geometry baseline; seed 9203 is one silenced ICU sensor', fontsize=10.5, fontweight='bold', y=1.03)
    save(fig, 'g08-controller-comparison.png', [RUNS / 'controller-comparison', RUNS / 'controller-comparison-watchdog3'],
         'Matched comparison: weighted AoI per seed for fixed, heuristic and MAHDRL, without and with the watchdog.')


# 9 ---- per-patient SINR
def fig_sinr():
    d = J(RUNS / 'one-hour/notpc-seed9101.json')
    db = sorted(10 * np.log10(p['mean_sinr_linear']) for p in d['per_patient'] if p['mean_sinr_linear'])
    agg = J(EVID.parents[0] / 'smoke-tests/metrics/sinr-audit.json')
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    ax.bar(range(len(db)), db, color=BLUE, width=.85)
    old = 10 * np.log10(agg['aggregate_mean_rx_sinr_linear'])
    ax.axhline(old, color=ORANGE, lw=1.5, ls='--', label=f'previous aggregate mean over all frame types: {old:.1f} dB')
    ax.axhline(10, color=INK, lw=1.2, ls=':', label='TPC target SINR: 10 dB')
    ax.legend(loc='upper left', fontsize=8); ax.set_ylim(0, 50)
    ax.set_xlabel('Patients, sorted'); ax.set_ylabel('Mean data-frame SINR at associated AP (dB)')
    ax.set_title(f'Patient-specific SINR spans {db[0]:.1f}–{db[-1]:.1f} dB (nominal power)')
    save(fig, 'g09-patient-sinr.png', [RUNS / 'one-hour/notpc-seed9101.json', EVID.parents[0] / 'smoke-tests/metrics/sinr-audit.json'],
         'Per-patient mean SINR of uplink data frames decoded by the associated AP.')


# 10 ---- historical reproduction
def fig_history():
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    labels, rec, nem, fix = [], [], [], []
    for s in (2701, 2702, 2703):
        a = J(PKG / f'results/closed-loop-v4/heuristic-seed{s}.json')['epochs']
        b = J(RUNS / f'historical-closed-loop/nemotron-clock/heuristic-seed{s}.json')['epochs']
        c = J(RUNS / f'historical-closed-loop/fixed-clock/heuristic-seed{s}.json')['epochs']
        for x, y, z in zip(a, b, c):
            labels.append(f"{s}\ne{x['epoch']}"); rec.append(1000 * x['aoi']['priority_weighted_mean_aoi_s'])
            nem.append(1000 * y['aoi']['priority_weighted_mean_aoi_s']); fix.append(1000 * z['aoi']['priority_weighted_mean_aoi_s'])
    i = np.arange(len(labels)); w = .27
    ax.bar(i - w, rec, w, color=GREY, label='recorded (closed-loop-v4)')
    ax.bar(i, nem, w, color=ORANGE, label='Nemotron epoch clock (+0.25 s per epoch)')
    ax.bar(i + w, fix, w, color=AQUA, label='after D12 fix (historical clock)')
    ax.set_xticks(i); ax.set_xticklabels(labels, fontsize=7.5); ax.set_ylabel('Priority-weighted AoI (ms)')
    ax.set_title('Historical closed-loop results reproduce exactly again'); ax.legend(fontsize=7.5, loc='upper left')
    ax.set_ylim(0, max(nem) * 1.3)
    save(fig, 'g10-historical-reproduction.png', [PKG / 'results/closed-loop-v4', RUNS / 'historical-closed-loop'],
         'Weighted AoI per epoch: recorded, Nemotron clock, corrected clock (seeds 2701-2703).')


# 11 ---- performance
def fig_perf():
    perf = J(MET / 'performance-summary.json')
    names = [r['label'] for r in perf['rows']]; speed = [r['simulated_s_per_wall_s'] for r in perf['rows']]
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    ax.barh(names[::-1], speed[::-1], color=[BLUE if 'persistent' in n.lower() else GREY for n in names[::-1]], height=.55)
    for k, v in enumerate(speed[::-1]): ax.text(v + .05, k, f'{v:.2f}×', va='center', fontsize=8)
    ax.axvline(1, color=ORANGE, lw=1, ls='--'); ax.text(1.1, -.9, 'real time (1×)', color=ORANGE, fontsize=8); ax.set_ylim(-1.2, len(names) - .4)
    ax.set_xlabel('Simulated seconds per wall-clock second (idle machine)'); ax.grid(axis='y', visible=False); ax.grid(axis='x', visible=True)
    ax.set_title('Simulation speed, whole 110-sensor hospital')
    save(fig, 'g11-speed.png', [MET / 'performance-summary.json'], 'Simulation speed by mode on the idle laptop.')


# 12 ---- association watchdog
def fig_watchdog():
    base = RUNS / 'arp-diagnosis'
    runs = {'ns-3\ndefault': 'fixed-seed9203.json', 'ARP dead\ntime 1 s': 'fixed-seed9203-dead1s.json',
            'Watchdog,\n3 ticks': 'fixed-seed9203-watchdog3.json'}
    fig, (a, b) = plt.subplots(1, 2, figsize=(7.4, 3.1))
    for i, (name, f) in enumerate(runs.items()):
        d = J(base / f); p = next(x for x in d['per_patient'] if x['patient_id'] == 103)
        a.bar(i, 100 * p['pdr'], color=[ORANGE, ORANGE, AQUA][i], width=.6)
        a.text(i, 100 * p['pdr'] + 2, f"{p['received']}/{p['generated']}", ha='center', fontsize=8)
        b.bar(i, 1000 * d['priority_weighted_aoi_s'], color=[ORANGE, ORANGE, AQUA][i], width=.6)
        b.text(i, 1000 * d['priority_weighted_aoi_s'] * 1.03, f"{1000*d['priority_weighted_aoi_s']:.0f} ms", ha='center', fontsize=8)
    for ax in (a, b): ax.set_xticks(range(3)); ax.set_xticklabels(list(runs), fontsize=7.5)
    a.set_ylabel('ICU patient 103 PDR (%)'); a.set_ylim(0, 112); a.set_title('(a) Silenced ICU sensor')
    b.set_ylabel('Hospital weighted AoI (ms)'); b.set_title('(b) Whole hospital')
    fig.suptitle('Seed 9203: an association mismatch, not ARP timing, silenced one sensor', fontsize=10.5, fontweight='bold', y=1.03)
    save(fig, 'g12-association-watchdog.png', [base], 'Seed 9203, 120 s: patient 103 and hospital AoI under three recovery settings.')


for fn in (fig_tests, fig_epoch, fig_tpc, fig_rssi, fig_six_battery, fig_six_qos, fig_partial, fig_memory, fig_controllers,
           fig_sinr, fig_history, fig_perf, fig_watchdog):
    try:
        fn(); print('ok', fn.__name__)
    except (FileNotFoundError, KeyError) as error:
        print('skipped', fn.__name__, '-', error)
(OUT / 'manifest.json').write_text(json.dumps(manifest, indent=2))
