"""Exact matched reproduction of the retained-fix dynamic ICU scenario (seeds 97301-97303).
Arguments are taken verbatim from the prior run's before-commands.txt; only --output changes.
Usage: PYTHONPATH='NS-3 Simulation/src:.' .venv/bin/python <this> [prefix] [binary]
  prefix default: repro.  binary (optional): alternate hospital-ns3 executable passed as --binary.
  With a binary named lifecycle-trace-*, HOSPITAL_LIFECYCLE_TRACE=<prefix>-<seed>-lifecycle/ is set
  (observation-only per-event trace of ICU stations 30-39).
"""
from pathlib import Path
import subprocess, sys, shlex, os
OUT = Path(__file__).resolve().parent
PRIOR = OUT.parent / 'dynamic-icu-residual-20261220T112221Z'
prefix = sys.argv[1] if len(sys.argv) > 1 else 'repro'
binary = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
CODE = """import sys,json
from pathlib import Path
from hospital_ns3 import persistent_hospital as m
out=Path(sys.argv[sys.argv.index('--output')+1]).with_suffix('.raw-icu.jsonl')
original=m.HospitalController.tick
def tick(self,states):
 with out.open('a') as f:
  for state in states.values():
   for row in state['per_patient']:
    if 101<=int(row['patient_id'])<=110:
     f.write(json.dumps(dict(time_s=state['time_s'],applied_ris_codes=state.get('applied_ris_codes'),**row))+'\\n')
 return original(self,states)
m.HospitalController.tick=tick
m.main(sys.argv[1:])
"""
commands, procs = [], []
for line in (PRIOR / 'before-commands.txt').read_text().splitlines():
    args = shlex.split(line)[3:]
    seed = args[args.index('--seed') + 1]
    target = (OUT / f'{prefix}-{seed}.json').resolve()
    assert not target.exists(), f'refusing to overwrite {target}'
    args[args.index('--output') + 1] = str(target)
    env = dict(os.environ, PYTHONPATH='NS-3 Simulation/src:.')
    if binary:
        args += ['--binary', str(binary)]
        if binary.name.startswith('lifecycle-trace'):
            trace = OUT / f'{prefix}-{seed}-lifecycle'; trace.mkdir()
            env['HOSPITAL_LIFECYCLE_TRACE'] = str(trace)
    command = ['.venv/bin/python', '-c', CODE, *args]
    commands.append(shlex.join(command))
    log = (OUT / f'{prefix}-{seed}.log').open('w')
    procs.append((seed, subprocess.Popen(command, env=env,
                                         stdout=log, stderr=subprocess.STDOUT)))
(OUT / f'{prefix}-commands.txt').write_text(('# env HOSPITAL_LIFECYCLE_TRACE=<OUT>/' + prefix + '-<seed>-lifecycle\n' if binary and binary.name.startswith('lifecycle-trace') else '') + '\n'.join(commands) + '\n')
for seed, p in procs:
    assert p.wait() == 0, (seed, p.returncode)
