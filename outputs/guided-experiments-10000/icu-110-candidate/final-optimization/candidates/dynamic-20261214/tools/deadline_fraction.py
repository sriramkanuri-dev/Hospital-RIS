"""Deadline-violation fraction from patient traces: share of (patient, 0.5 s tick) samples whose
server AoI exceeds the deadline of the patient's priority at that tick (8/4/2 s normal/moderate/critical)."""
import glob, json, sys
from pathlib import Path
D = Path(__file__).resolve().parents[1]
DL = {'normal': 8., 'moderate': 4., 'critical': 2.}
out = {}
for arm in ('heuristic', 'fixed-geometry', 'frozen-best', 'selected'):
    v = n = 0
    for path in sorted(glob.glob(str(D / 'heldout' / f'{arm}-s995*.patients.jsonl'))):
        for line in open(path):
            r = json.loads(line)
            if r['time_s'] < 1.: continue
            n += 1; v += r['aoi_s'] > DL[r['priority']]
    out[arm] = {'samples': n, 'violations': v, 'fraction': v / max(1, n)}
(D / 'statistics' / 'deadline-violations.json').write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
