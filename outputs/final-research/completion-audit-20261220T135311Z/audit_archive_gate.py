"""Read-only: (1) are git-tracked files missing from the working tree listed in the external archive manifest?
(2) print the development promotion gate per candidate. Usage: .venv/bin/python <this> <out.json>"""
import json, subprocess, sys
from pathlib import Path
out = Path(sys.argv[1]); assert not out.exists()
man = json.load(open(Path.home() / 'Documents/Hospital_RIS_archives/historical-outputs-20261211.manifest.json'))
text = json.dumps(man)
st = subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True).stdout.splitlines()
deleted = [l[3:].strip('"') for l in st if l[:2] in (' D', 'D ')]
covered = [d for d in deleted if d in text or d.replace('outputs/', '', 1) in text]
g = json.load(open('outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/controller-validation-claude-20261220T054043Z/gate.json'))
res = dict(manifest_type=type(man).__name__, manifest_top_keys=list(man)[:10] if isinstance(man, dict) else None,
           deleted=len(deleted), covered_by_manifest=len(covered), uncovered_examples=[d for d in deleted if d not in covered][:30],
           gate_candidates=g['candidates'], gate_rule=g.get('rule'))
out.write_text(json.dumps(res, indent=1)); print(json.dumps(res, indent=1)[:5000])
