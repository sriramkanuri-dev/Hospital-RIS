"""Compare NS-3 Simulation files with the session-start hash list (outside this evidence folder)."""
import hashlib, json, sys
from pathlib import Path
EVID = Path(__file__).resolve().parents[1]; PKG = EVID.parents[1]; PROJECT = PKG.parent
before = {}
for line in (EVID / 'baseline/pre-session-sha256.txt').read_text().splitlines():
    digest, name = line.split('  ', 1); before[name] = digest
after = {}
for path in sorted(PKG.rglob('*')):
    if not path.is_file() or '__pycache__' in path.parts or EVID in path.parents: continue
    after[str(path.relative_to(PROJECT))] = hashlib.sha256(path.read_bytes()).hexdigest()
changed = sorted(n for n in before if n in after and before[n] != after[n])
removed = sorted(n for n in before if n not in after)
added = sorted(n for n in after if n not in before)
intended = {'NS-3 Simulation/src/cpp/hospital-ns3.cc', 'NS-3 Simulation/build/hospital-ns3',
            'NS-3 Simulation/src/hospital_ns3/closed_loop.py', 'NS-3 Simulation/src/hospital_ns3/ns3_adapter.py',
            'NS-3 Simulation/src/hospital_ns3/replay.py', 'NS-3 Simulation/src/hospital_ns3/website_replay.py',
            'NS-3 Simulation/src/hospital_ns3/persistent_hospital.py', 'NS-3 Simulation/tests/test_integrated.py',
            'NS-3 Simulation/README.md', 'NS-3 Simulation/FILE_INDEX.md',
            'NS-3 Simulation/CLAUDE_FINAL_SMOKE_TEST_REPORT.docx'}
unexpected = [n for n in changed + removed + added if n not in intended]
result = {'files_before': len(before), 'files_after': len(after), 'changed': changed, 'removed': removed, 'added': added,
          'unexpected': unexpected, 'recorded_results_or_checkpoints_changed': [n for n in changed + removed if '/results/' in n or n.endswith('.pt')]}
(EVID / 'logs/preservation-check.json').write_text(json.dumps(result, indent=2))
print(json.dumps({k: (v if not isinstance(v, list) or len(v) < 15 else f'{len(v)} items') for k, v in result.items()}, indent=1))
sys.exit(1 if unexpected else 0)
