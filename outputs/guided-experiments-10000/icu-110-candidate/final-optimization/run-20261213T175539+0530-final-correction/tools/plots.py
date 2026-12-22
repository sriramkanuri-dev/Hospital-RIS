"""300-DPI figures for the final-correction run. Usage: plots.py RUN_DIR"""
import json, sys
from pathlib import Path
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
sys.path.insert(0, str(Path(__file__).parent))
from summarize import summary
R = Path(sys.argv[1]); G = R / 'graphs'; G.mkdir(exist_ok=True)
BLUE, ORANGE, AQUA, GREY, INK = '#257de0', '#f47230', '#00b894', '#8a8f98', '#2b2f36'
plt.rcParams.update({'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': GREY,
                     'axes.labelcolor': INK, 'xtick.color': INK, 'ytick.color': INK, 'axes.grid': True,
                     'grid.color': '#e6e8eb', 'grid.linewidth': .6, 'axes.axisbelow': True})
manifest = []
def save(fig, name, caption):
    fig.tight_layout(); fig.savefig(G / name, dpi=300); plt.close(fig); manifest.append({'file': name, 'caption': caption})

def bars(ax, labels, values, colors, fmt, limit=None, limit_label=None):
    b = ax.bar(labels, values, color=colors, width=.6)
    for rect, v in zip(b, values):
        ax.annotate(fmt(v), (rect.get_x() + rect.get_width() / 2, rect.get_height()), ha='center', va='bottom', fontsize=8, color=INK, xytext=(0, 2), textcoords='offset points')
    if limit is not None:
        ax.axhline(limit, color=INK, ls='--', lw=1); ax.annotate(limit_label, (1, limit), xycoords=('axes fraction', 'data'), ha='right', va='bottom', fontsize=8, color=INK)

# 1. controlled RIS code ablation
F = R / 'raw/feasibility-seed95602'
runs = [('Heur.\ncode 7', 'heur-adaptive-code7', BLUE), ('Heur.\nforced 6', 'heur-adaptive-code6', ORANGE),
        ('MAHDRL\nown 6', 'mahdrl-adaptive-native', ORANGE), ('MAHDRL\nforced 7', 'mahdrl-adaptive-code7', BLUE)]
S = {k: summary(F / f'{k}.json') for _, k, _ in runs}
fig, ax = plt.subplots(1, 3, figsize=(11, 3.6))
bars(ax[0], [l for l, _, _ in runs], [100 * S[k]['icu_pdr'] for _, k, _ in runs], [c for *_, c in runs], lambda v: f'{v:.2f}%', 99.99, '')
ax[0].set_ylim(99, 100.25); ax[0].set_ylabel('ICU PDR (%)')
bars(ax[1], [l for l, _, _ in runs], [S[k]['icu_max_inst_aoi_ms'] for _, k, _ in runs], [c for *_, c in runs], lambda v: f'{v:.0f}', 500, '500 ms limit')
ax[1].set_ylabel('Max instantaneous ICU AoI (ms)')
bars(ax[2], [l for l, _, _ in runs], [S[k]['handover_confirmations'] for _, k, _ in runs], [c for *_, c in runs], lambda v: f'{v:.0f}')
ax[2].set_ylabel('Confirmed AP changes (30 s)')
for a in ax: a.tick_params(axis='x', labelsize=7.5)
fig.suptitle('Controlled RIS ablation, seed 95602, pre-fix binary: code 6 causes the ICU losses and the 11 startup AP changes', fontsize=9)
save(fig, 'f01-ris-code-ablation.png', 'Identical ns-3 runs differing only in RIS code. Blue = code 7, orange = code 6.')

# 2. adaptive scheduler fix
stages = [('Pre-fix', R / 'raw/feasibility-seed95602/heur-adaptive-code7.json'),
          ('Trigger re-evaluated', R / 'raw/feasibility-fixed-seed95602/heur-adaptive.json'),
          ('+ per-sensor grid phase', R / 'raw/feasibility-fixed2-seed95602/heur-adaptive.json')]
S2 = [summary(p) for _, p in stages]; labels = [s for s, _ in stages]; cols = [GREY, ORANGE, BLUE]
fig, ax = plt.subplots(1, 3, figsize=(10, 3.3))
bars(ax[0], labels, [s['packets_per_sensor_s'] for s in S2], cols, lambda v: f'{v:.2f}', 4.76, 'Python simulator 4.76')
ax[0].set_ylabel('Generated packets per sensor per s')
bars(ax[1], labels, [s['retries'] / 1000 for s in S2], cols, lambda v: f'{v:.1f}k'); ax[1].set_ylabel('MAC retries (30 s, thousands)')
bars(ax[2], labels, [s['mean_sensor_power_mw'] for s in S2], cols, lambda v: f'{v:.2f}', 1.4815, '6 h budget 1.481 mW')
ax[2].set_ylabel('Mean sensor power (mW)')
for a in ax: a.tick_params(axis='x', labelsize=7.5)
fig.suptitle('ns-3 adaptive-sampling correction (heuristic controller, seed 95602, 30 s)', fontsize=9)
save(fig, 'f02-adaptive-scheduler-fix.png', 'Effect of the two ns-3 adaptive-sampling corrections.')

# 3. held-out corrected comparison
st = json.loads((R / 'statistics/heldout-corrected.json').read_text())
arms = [a for a in ('heuristic', 'geometry', 'hybrid-shield', 'mahdrl-best', 'mahdrl-latest') if a in st['arms']]
nice = {'heuristic': 'Heur.', 'geometry': 'Geom.', 'hybrid-shield': 'Hybrid', 'mahdrl-best': 'best.pt', 'mahdrl-latest': 'latest.pt'}
colmap = {'heuristic': BLUE, 'geometry': AQUA, 'hybrid-shield': GREY, 'mahdrl-best': ORANGE, 'mahdrl-latest': ORANGE}
fig, ax = plt.subplots(1, 4, figsize=(14, 3.8))
for a_, (m, lab, lim, ll) in zip(ax, [('weighted_aoi_ms', 'Weighted AoI (ms)', 400, '400 ms'), ('icu_max_inst_aoi_ms', 'Max inst. ICU AoI (ms)', 500, '500 ms'),
                                       ('mean_sensor_power_mw', 'Mean sensor power (mW)', 1.4815, '6 h budget'), ('mac_final_failures', 'MAC final failures (60 s)', None, None)]):
    mean = [st['arms'][a][m]['mean'] for a in arms]; sd = [st['arms'][a][m]['sd'] for a in arms]
    key = 'max' if m == 'icu_max_inst_aoi_ms' else 'mean'
    vals = [st['arms'][a][m][key] for a in arms]
    b = a_.bar([nice[a] for a in arms], vals, color=[colmap[a] for a in arms], width=.6,
               yerr=None if key == 'max' else sd, capsize=3, ecolor=INK)
    for rect, v in zip(b, vals):
        a_.annotate((f'{v:.0f}' if v >= 10 else f'{v:.2f}'), (rect.get_x() + rect.get_width() / 2, rect.get_height()), ha='center', va='bottom', fontsize=7.5, xytext=(0, 2), textcoords='offset points')
    if lim: a_.axhline(lim, color=INK, ls='--', lw=1); a_.annotate(ll, (1, lim), xycoords=('axes fraction', 'data'), ha='right', va='bottom', fontsize=7.5)
    a_.set_ylabel(lab + (' — worst seed' if key == 'max' else ' — mean ± SD')); a_.tick_params(axis='x', labelsize=7)
fig.suptitle('Held-out comparison, 10 fresh seeds x 60 s, corrected binary, dynamic ARP (all six arms; fixed-phase omitted: ICU PDR 53.6%)', fontsize=9)
save(fig, 'f03-heldout-corrected-comparison.png', 'Predefined held-out comparison on the corrected configuration.')

# 4. per-sensor energy vs budget
E = json.loads((R / 'energy/budget-audit-final.json').read_text())
rows = sorted(E['sensors'], key=lambda r: -r['measured_mw'])
fig, ax = plt.subplots(figsize=(10, 3.4)); x = np.arange(len(rows))
pc = {'critical': ORANGE, 'moderate': AQUA, 'normal': BLUE}
ax.bar(x, [r['measured_mw'] for r in rows], color=[pc[r['priority']] for r in rows], width=.85, label=None)
ax.scatter(x, [r['lower_bound_mw'] for r in rows], s=8, color=INK, zorder=3, label='Lower bound (zero retries, zero overhead)')
ax.axhline(E['budget_mw_for_6h_32j'], color=INK, ls='--', lw=1); ax.annotate('6 h budget 1.481 mW (32 J)', (1, E['budget_mw_for_6h_32j']), xycoords=('axes fraction', 'data'), ha='right', va='bottom', fontsize=8)
for k, c in pc.items(): ax.bar([0], [0], color=c, label=f'{k} priority')
ax.set_xlabel('Sensors, sorted by measured power'); ax.set_ylabel('Average power (mW)'); ax.legend(frameon=False, fontsize=8)
ax.set_title(f"Per-sensor energy, {E['duration_s']:.0f} s corrected run: {E['sensors_over_budget_measured']} sensors over budget, {E['sensors_over_budget_even_at_lower_bound']} even at the physical lower bound", fontsize=9)
save(fig, 'f04-energy-budget.png', 'Measured per-sensor power against the six-hour budget.')

# 5. RF neutrality
A = json.loads((R / 'energy/rf-neutrality-audit.json').read_text())
from wardrl.hospital.settings import HospitalSettings
rect = HospitalSettings.load('configs/hospital_v2_selected.json').simulation(1).rectenna
fig, ax = plt.subplots(1, 2, figsize=(10, 3.4))
dbm = 10 * np.log10(np.asarray(rect.available_w) / 1e-3)
ax[0].plot(dbm, 100 * np.asarray(rect.dc_w) / np.asarray(rect.available_w), color=BLUE, lw=2)
ax[0].set_xlabel('RF input (dBm)'); ax[0].set_ylabel('RF-to-DC efficiency (%)'); ax[0].set_title('Calibrated rectenna curve (ngspice)', fontsize=9)
rf = np.array([10 * np.log10(max(p['rf_w_code7'], 1e-30) / 1e-3) for p in A['patients']])
rfb = np.array([10 * np.log10(max(p['rf_w_best_energy_code'], 1e-30) / 1e-3) for p in A['patients']])
ax[1].hist(np.clip(rf, -120, 20), bins=30, color=GREY, alpha=.8, label='RIS code 7 (operating)')
ax[1].hist(np.clip(rfb, -120, 20), bins=30, color=BLUE, alpha=.8, label="Each sensor's best charging code")
ax[1].axvline(8, color=ORANGE, lw=2); ax[1].annotate('~ +8 dBm needed\nfor neutrality', (8, ax[1].get_ylim()[1] * .8), ha='right', fontsize=8, color=INK, xytext=(-4, 0), textcoords='offset points')
ax[1].set_xlabel('RF power at rectenna (dBm), 4 W EIRP charger'); ax[1].set_ylabel('Sensors'); ax[1].legend(frameon=False, fontsize=7.5)
ax[1].set_title(f"Stored/consumed = {A['ratio_code7_duty0.6']:.1e} (code 7); upper bound {A['ratio_best_code_full_duty_upper_bound']:.1e}", fontsize=9)
save(fig, 'f05-rf-neutrality.png', 'RF energy-neutrality audit.')
(G / 'manifest.json').write_text(json.dumps(manifest, indent=1)); print(json.dumps(manifest, indent=1))

# 6. ICU per-patient loss attribution (final configuration)
import re
txt = (R / 'diagnostics/icu-loss-attribution-final.txt').read_text().split('mahdrl-best')
def parse(block):
    return {int(m[0]): (int(m[2]), float(m[8])) for m in re.findall(r'^\s+(\d{3})\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+([\d.]+)\s+([\d.]+)', block, re.M)}
H, M = parse(txt[0]), parse(txt[1]); pids = sorted(H); x = np.arange(len(pids)); w = .38
fig, ax = plt.subplots(1, 2, figsize=(10, 3.4))
ax[0].bar(x - w / 2, [H[p][0] for p in pids], w, color=BLUE, label='Heuristic (RIS code 7)')
ax[0].bar(x + w / 2, [M[p][0] for p in pids], w, color=ORANGE, label='MAHDRL best.pt (RIS code 6)')
ax[0].set_xticks(x, [str(p) for p in pids]); ax[0].set_xlabel('ICU patient'); ax[0].set_ylabel('Lost packets (12 runs, ~9,000 each)'); ax[0].legend(frameon=False, fontsize=8)
ax[1].bar(x - w / 2, [1e3 * H[p][1] for p in pids], w, color=BLUE); ax[1].bar(x + w / 2, [1e3 * M[p][1] for p in pids], w, color=ORANGE)
ax[1].axhline(500, color=INK, ls='--', lw=1); ax[1].annotate('500 ms limit', (1, 500), xycoords=('axes fraction', 'data'), ha='right', va='bottom', fontsize=8)
ax[1].set_xticks(x, [str(p) for p in pids]); ax[1].set_xlabel('ICU patient'); ax[1].set_ylabel('Max instantaneous AoI (ms)')
fig.suptitle('Final configuration (corrected binary, managed network): ICU losses per patient', fontsize=9)
save(fig, 'f06-icu-patient-attribution.png', 'Per-patient ICU losses and peak AoI, heuristic vs frozen MAHDRL.')
(G / 'manifest.json').write_text(json.dumps(manifest, indent=1))
