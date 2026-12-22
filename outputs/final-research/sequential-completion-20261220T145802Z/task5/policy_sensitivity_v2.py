from pathlib import Path
import json,sys,hashlib,collections,math
sys.path[:0]=['NS-3 Simulation/src','.']
import torch
from hospital_ns3.closed_loop import load_checkpoint
OUT=Path(__file__).resolve().parent;rows=json.loads((OUT/'audit-after-97301/policy-observations.json').read_text());groups=collections.defaultdict(list)
for r in rows:groups[r['time_s']].append(r)
base=Path('outputs/guided-experiments-10000/icu-110-candidate')
files={'frozen-best':base/'best.pt','frozen-latest':base/'latest.pt','cand-best':base/'candidates/full-actions-lr1e-4-seed42301/best.pt','cand-latest':base/'candidates/full-actions-lr1e-4-seed42301/latest.pt'}
result={}
for label,file in files.items():
 before=hashlib.file_digest(file.open('rb'),'sha256').hexdigest();model=load_checkpoint(file);params={k:v.detach().clone() for k,v in model.state_dict().items()};records=[]
 for time in sorted(groups)[::10]:
  group=sorted(groups[time],key=lambda r:r['ward']);obs=[];inputs=[]
  for r in group:
   features=torch.tensor(r['features'],dtype=torch.float32,requires_grad=True);wf=torch.tensor(r['ward_features'],dtype=torch.float32,requires_grad=True)
   ids=tuple(int(x) for x in r['action']['patient_weights']);prior=torch.tensor(r['prior']) if r['prior'] is not None and model.geometry_prior_enabled else None
   obs.append((r['ward'],ids,features,wf,len(r['logits']),round(math.expm1(r['ward_features'][1]*5)),prior));inputs.append((features,wf))
  heads=[];hook=model.ward_actor.register_forward_hook(lambda m,i,o:heads.append(o))
  actions=model.decision(obs,greedy=True)[0];hook.remove()
  for index in [0,5,10]:
   logits=heads[index][:obs[index][4]];prior=obs[index][6];combined=logits+(prior if prior is not None else 0);choice=int(combined.argmax());other=torch.cat((combined[:choice],combined[choice+1:]));margin=combined[choice]-other.max();grad=torch.autograd.grad(margin,inputs[index],retain_graph=True,allow_unused=True)
   records.append(dict(time_s=time,ward=obs[index][0],raw_argmax=int(logits.argmax()),chosen_code=choice,margin=float(margin.detach()),input_gradient_norms=[float(g.norm()) if g is not None else None for g in grad],phase_context_gradient=float(grad[1][4]) if grad[1] is not None else None))
 after=hashlib.file_digest(file.open('rb'),'sha256').hexdigest();assert before==after and all(torch.equal(v,model.state_dict()[k]) for k,v in params.items())
 result[label]=dict(checkpoint=str(file),sha256=before,geometry_prior=model.geometry_prior_enabled,compatible_actions=model.compatible_actions,weights_and_file_unchanged=True,samples=records)
with (OUT/'policy-sensitivity-v2.json').open('x') as f:json.dump(result,f,indent=2)
print(json.dumps(result,indent=2))
