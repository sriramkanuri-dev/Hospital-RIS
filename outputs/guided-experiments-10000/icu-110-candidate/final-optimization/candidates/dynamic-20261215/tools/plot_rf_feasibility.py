"""Per-sensor RF energy deficit under three bounds (sorted), 300 DPI."""
import json, math
from pathlib import Path
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
here = Path(__file__).resolve().parents[1]
audit = json.loads((here.parent / 'dynamic-20261214/rf-audit/rf-final-audit.json').read_text())
P = audit['patients']; share = json.loads((here / 'rf-feasibility/rf-feasibility.json').read_text())['demand_sampling_only_share']
model = sorted(10 * math.log10(p['demand_w'] / p['stored_w_best_code_full_duty']) for p in P)
lossless = sorted(10 * math.log10(p['demand_w'] / p['rf_w_best_code']) for p in P)
minimal = sorted(10 * math.log10(p['demand_w'] * share / p['rf_w_best_code']) for p in P)
fig, ax = plt.subplots(figsize=(6.5, 3.6))
x = range(1, len(P) + 1)
ax.plot(x, model, lw=2, color='#3b6fb6', label='Project model (ngspice rectenna, PMU), own best code, 100 % duty')
ax.plot(x, lossless, lw=2, color='#e08a2e', label='Lossless rectenna + matching + PMU')
ax.plot(x, minimal, lw=2, color='#7a4fa3', label='Lossless conversion and zero radio energy (sampling only)')
ax.axhline(0, color='#c0392b', ls='--', lw=1); ax.text(2, .8, 'energy neutral', color='#c0392b', fontsize=7)
ax.set_xlabel('Sensors, sorted by deficit'); ax.set_ylabel('Demand / harvested power (dB)')
ax.set_title('RF energy neutrality bound: 11 chargers, 4 W EIRP, 5.8 GHz, 512-element RIS', fontsize=9)
ax.grid(alpha=.3, lw=.5); ax.legend(fontsize=7, frameon=False, loc='upper left'); ax.set_xlim(1, len(P))
fig.tight_layout(); fig.savefig(here / 'graphs/g05-rf-neutrality-bounds.png', dpi=300)
