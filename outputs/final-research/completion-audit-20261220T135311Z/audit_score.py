"""Completion-audit scoring. Weights were fixed before statuses were assigned.

Status: 0 = not done/unmet, 0.5 = partial or unverified, 1 = complete and independently verified.
Usage: .venv/bin/python <this> [<out.json>]   (prints percentages; writes JSON only if a new path is given)
"""
import json, sys
from pathlib import Path

# Category weights for the optional overall figure (research acceptance weighted most heavily).
CATEGORY_WEIGHTS = {'implementation': 0.25, 'research': 0.55, 'reproducibility_documentation': 0.20}

# (id, item, weight, status). Weights within each category sum to 100.
ITEMS = {
 'implementation': [
  ('I1', 'Shared wardrl/hospital simulation; 11-ward/110-bed ICU topology; historical 100-bed config kept', 15, 1.0),
  ('I2', 'Physical invariants: one passive RIS + one RF charger per ward, exogenous priorities, energy causality', 15, 1.0),
  ('I3', 'Server-side AoI from latest valid generation timestamp', 10, 1.0),
  ('I4', 'MAHDRL controller, training pipeline and persistent ns-3 execution of all learned actions', 15, 1.0),
  ('I5', 'ns-3 packet-simulation integration (static/dynamic, handover lifecycle) free of known defects', 15, 0.5),
  ('I6', 'Python/ns-3 execution parity (service, queue, timing, observation)', 15, 0.5),
  ('I7', 'Two localhost websites with controls on the shared simulation, verified on current code', 10, 0.5),
  ('I8', 'Regression suites pass on current code', 5, 1.0),
 ],
 'research': [
  ('R1', 'Hospital priority-weighted AoI < 400 ms', 8, 1.0),
  ('R2', 'ICU mean AoI < 200 ms', 6, 1.0),
  ('R3', 'Worst-patient mean AoI < 450 ms', 8, 0.0),
  ('R4', 'Maximum instantaneous ICU AoI < 500 ms (static and dynamic)', 14, 0.5),
  ('R5', 'Hospital PDR > 99% (static and dynamic)', 5, 0.5),
  ('R6', 'ICU PDR >= 99.99% with statistical support (static and dynamic)', 12, 0.5),
  ('R7', 'Packet deadline violations < 1%', 5, 1.0),
  ('R8', 'Reflected-only ns-3 PDR > 99%', 4, 1.0),
  ('R9', 'Discretionary AP handover reduction >= 50% vs matched nonzero dynamic baseline', 10, 0.0),
  ('R10', 'MAHDRL superiority over the matched heuristic (registered/promotion gates)', 12, 0.0),
  ('R11', 'Six-hour 50 J battery run, 110/110 sensors, zero outages, for the evaluated controller', 8, 0.5),
  ('R12', 'RF energy neutrality', 4, 0.0),
  ('R13', 'Energy conservation / ledger causality', 4, 1.0),
 ],
 'reproducibility_documentation': [
  ('D1', 'Exact commands and scripts per campaign; reproduction demonstrated', 15, 1.0),
  ('D2', 'Raw results retained (JSON, traces, packet events) and consistent with reports', 15, 1.0),
  ('D3', 'Historical simulator/configs/outputs/checkpoints available for reproduction', 15, 0.5),
  ('D4', 'Regression evidence logs with counts', 10, 1.0),
  ('D5', 'FILE_INDEX.md paths resolve', 10, 1.0),
  ('D6', 'Root acceptance report and HANDOVER current, honest, evidence types separated', 15, 0.5),
  ('D7', 'Current source state recoverable from version control', 5, 0.5),
  ('D8', 'Environment specification matches the verified environment (Python 3.11, CPU PyTorch)', 5, 0.5),
  ('D9', 'IEEE paper / professor package', 5, 0.0),
  ('D10', 'User/technical docs (README, docs/) reflect current results', 5, 0.5),
 ],
}

res = {}
for cat, items in ITEMS.items():
    assert sum(w for _, _, w, _ in items) == 100, cat
    assert all(s in (0, 0.5, 1) for *_, s in items)
    res[cat] = sum(w * s for _, _, w, s in items)
overall = sum(CATEGORY_WEIGHTS[c] * res[c] for c in res)
summary = dict(category_percent=res, category_weights=CATEGORY_WEIGHTS, overall_percent=overall,
               items={c: [dict(id=i, item=t, weight=w, status=s, points=w * s) for i, t, w, s in v] for c, v in ITEMS.items()})
for c in res: print(f'{c}: {res[c]:.1f}%')
print('overall = ' + ' + '.join(f'{CATEGORY_WEIGHTS[c]}*{res[c]:.1f}' for c in res) + f' = {overall:.2f}%')
if len(sys.argv) > 1:
    out = Path(sys.argv[1]); assert not out.exists(); out.write_text(json.dumps(summary, indent=1))
