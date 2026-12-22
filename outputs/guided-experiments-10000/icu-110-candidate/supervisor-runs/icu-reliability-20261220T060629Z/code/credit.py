"""Paired, fixed-action RIS credit under HospitalSimulation. No parameter updates."""
from common import *
from dataclasses import replace,asdict
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.learning import reward,observe
from hospital_ns3.closed_loop import load_checkpoint
import numpy as np,torch,gzip
steps=200
check_inputs()
settings=HospitalSettings.load(CFG)
model=load_checkpoint(ORIG)
torch.set_num_threads(1)
assert model.geometry_prior_enabled
def environment(seed):
    sim=settings.simulation(seed)
    sim.failed_chargers.update(w.id for w in sim.topology.wards)
    assert len(sim.patients)==110 and sim.icu_bed_ids==set(range(101,111))
    return sim
def run(seed,switched,tape,log,records):
    env=environment(seed)
    snap=env.snapshot()
    dig=hashlib.sha256()
    scores=[];weighted=[]
    make_tape=not tape
    bits=dict.fromkeys(range(1,12),6)
    bits.update({w:7 for w in switched})
    for t in range(steps):
        if make_tape:
            act=model.decision(observe(env,snap,geometry=True),greedy=True)[0]
            assert all(a.sampling_scale==1 for a in act.values())
            tape.append(act)
        # Fully replay other fields, including the state-dependent ward budgets.
        actions={wid:replace(a,code=bits[wid]) for wid,a in tape[t].items()}
        next_snap=env.step(actions=actions)
        assert all(next_snap['ward_controls'][k]['code']==v for k,v in bits.items())
        assert all(v['charging_w']==0. for v in next_snap['ward_controls'].values())
        dig.update(''.join(p['priority'][0] for p in next_snap['patients']).encode())
        score=float(reward(next_snap,snap,True,joint=True))
        scores.append(score)
        weighted.append(next_snap['metrics']['weighted_interval_mean_aoi_s'])
        snap=next_snap
    rows=snap['patients']
    counts=lambda pp: {k:sum(r[k] for r in pp) for k in ('offered','received','attempted','handovers')}
    key='all7' if len(switched)==11 else ('ward'+str(switched[0]) if switched else 'all6')
    r=dict(seed=seed,case=key,switched=list(switched),reward_mean=float(np.mean(scores)),
        weighted_aoi_s=float(np.mean(weighted)),priority_sha256=dig.hexdigest(),
        hospital=counts(rows),icu=counts([p for p in rows if p['ward']==11]))
    records.append(r)
    log.write(json.dumps(dict(**r,rewards=scores,weighted_aoi_s_steps=weighted),default=float)+'\n')
    return np.array(scores)
def main():
    out=D/'diagnostics'
    rows=[];pairs=[]; credits=[]
    with torch.inference_mode(),gzip.open(out/'counterfactuals.jsonl.gz','xt') as log:
        for seed in DEV:
            tape=[]
            base=run(seed,[],tape,log,rows)
            alt=run(seed,list(range(1,12)),tape,log,rows)
            with gzip.open(out/f'nonris-tape-{seed}.jsonl.gz','xt') as f:
                for t,a in enumerate(tape):
                    f.write(json.dumps({wid:asdict(replace(action,code=None)) for wid,action in a.items()})+'\n')
            pairs.append(dict(seed=seed,code6=float(base.mean()),code7=float(alt.mean()),delta=float((alt-base).mean()),
              paired_step_sd=float((alt-base).std(ddof=1)),independent_step_sd=float(np.sqrt(alt.var(ddof=1)+base.var(ddof=1))),
              variance_ratio=float((alt-base).var()/(alt.var()+base.var())),steps=steps,
              note='Step SD describes variability, steps are dependent. Only seed means are independent.'))
            print(pairs[-1],flush=True)
            for ward in range(1,12):
                local=run(seed,[ward],tape,log,rows)
                credits.append(dict(seed=seed,ward=ward,delta_reward=float((local-base).mean()),
                    paired_step_sd=float((local-base).std(ddof=1)),variance_ratio=float((local-base).var()/(local.var()+base.var()))))
            assert len({r['priority_sha256'] for r in rows if r['seed']==seed})==1
            print('ward deltas',seed,[round(x['delta_reward'],6) for x in credits[-11:]],flush=True)
    save(out/'credit.json',dict(source='Python mathematical simulator, no ns-3 claims',
      protocol_sha256=sha(D/'protocol.json'),steps=steps,dt_s=settings.network.interval_s,
      common='Each seed replays one greedy non-RIS tape, charger off. All-6 vs all-7 and 11 isolated single-ward 6 to 7 switches. Identical exogenous priority hash within seed.',
      reward='unchanged curriculum-joint reward, same random streams',paired=pairs,per_ward=credits,records=rows,
      reward_positive_seeds=sum(p['delta']>0 for p in pairs)))
    write_csv(out/'credit-ward.csv',credits)
    write_csv(out/'credit-system.csv',pairs)
if __name__=='__main__':main()
