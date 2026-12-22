from pathlib import Path
import subprocess,sys,shlex,os,json,concurrent.futures,datetime,time
ROOT=Path.cwd();OUT=Path(__file__).resolve().parent
protocol=json.loads((OUT/'PROTOCOL.json').read_text())
base=shlex.split(Path('outputs/final-research/dynamic-icu-residual-20261220T112221Z/before-commands.txt').read_text().splitlines()[0])[3:]
CODE="import torch;torch.set_num_threads(1);from hospital_ns3.persistent_hospital import main;main()"
def run(arm,seed,plain=False):
 folder=OUT/'cases'/f'{arm}-{seed}'+Path('') if False else OUT/'cases'/f'{arm}-{seed}{"-plain" if plain else ""}'
 folder.mkdir(parents=True,exist_ok=False);args=list(base)
 for key,value in [('--seed',str(seed)),('--output',str(folder/'result.json'))]:args[args.index(key)+1]=value
 if arm=='heuristic':
  args[args.index('--controller')+1]='heuristic'
  for key in ['--checkpoint','--mahdrl-association','--ris-policy','--mahdrl-rate-allocation','--mahdrl-ap-activation']:
   i=args.index(key);del args[i:i+2]
 binary=ROOT/'NS-3 Simulation/build/hospital-ns3' if plain else OUT/'lifecycle-trace-hospital-ns3'
 args+=['--binary',str(binary)]
 env=dict(os.environ,PYTHONPATH='NS-3 Simulation/src:.')
 if not plain:
  (folder/'lifecycle').mkdir();env['HOSPITAL_LIFECYCLE_TRACE']=str(folder/'lifecycle')
 cmd=[str(ROOT/'.venv/bin/python'),'-c',CODE,*args]
 (folder/'command.json').write_text(json.dumps(dict(command=cmd,seed=seed,duration_s=60,arm=arm,started_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()),indent=2))
 start=time.monotonic()
 with (folder/'run.log').open('x') as f:r=subprocess.run(cmd,env=env,stdout=f,stderr=subprocess.STDOUT)
 (folder/'exit.json').write_text(json.dumps(dict(exit=r.returncode,wall_s=time.monotonic()-start)))
 assert r.returncode==0,(arm,seed)
 print(arm,seed,'complete',round(time.monotonic()-start,2),flush=True)
if __name__=='__main__':
 if len(sys.argv)>1:
  run('hybrid',99601,True)
 else:
  with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
   fs=[pool.submit(run,arm,seed) for seed in protocol['seeds'] for arm in protocol['arms']]
   for f in concurrent.futures.as_completed(fs):f.result()
