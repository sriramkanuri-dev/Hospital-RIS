from pathlib import Path
import json,shlex,sys,subprocess,os,concurrent.futures,time
ROOT=Path.cwd();OUT=Path(__file__).resolve().parent/'gate';OUT.mkdir(exist_ok=False);(OUT/'dev').mkdir();(OUT/'logs').mkdir()
source=Path(__file__).resolve().parent/'original-commands.txt'
commands=[]
for line in source.read_text().splitlines():
 if not line.strip():continue
 tokens=shlex.split(line,comments=True);args=tokens[tokens.index('--config'):]
 name=Path(args[args.index('--output')+1]).stem;args[args.index('--output')+1]=str(OUT/'dev'/f'{name}.json');args+=['--binary',str(ROOT/'NS-3 Simulation/build/hospital-ns3'),'--event-trace']
 command=[str(ROOT/'.venv/bin/python'),'-c','import torch;torch.set_num_threads(1);from hospital_ns3.persistent_hospital import main;main()',*args]
 commands.append(dict(name=name,command=command))
assert len(commands)==15
(OUT/'commands.json').write_text(json.dumps(commands,indent=2))
def run(row):
 start=time.monotonic()
 with (OUT/'logs'/f"{row['name']}.log").open('x') as f:r=subprocess.run(row['command'],env=dict(os.environ,PYTHONPATH='NS-3 Simulation/src:.'),stdout=f,stderr=subprocess.STDOUT)
 (OUT/'logs'/f"{row['name']}.exit.json").write_text(json.dumps(dict(exit=r.returncode,wall_s=time.monotonic()-start)))
 assert r.returncode==0,row['name'];print(row['name'],'complete',flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
 for f in concurrent.futures.as_completed([pool.submit(run,r) for r in commands]):f.result()
