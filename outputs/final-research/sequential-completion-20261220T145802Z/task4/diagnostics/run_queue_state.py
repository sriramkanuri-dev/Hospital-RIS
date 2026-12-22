"""Run one configuration of the matched dynamic ICU scenario on several seeds in parallel.

Usage (from project root):
  PYTHONPATH='NS-3 Simulation/src:.' .venv/bin/python <this> <prefix> <seeds comma-separated> <binary> [extra args ...]
Base arguments are the unchanged retained-baseline arguments (dynamic-icu-residual-20261220T112221Z/before-commands.txt,
first line); only --seed, --output and --binary are substituted, and [extra args] are appended (one policy change).
With a lifecycle-trace binary, HOSPITAL_LIFECYCLE_TRACE=<prefix>-<seed>-lifecycle/ is set (observation only).
Refuses to overwrite.
"""
from pathlib import Path
import subprocess, sys, shlex, os
OUT = Path(__file__).resolve().parent
BASE = Path('outputs/final-research/dynamic-icu-residual-20261220T112221Z/before-commands.txt')
prefix, seeds, binary = sys.argv[1], sys.argv[2].split(','), Path(sys.argv[3]).resolve()
extra = sys.argv[4:]
CODE = """import sys,json
from pathlib import Path
from hospital_ns3 import persistent_hospital as m
out=Path(sys.argv[sys.argv.index('--output')+1]).with_suffix('.raw-icu.jsonl')
original=m.HospitalController.tick
def tick(self,states):
 with out.open('a') as f:
  for state in states.values():
   for row in state['per_patient']:
    if int(row['patient_id']) in (43,103):
     f.write(json.dumps(dict(time_s=state['time_s'],applied_ris_codes=state.get('applied_ris_codes'),**row))+'\\n')
 return original(self,states)
m.HospitalController.tick=tick
m.main(sys.argv[1:])
"""
template = shlex.split(BASE.read_text().splitlines()[0])[3:]
commands, procs = [], []
for seed in seeds:
    args = list(template)
    args[args.index('--seed') + 1] = seed
    target = (OUT / f'{prefix}-{seed}.json').resolve()
    assert not target.exists(), f'refusing to overwrite {target}'
    args[args.index('--output') + 1] = str(target)
    args += ['--binary', str(binary), *extra]
    env = dict(os.environ, PYTHONPATH='NS-3 Simulation/src:.')
    if 'lifecycle-trace' in binary.name:
        trace = OUT / f'{prefix}-{seed}-lifecycle'; trace.mkdir()
        env['HOSPITAL_LIFECYCLE_TRACE'] = str(trace)
    command = ['.venv/bin/python', '-c', CODE, *args]
    commands.append(shlex.join(command))
    log = (OUT / f'{prefix}-{seed}.log').open('w')
    procs.append((seed, subprocess.Popen(command, env=env, stdout=log, stderr=subprocess.STDOUT)))
(OUT / f'{prefix}-commands.txt').write_text(
    ('# env HOSPITAL_LIFECYCLE_TRACE=<OUT>/' + prefix + '-<seed>-lifecycle\n' if 'lifecycle-trace' in binary.name else '')
    + '\n'.join(commands) + '\n')
for seed, p in procs:
    assert p.wait() == 0, (seed, p.returncode)
