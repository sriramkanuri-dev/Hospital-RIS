"""Task 9 factor runs + observation-only HOSPITAL_ASSOC_DIAG_LOG (else identical to run_factor.py): unchanged baseline command plus at most one change, matched seeds.

Usage (PROJECT root): .venv/bin/python run_factor.py <arm> <seeds,comma> <binary> [--set KEY VALUE | --add ARG [ARG...]]
Base = dynamic-icu-residual-20261220T112221Z/before-commands.txt line 1 (the retained scenario baseline);
only --seed/--output/--binary are substituted. A lifecycle-trace binary also records observation-only traces.
Each case writes <arm>-<seed>.json/.log, .raw-icu.jsonl, command.json and exit.json; refuses to overwrite."""
from pathlib import Path
import subprocess, sys, shlex, os, json, time, datetime
OUT = Path(__file__).resolve().parent
BASE = Path('outputs/final-research/dynamic-icu-residual-20261220T112221Z/before-commands.txt')
arm, seeds, binary = sys.argv[1], sys.argv[2].split(','), Path(sys.argv[3]).resolve()
rest = sys.argv[4:]
CODE = """import sys,json,torch
torch.set_num_threads(1)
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
template = shlex.split(BASE.read_text().splitlines()[0])[3:]
procs = []
for seed in seeds:
    args = list(template)
    args[args.index('--seed') + 1] = seed
    target = (OUT / f'{arm}-{seed}.json').resolve(); assert not target.exists(), target
    args[args.index('--output') + 1] = str(target)
    extra = list(rest)
    if extra[:1] == ['--set']:  # Task 9 extension: --set K V may be followed by --add ARGS
        args[args.index(extra[1]) + 1] = extra[2]; extra = extra[3:]
    if extra[:1] == ['--add']:
        args += extra[1:]
    args += ['--binary', str(binary)]
    env = dict(os.environ, PYTHONPATH='NS-3 Simulation/src:.', HOSPITAL_ASSOC_DIAG_LOG=str(OUT / f'{arm}-{seed}.assoc-diag.jsonl'))
    if 'lifecycle-trace' in binary.name:
        trace = OUT / f'{arm}-{seed}-lifecycle'; trace.mkdir(); env['HOSPITAL_LIFECYCLE_TRACE'] = str(trace)
    cmd = ['.venv/bin/python', '-c', CODE, *args]
    (OUT / f'{arm}-{seed}.command.json').write_text(json.dumps(dict(command=cmd, seed=int(seed), duration_s=60, arm=arm,
        change=rest, binary_sha256=__import__('hashlib').sha256(binary.read_bytes()).hexdigest(),
        started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()), indent=1))
    procs.append((seed, time.monotonic(), subprocess.Popen(cmd, env=env, stdout=(OUT / f'{arm}-{seed}.log').open('x'), stderr=subprocess.STDOUT)))
for seed, t0, p in procs:
    rc = p.wait()
    (OUT / f'{arm}-{seed}.exit.json').write_text(json.dumps(dict(exit=rc, wall_s=time.monotonic() - t0)))
    assert rc == 0, (arm, seed, rc)
print(arm, 'done')
