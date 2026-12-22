from pathlib import Path
import sys,json,concurrent.futures,subprocess,os,time
ROOT=Path.cwd();OUT=Path(__file__).resolve().parent;protocol=json.loads((OUT/'PROTOCOL.json').read_text());selection=json.loads((OUT/'selection.json').read_text());assert selection['selected_learned'] is None
OUT=OUT/'held-reference';OUT.mkdir(exist_ok=False)
base=json.loads((OUT.parent/'gate/commands.json').read_text());command=next(r['command'] for r in base if r['name']=='heuristic-71001')
def run(seed):
 out=OUT/str(seed);out.mkdir();cmd=list(command)
 for key,value in [('--seed',str(seed)),('--duration',str(protocol['final_duration_s'])),('--output',str(out/'result.json'))]:cmd[cmd.index(key)+1]=value
 (out/'command.json').write_text(json.dumps(cmd,indent=2));start=time.monotonic()
 with (out/'run.log').open('x') as f:r=subprocess.run(cmd,env=dict(os.environ,PYTHONPATH='NS-3 Simulation/src:.'),stdout=f,stderr=subprocess.STDOUT)
 (out/'exit.json').write_text(json.dumps(dict(exit=r.returncode,wall_s=time.monotonic()-start)));assert r.returncode==0;print(seed,'complete',flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
 for f in concurrent.futures.as_completed([pool.submit(run,s) for s in protocol['final_reserved_seeds']]):f.result()
