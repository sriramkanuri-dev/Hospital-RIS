"""Run from PROJECT. Exclusive log names, argument vectors and timings for this run."""
import datetime, hashlib, json, os, pathlib, shlex, subprocess, sys, time
from pathlib import Path
d=Path(__file__).resolve().parents[1].relative_to(Path.cwd())
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def run(key,cmd,display=True):
    stem=d/'logs'/key
    out=Path(str(stem)+'.txt')
    meta=Path(str(stem)+'.json')
    env=dict(PYTHONPATH="NS-3 Simulation/src:.", PYTHONDONTWRITEBYTECODE="1",
             OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",
             NUMEXPR_NUM_THREADS="1",MPLBACKEND="Agg",MPLCONFIGDIR=str(d/'cache/mpl'),
             HOSPITAL_NS3_ATTRIBUTES="")
    args=list(map(str,cmd))
    info=dict(args=args,command=shlex.join(args),env=env,start=now(),cwd=str(Path.cwd()),log=str(out))
    with out.open('xb') as f:
        print(key,info['start'],flush=True)
        t=time.monotonic()
        info['exit_code']=subprocess.run(args,stdout=f,stderr=subprocess.STDOUT,env=os.environ|env).returncode
        info.update(stop=now(),elapsed_s=time.monotonic()-t)
    info['sha256']=hashlib.sha256(out.read_bytes()).hexdigest()
    with meta.open('x') as f:json.dump(info,f,indent=2)
    if display or info['exit_code']: print(out.read_text(errors='replace')[-2400:],flush=True)
    print(key,info['exit_code'],round(info['elapsed_s'],2),flush=True)
    return info['exit_code']
if __name__=='__main__':sys.exit(run(sys.argv[1],sys.argv[2:]))
