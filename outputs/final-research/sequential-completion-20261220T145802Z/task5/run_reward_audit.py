from pathlib import Path
import sys,json,shlex,os,torch,dataclasses,math
ROOT=Path.cwd();OUT=Path(__file__).resolve().parent
sys.path[:0]=['NS-3 Simulation/src','.']
from hospital_ns3 import persistent_hospital as ph
from wardrl.hospital.radio import MAX_CODES
phase,seed,seconds=sys.argv[1:];seed=int(seed);seconds=int(seconds)
folder=OUT/f'audit-{phase}-{seed}';folder.mkdir(exist_ok=False)
args=shlex.split(Path('outputs/final-research/dynamic-icu-residual-20261220T112221Z/before-commands.txt').read_text().splitlines()[0])[3:]
for k,v in [('--seed',str(seed)),('--duration',str(seconds)),('--output',str(folder/'result.json'))]:args[args.index(k)+1]=v
args+=['--binary',str((ROOT/'NS-3 Simulation/build/hospital-ns3').resolve())]
(folder/'command.json').write_text(json.dumps(args,indent=2));records=[];reward_records=[]
class Audit(ph.HospitalController):
 def __init__(self,*a,**kw):
  super().__init__(*a,**kw);original=self.model.decision
  def decision(obs,greedy=True):
   logits=[];handle=self.model.ward_actor.register_forward_hook(lambda m,i,o:logits.append(o.detach().tolist()))
   try:res=original(obs,greedy=greedy)
   finally:handle.remove()
   for item,head in zip(obs,logits):
    ward,ids,features,wf,ncodes,naps,prior=item;verified=ward in self.entry_applied;actual=self.entry_applied.get(ward,self.entry_desired[ward]);encoded=float(wf[4])*(MAX_CODES-1)
    raw=torch.tensor(head[:ncodes]);combined=raw+(prior if prior is not None else 0);prob=torch.softmax(combined,0)
    records.append(dict(time_s=self.last_time-1,ward=ward,actual_applied_code=actual,encoded_code=encoded,desired_code_on_entry=self.entry_desired[ward],verified_actual=verified,mismatch=verified and abs(encoded-actual)>1e-5,
      raw_argmax=int(raw.argmax()),prior_argmax=int(prior.argmax()) if prior is not None else None,chosen_code=res[0][ward].code,
      combined_entropy=float(-(prob*torch.log(prob.clamp_min(1e-30))).sum()),logits=head[:ncodes],prior=prior.tolist() if prior is not None else None,features=features.tolist(),ward_features=wf.tolist(),action=dataclasses.asdict(res[0][ward]),
      roam_pending=sum(bool(x.get('roam_pending')) for st in self.entry_states.values() for x in st['per_patient'] if x['ward']==ward)))
   return res
  self.model.decision=decision
 def tick(self,states):
  self.entry_states=states;self.entry_applied={int(w):int(c) for st in states.values() for w,c in st['applied_ris_codes'].items()};self.entry_desired=dict(self.codes)
  previous=self.reward_previous
  result=super().tick(states)
  if previous is not None:
   current=self.reward_previous
   profile=getattr(self.args,'reward_profile','primary')
   expected=ph.shared_training_reward(current,previous,freshness=profile in {'freshness','curriculum-joint'},joint=profile in {'joint','curriculum-joint'})
   assert math.isfinite(expected) and abs(expected-self.shared_reward)<1e-12
   reward_records.append(dict(time_s=self.last_time-1,profile=profile,expected=expected,actual=self.shared_reward,previous=previous,current=current))
  return result
ph.HospitalController=Audit;torch.set_num_threads(1)
ph.main(args)
with (folder/'policy-observations.json').open('x') as f:json.dump(records,f,indent=1)
summary=dict(seed=seed,seconds=seconds,rows=len(records),mismatched_code_observations=sum(r['mismatch'] for r in records),mismatch_with_roam=sum(r['mismatch'] and r['roam_pending']>0 for r in records),finite_features=all(math.isfinite(v) for r in records for f in r['features'] for v in f))
(folder/'reward-audit.json').write_text(json.dumps(reward_records,indent=1));(folder/'audit-summary.json').write_text(json.dumps(summary,indent=2));print(summary)
