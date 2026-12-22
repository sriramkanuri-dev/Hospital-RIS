"""Paired sensitivity on actual persistent-controller observation vectors. No training."""
from common import *
import numpy as np,torch,gzip,collections
from hospital_ns3.closed_loop import load_checkpoint
from torch.nn.functional import one_hot
check_inputs()
def states():
    for seed in DEV:
        for arm in ['frozen','hybrid7']:
            with gzip.open(D/f'dev/{arm}-{seed}.observer/policy.jsonl.gz','rt') as f:
                for line in f:yield dict(json.loads(line),seed=seed,arm=arm)
def encode(model,features,wf):
    e=model.patient_encoder(features)
    local=model.ward_encoder(torch.cat((e.mean(-2),wf),dim=-1))
    # Global action must be the actual model decision, not a constant.
    g=model.global_actor(local.reshape(-1,11,24).mean(1)).argmax(-1)
    signal=one_hot(g,3).float().repeat_interleave(11,dim=0)
    return torch.cat([local,signal],dim=-1),g
def summary(x):
    return {'mean':float(x.mean()),'sd':float(x.std()),'min':float(x.min()),'max':float(x.max())}
def counts(x):return dict(collections.Counter(map(int,x.tolist())))
def evaluate(records,model,name):
    ft=torch.tensor([r['features'] for r in records])
    wf=torch.tensor([r['wf'] for r in records])
    priors=torch.tensor([r['prior'] for r in records])
    assert model.geometry_prior_enabled and ft.shape==(3960,10,12)
    ctx,g=encode(model,ft,wf)
    logits=model.ward_actor(ctx)[:,:17]
    if name=='original-best':
        torch.testing.assert_close(ctx,torch.tensor([r['context'] for r in records]),rtol=2e-5,atol=2e-6)
        torch.testing.assert_close(logits,torch.tensor([r['logits'] for r in records]),rtol=2e-5,atol=2e-6)
    raw=logits[:,6]-logits[:,7]
    actual=logits+priors
    margin=actual[:,6]-actual[:,7]
    if name=='original-best':assert actual.argmax(1).tolist()==[r['greedy'] for r in records]
    a=actual.softmax(-1)
    result=dict(actual=counts(actual.argmax(1)),raw=counts(logits.argmax(1)),prior_alone=counts(priors.argmax(1)),
        greedy_global=counts(g),raw_gap_6_minus_7=summary(raw),with_prior_gap_6_minus_7=summary(margin),
        geometry_contribution=summary(priors[:,6]-priors[:,7]),mean_entropy_nats=float(-(a*a.log()).sum(-1).mean()),
        mean_p6=float(a[:,6].mean()),mean_p7=float(a[:,7].mean()),inputs=len(records))
    def test(label,F,W,P):
        test_ctx,z=encode(model,F,W)
        alt=model.ward_actor(test_ctx)[:,:17]+P
        delt=alt[:,6]-alt[:,7]-margin
        return dict(perturbation=label,flips=int((actual.argmax(1)!=alt.argmax(1)).sum()),global_flips=int((g!=z).sum()),
            mean_abs_gap_delta=float(delt.abs().mean()),max_abs_gap_delta=float(delt.abs().max()))
    # Swap feature groups for the paired intervention on the same ward, tick and seed.
    swap=torch.tensor(np.arange(len(records)).reshape(3,2,60,11)[:,::-1].copy().ravel())
    alternatives=[]
    for label,idx in [('age',[1]),('queues',[3]),('sinr_gain',[7,8]),('loss_goodput',[9,10]),('ap',[11]),('battery',[4]),('all_patients',list(range(12)))]:
        f=ft.clone()
        f[:,:,idx]=ft[swap][:,:,idx]
        alternatives.append(test('paired_'+label,f,wf,priors))
    alternatives.append(test('paired_ward_features',ft,wf[swap],priors))
    alternatives.append(test('paired_complete',ft[swap],wf[swap],priors[swap]))
    alternatives.append(test('remove_prior',ft,wf,torch.zeros_like(priors)))
    # Fixed features at observed joint means provide a scale check without changing any experiment.
    alternatives.append(test('pooled_patient_features',ft.mean((0,1)).expand_as(ft),wf,priors))
    result['observation_swaps']=alternatives
    obs=[]
    for i,r in enumerate(records):
        obs.append(dict(model=name,source=r['arm'],seed=r['seed'],time=r['t'],ward=r['ward'],
           actual_global=int(g[i//11]),raw_gap=float(raw[i]),prior_gap=float(priors[i,6]-priors[i,7]),
           actual_gap=float(margin[i]),p6=float(a[i,6]),p7=float(a[i,7]),choice=int(actual[i].argmax())))
    return result,obs
def main():
    records=list(states())
    out=D/'diagnostics'
    choices={'original-best':ORIG,'previous-500':C500} if len(sys.argv)==1 else {'corrected':C/'ris-head.pt'}
    tag='sensitivity' if len(sys.argv)==1 else 'sensitivity-after'
    report={};summary_rows=[]
    with torch.inference_mode():
        for label,ckpt in choices.items():
            model=load_checkpoint(ckpt)
            torch.set_num_threads(1)
            metrics,rows=evaluate(records,model,label)
            report[label]=dict(checkpoint_sha256=sha(ckpt),**metrics)
            summary_rows.extend(rows)
            print(label,metrics['actual'],metrics['greedy_global'],metrics['raw_gap_6_minus_7'],metrics['with_prior_gap_6_minus_7'],metrics['observation_swaps'][-3])
    save(out/(tag+'.json'),report)
    write_csv(out/(tag+'.csv'),summary_rows)
if __name__=='__main__':main()
