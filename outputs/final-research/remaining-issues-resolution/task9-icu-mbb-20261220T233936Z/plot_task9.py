"""Task 9 PNG figures (palette: dataviz reference categorical slots, validated; values labelled)."""
import csv, json
from pathlib import Path
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
OUT = Path(__file__).resolve().parent
C = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17']
INK, MUTED, GRID = '#1f1f1f', '#6b6b6b', '#e6e6e6'
plt.rcParams.update({'font.size': 9, 'axes.edgecolor': GRID, 'axes.labelcolor': INK, 'xtick.color': MUTED,
                     'ytick.color': INK, 'axes.spines.top': False, 'axes.spines.right': False})
rows = list(csv.DictReader((OUT / 'summary-B0_A_mbb_G_guard_R_risaware_GR_AG_AGR_AD_E_all_E2_E_C.csv').open()))
rows += [dict(r, arm={'F1beacon5': 'T8_F1beacon5', 'F2ctl025': 'T8_F2ctl025'}[r['arm']])
         for r in csv.DictReader((OUT / 'task8-summary-copy.csv').open()) if r['arm'] != 'B0']
label = {'B0': 'Baseline (validated)', 'T8_F1beacon5': 'C: beacon-loss trigger 5 (Task 8)',
         'T8_F2ctl025': 'D: control 0.25 s (Task 8)', 'A_mbb': 'A: make-before-break',
         'G_guard': 'Residence guard', 'R_risaware': 'Association-aware RIS', 'GR': 'Guard + aware RIS',
         'AG': 'A + guard', 'AGR': 'A + guard + aware RIS', 'AD': 'A + D',
         'E_all': 'E: A + D + guard + aware RIS', 'E2': 'E + model-verified target', 'E_C': 'E + C (beacon trigger 5)'}
order = list(label)
fig, (ax, bx) = plt.subplots(1, 2, figsize=(12, 6), sharey=True, gridspec_kw={'width_ratios': [3, 2]})
for i, arm in enumerate(order):
    for j, seed in enumerate(('97301', '97302', '97303')):
        r = next(x for x in rows if x['arm'] == arm and x['seed'] == seed)
        y = i + (j - 1) * .22
        ax.plot(float(r['icu_peak_ms']), y, 'o', ms=6, color=C[j], mec='white', mew=1.5, label=f'Seed {seed}' if i == 0 else None)
        bx.barh(y, int(r['icu_patients_over_500ms']), .2, color=C[j])
        bx.text(int(r['icu_patients_over_500ms']) + .15, y, r['icu_patients_over_500ms'], va='center', fontsize=7, color=INK)
ax.axvline(500, color=INK, lw=1, ls='--'); ax.text(510, -0.9, '500 ms target', fontsize=8, color=INK)
ax.set_yticks(range(len(order))); ax.set_yticklabels([label[a] for a in order]); ax.invert_yaxis()
ax.set_xlabel('Maximum ICU AoI over 10 patients (ms)'); ax.grid(axis='x', color=GRID); ax.legend(loc='lower right', frameon=False)
bx.set_xlabel('ICU patients with peak > 500 ms (of 10)'); bx.set_xlim(0, 11); bx.grid(axis='x', color=GRID)
fig.suptitle('Task 9: ICU peak AoI by arm, matched seeds 97301–97303 (ns-3, 60 s dynamic)', color=INK)
fig.tight_layout(); fig.savefig(OUT / 'task9-icu-peak-by-arm.png', dpi=200); plt.close(fig)

phases = [('phase_0_cadence_s', 'Sampling cadence'), ('phase_1_associated_before_handover_request_s', 'On failing link, before request'),
          ('phase_2_associated_handover_disassociation_pending_s', 'Disassociation ACK pending'),
          ('phase_3_unassociated_target_scan_withheld_s', 'Unassociated, scan withheld'),
          ('phase_4_target_scan_and_association_s', 'Target scan + association'), ('phase_5_post-association_delivery_s', 'Post-association delivery')]
arms = [('Baseline', 'B0trace-phase-attribution.task8-copy.json'), ('A: make-before-break', 'A_mbbtrace-phase-attribution.json'),
        ('E: A + D + guard + aware RIS', 'E_alltrace-phase-attribution.json')]
fig, ax = plt.subplots(figsize=(11, 3.4))
for i, (name, f) in enumerate(arms):
    a = json.load(open(OUT / f)); left = 0
    for k, (key, pname) in enumerate(phases):
        s = a[key]['total_s']
        ax.barh(i, s, left=left, color=C[k], edgecolor='white', linewidth=2, label=pname if i == 0 else None)
        if s > .9: ax.text(left + s / 2, i, f"{100 * a[key]['share']:.0f}%", ha='center', va='center', fontsize=7, color=INK)
        left += s
    ax.text(left + .2, i, f'{left:.1f} s total', va='center', fontsize=8, color=INK)
ax.set_yticks(range(3)); ax.set_yticklabels([a for a, _ in arms]); ax.invert_yaxis()
ax.set_xlabel('Summed ICU peak-window time over 30 patient-seed peaks (s)'); ax.grid(axis='x', color=GRID)
ax.legend(ncol=3, fontsize=7, frameon=False, loc='upper center', bbox_to_anchor=(.5, -.28))
ax.set_title('Where the ICU peak time goes (observation-only lifecycle traces)', color=INK)
fig.tight_layout(); fig.savefig(OUT / 'task9-peak-phase-composition.png', dpi=200); plt.close(fig)

cats = [('A-held', 'Current AP predicted infeasible; held by 2 s residence'), ('A', 'Current AP predicted infeasible; move requested, not executed'),
        ('B', 'No ICU AP predicted feasible'), ('C', 'Current AP predicted feasible; ns-3 link failed')]
arms = [('Baseline', 'B0diag-onset-classification.json'), ('A: make-before-break', 'A_mbbdiag-onset-classification.json'),
        ('E: A + D + guard + aware RIS', 'E_alldiag2-onset-classification.json')]
fig, ax = plt.subplots(figsize=(11, 3.4))
for i, (name, f) in enumerate(arms):
    peaks = [p for p in json.load(open(OUT / f))['peaks'] if p['peak_s'] > .5]; left = 0
    for k, (key, cname) in enumerate(cats):
        n = sum(p['onset'] == key for p in peaks)
        if n: ax.barh(i, n, left=left, color=C[k], edgecolor='white', linewidth=2); ax.text(left + n / 2, i, str(n), ha='center', va='center', fontsize=8, color=INK)
        left += n
    ax.text(left + .3, i, f'{len(peaks)} peaks > 500 ms', va='center', fontsize=8, color=INK)
for k, (_, cname) in enumerate(cats): ax.barh(0, 0, color=C[k], label=cname)
ax.set_yticks(range(3)); ax.set_yticklabels([a for a, _ in arms]); ax.invert_yaxis(); ax.set_xlim(0, 36)
ax.set_xlabel('ICU patient-seed peaks above 500 ms, by controller-CSI state at outage onset'); ax.grid(axis='x', color=GRID)
ax.legend(ncol=2, fontsize=7, frameon=False, loc='upper center', bbox_to_anchor=(.5, -.28))
ax.set_title('Cause of each remaining ICU peak at its onset tick', color=INK)
fig.tight_layout(); fig.savefig(OUT / 'task9-peak-onset-causes.png', dpi=200); plt.close(fig)
