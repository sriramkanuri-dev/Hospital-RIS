from pathlib import Path
import subprocess,sys,shlex,os
OUT=Path(__file__).resolve().parent
commands=[]
for line in (OUT/'before-commands.txt').read_text().splitlines():
 args=shlex.split(line)[3:]
 args += ['--binary',str((OUT/'diagnostic-hospital-ns3').resolve())]
 seed=args[args.index('--seed')+1]
 args[args.index('--output')+1]=str((OUT/f'diagnostic-{seed}.json').resolve())
 code="""import sys,json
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
 command=['.venv/bin/python','-c',code,*args]
 commands.append(shlex.join(command));(OUT/'diagnostic-commands.txt').write_text('\n'.join(commands)+'\n')
 with (OUT/f'diagnostic-{seed}.log').open('w') as f:
  rc=subprocess.run(command,env=dict(os.environ,PYTHONPATH='NS-3 Simulation/src:.'),stdout=f,stderr=subprocess.STDOUT).returncode
 assert rc==0,(seed,rc)
