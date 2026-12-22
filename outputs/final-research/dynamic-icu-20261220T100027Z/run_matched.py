from pathlib import Path
import os, subprocess, shlex
OUT=Path(__file__).resolve().parent
base=shlex.split((OUT/'before-command.txt').read_text())[3:]
commands=[]
for seed in (97302,97303):
    for phase in ('before','after'):
        args=base.copy()
        args[args.index('--seed')+1]=str(seed)
        path=OUT/f'{phase}-{seed}.json'
        args[args.index('--output')+1]=str(path.resolve())
        code="import sys,ast;from pathlib import Path;from hospital_ns3 import persistent_hospital as m;"
        if phase=='before':
            code+=("tree=ast.parse(Path("+repr(str((OUT/'before-persistent_hospital.py').resolve()))+").read_text());"
                   "node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='silent_watchdog_due');"
                   "exec(compile(ast.Module(body=[node],type_ignores=[]),'preserved-before-watchdog','exec'),m.__dict__);")
        code+="m.main(sys.argv[1:])"
        command=['.venv/bin/python','-c',code,*args]
        commands.append(shlex.join(command))
        (OUT/'matched-development-commands.txt').write_text('\n'.join(commands)+'\n')
        assert not path.exists()
        with path.with_suffix('.log').open('w') as f:
            rc=subprocess.run(command,env=dict(os.environ,PYTHONPATH='NS-3 Simulation/src:.'),stdout=f,stderr=subprocess.STDOUT).returncode
        assert rc==0, (seed,phase,rc)
