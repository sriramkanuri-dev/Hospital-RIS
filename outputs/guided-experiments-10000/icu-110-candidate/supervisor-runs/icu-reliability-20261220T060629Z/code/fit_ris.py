"""One bounded development correction. No PPO rollouts or shared parameter updates."""
from common import *
from sensitivity import states
import datetime,torch,copy
from torch import nn
from hospital_ns3.closed_loop import load_checkpoint
from wardrl.checkpointing import atomic_save
from wardrl.hospital.settings import HospitalSettings

def verify_only_rows(a,b):
    assert set(a)==set(b)
    changed={};entries=0;frozen=0
    for key in a:
        assert a[key].dtype==b[key].dtype and a[key].shape==b[key].shape and torch.isfinite(b[key]).all()
        mask=torch.zeros_like(a[key],dtype=torch.bool)
        if key in {'ward_actor.2.weight','ward_actor.2.bias'}:
            mask[6:8]=True
        entries+=mask.numel();frozen+=int((~mask).sum())
        assert a[key][~mask].numpy().tobytes()==b[key][~mask].numpy().tobytes()
        if mask.any():
            delta=b[key]-a[key]
            changed[key]=dict(changed_elements=int((delta!=0).sum()),l2=float(delta.norm()),max_abs=float(delta.abs().max()))
    assert entries-frozen==66 and frozen>0
    return dict(parameters=entries,bitwise_identical_outside_mask=frozen,trainable=entries-frozen,changed=changed)

def main():
    check_inputs()
    bp=C/'bounded-config.json'
    cfg=read(bp)
    assert sha(bp)=='24615639ba4c1a82daeaea00647518ce0f7cd76697037efa448d8c11b2de81f1'
    signal_path=D/'diagnostics/training-signal.json'
    proof=read(signal_path)
    assert sha(signal_path)==cfg['signal_sha256'] and proof['training_authorized_by_signal']
    assert cfg['protocol_sha256']==sha(D/'protocol.json')
    assert all(sha(D/'diagnostics'/p)==h for p,h in proof['inputs'].items())
    assert not (C/'ris-head.pt').exists() and not (C/'fit.jsonl').exists()
    assert torch.version.cuda is None and not torch.cuda.is_available()
    torch.manual_seed(cfg['seed']);torch.use_deterministic_algorithms(True)
    base=safe_load(ORIG)
    model=load_checkpoint(ORIG).requires_grad_(False)
    torch.set_num_threads(1)
    assert base['update']==cfg['warm_start_update']
    items=list(states())
    assert len(items)==3960 and {r['seed'] for r in items}==set(DEV)
    assert all(r['greedy']==6 for r in items)
    gains={v['seed']:v['delta'] for v in read(D/'diagnostics/credit.json')['paired']}
    weights=torch.tensor([gains[i['seed']] for i in items],dtype=torch.float32)
    assert (weights>0).all()
    weights/=weights.mean()
    context=torch.tensor([r['context'] for r in items])
    prior=torch.tensor([r['prior'] for r in items])
    with torch.no_grad():
        hidden=model.ward_actor[:2](context)
        logits0=model.ward_actor(context)[:,:17]
        torch.testing.assert_close(logits0,torch.tensor([r['logits'] for r in items]),rtol=1e-5,atol=1e-6)
    head=model.ward_actor[2]
    w=nn.Parameter(head.weight[6:8].detach().clone())
    b=nn.Parameter(head.bias[6:8].detach().clone())
    opt=torch.optim.Adam([w,b],lr=cfg['lr'],weight_decay=cfg['weight_decay'])
    records=[]
    stall=0
    stop='update_budget'
    with (C/'fit.jsonl').open('x') as stream:
        for update in range(cfg['max_updates']+1):
            pair=nn.functional.linear(hidden,w,b)+prior[:,6:8]
            loss=(nn.functional.softplus(pair[:,0]-pair[:,1])*weights).mean()
            assert torch.isfinite(loss)
            with torch.no_grad():
                all_codes=logits0+prior
                all_codes[:,6:8]=pair
                winner=all_codes[:,7].clone()
                all_codes[:,7]=-torch.inf
                margins=winner-all_codes.max(1).values
                row=dict(update=update,loss=float(loss),minimum_margin=float(margins.min()),
                    mean_7_minus_6=float((pair[:,1]-pair[:,0]).mean()),greedy7=int((margins>0).sum()),n=len(items))
                if records:
                    stall=stall+1 if records[-1]['loss']-row['loss']<cfg['min_improvement'] else 0
                records.append(row)
                print(json.dumps(row),file=stream,flush=True)
                print(json.dumps(row),flush=True)
            if row['minimum_margin']>=cfg['margin']:
                stop='target_margin';break
            if stall>=cfg['stagnation_patience']:
                stop='stagnation';break
            if update==cfg['max_updates']:break
            opt.zero_grad(set_to_none=True);loss.backward()
            nn.utils.clip_grad_norm_([w,b],cfg['max_grad_norm'],error_if_nonfinite=True)
            opt.step()
    assert stop=='target_margin' and 0<update<=cfg['max_updates'] and not any(p.grad is not None for p in model.parameters())
    with torch.no_grad():
        head.weight[6:8].copy_(w);head.bias[6:8].copy_(b)
    check=verify_only_rows(base['model'],model.state_dict())
    # Keep the stock inference contract. The standalone two-row Adam state is for this correction only.
    provenance=copy.deepcopy(base['config'])
    provenance.update(seed=cfg['seed'],wards=11,hospital=HospitalSettings.load(CFG).export(),
        warm_start=dict(sha256=sha(ORIG),checkpoint=str(ORIG),source_update=base['update'],optimizer_reset=True),
        stability={'learning_rate':cfg['lr'],'max_grad_norm':cfg['max_grad_norm']},correction=cfg,
        ns3_compatible_actions=False,optimizer_scope='two isolated rows, not resumable by the PPO trainer')
    payload=dict(model=model.state_dict(),optimizer=opt.state_dict(),torch_rng=torch.get_rng_state(),update=update,
        config_hash=hashlib.sha256(json.dumps(provenance,sort_keys=True).encode()).hexdigest(),config=provenance,
        metrics=records[-1],kind='bounded geometry-prior hybrid RIS preference correction')
    result=atomic_save(payload,C/'ris-head.pt')
    loaded=load_checkpoint(C/'ris-head.pt')
    assert loaded.geometry_prior_enabled and not loaded.compatible_actions
    assert check==verify_only_rows(base['model'],loaded.state_dict()) and result['sha256']==sha(C/'ris-head.pt')
    assert sha(ORIG)==cfg['warm_start_sha256']
    audit=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),checkpoint=result,executed_updates=update,
       bounded_config_sha256=sha(bp),protocol_sha256=cfg['protocol_sha256'],stopping_rule=stop,
       source_sha256=sha(ORIG),hospital_config_sha256=sha(CFG),inference_loader='hospital_ns3.closed_loop.load_checkpoint',
       script_sha256=sha(__file__),signal_sha256=sha(signal_path),torch_version=str(torch.__version__),
       optimizer='fresh CPU Adam on two detached rows',rows_audit=check,initial=records[0],final=records[-1],
       note='3 independent development seeds. 3960 correlated observations. This fits a common direction for a single geometry, with no generalization claim.')
    save(C/'training-audit.json',audit)
    print(json.dumps(audit,indent=2))
if __name__=='__main__':main()
