"""Fail closed on the pre-registered reward, packet and intervention evidence."""
from common import *
import statistics as st,gzip,datetime
check_inputs()
diag=D/'diagnostics'
assert sha(D/'protocol.json')=='bd5230fee802909d241e2b13e832a4081ad57e0232e7bc434397f70f52e9cb67'
power=read(diag/'stale-power-evidence.json')
credit=read(diag/'credit.json')
sensitivity=read(diag/'sensitivity.json')
assert [p['seed'] for p in credit['paired']]==list(DEV)
assert power['mechanism'] and all(p['lower_peak'] and p['mac_reduction']>0 and p['same_initial_policy_actions'] for p in power['mechanism'])
assert credit['reward_positive_seeds']>=2 and st.mean(p['delta'] for p in credit['paired'])>0.
assert sensitivity['original-best']['actual']=={'6':3960} and sensitivity['original-best']['prior_alone']=={'7':3960}
# Compare observer against the production executable with the same environment, packet trace and seed.
stock=D/'check-stock/frozen-71001.json'
new=D/'dev/frozen-71001.json'
packet_sha={}
for s,t in zip(read(stock)['packet_event_csv'],read(new)['packet_event_csv'],strict=True):
    assert sha(s)==sha(t)
    packet_sha[Path(t).name]=sha(t)
assert sha(stock.with_suffix('.patients.jsonl'))==sha(new.with_suffix('.patients.jsonl'))
rows=[]
for seed in DEV:
    for key,phase,arm,code in [('all6','dev','frozen',6),('icu7-only','check-icu7-only','frozen',7),
                               ('icu6-only','check-icu6-only','frozen',6),('all7','dev','hybrid7',7)]:
        path=D/phase/f'{arm}-{seed}.json'
        r=read(path)
        with gzip.open(path.with_suffix('.observer')/'control.jsonl.gz','rt') as f:controls=[json.loads(line) for line in f]
        assert len(controls)==60
        if key=='all6':frozen_first=controls[0]['choices']
        assert controls[0]['choices']==frozen_first
        assert all(t['action']['ris_codes']['11']==code for t in controls)
        assert all(t['action']['ris_codes'][str(w)]==(6 if key in ('all6','icu7-only') else 7) for t in controls for w in range(1,11))
        icu=[p for p in r['per_patient'] if p['ward']==11]
        rows.append(dict(seed=seed,case=key,icu_code=code,other_code=controls[0]['action']['ris_codes']['1'],
           generated=r['generated'],pdr=r['pdr'],icu_offered=sum(p['generated'] for p in icu),icu_received=sum(p['received'] for p in icu),
           icu_peak_ms=max(p['peak_aoi_s'] for p in icu)*1e3,mac=r['mac_final_failures'],icu_mac=sum(p['mac_final_failed'] for p in icu),
           sensor_j=r['energy']['spent_j'],first_action_equal=True))
    a,b,c,d=rows[-4:]
    for worse,better in [(a,b),(c,d)]:
        assert worse['icu_peak_ms']>better['icu_peak_ms'] and worse['icu_mac']>better['icu_mac']
        assert better['icu_offered']>=worse['icu_offered'] and better['icu_received']>=worse['icu_received']
write_csv(diag/'ward-11-intervention.csv',rows)
decision=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),criteria=read(D/'protocol.json')['development']['training_signal'],
  protocol_sha256=sha(D/'protocol.json'),inputs={a:sha(diag/a) for a in ['credit.json','sensitivity.json','stale-power-evidence.json','ward-11-intervention.csv','observer-equivalence.json']},
  stock_vs_observer=dict(identical_patient_trace=sha(new.with_suffix('.patients.jsonl')),identical_packets=packet_sha),
  reward_positive_seeds=credit['reward_positive_seeds'],mean_gain=st.mean(p['delta'] for p in credit['paired']),
  average_paired_variance_ratio=st.mean(p['variance_ratio'] for p in credit['paired']),
  single_ward_python_positive=sum(p['delta_reward']>0 for p in credit['per_ward']),
  positive_icu_python_seeds=sum(p['delta_reward']>0 and p['ward']==11 for p in credit['per_ward']),
  ns3_icu_one_factor_pairs_better=6,ns3_hospital_pairs_better=3,training_authorized_by_signal=True,
  scope='Only a hospital-wide preference on this static geometry. Local Python rewards vary in sign, including ICU. Matched ns-3 ICU-only interventions establish direction in both backgrounds. Do not infer causal PPO failure from aggregate reward variance alone.')
save(diag/'training-signal.json',decision)
print(json.dumps(decision,indent=2))
C.mkdir(exist_ok=False)
save(C/'bounded-config.json',dict(created_utc=decision['utc'],protocol_sha256=decision['protocol_sha256'],
  signal_sha256=sha(diag/'training-signal.json'),hospital_config=str(CFG),hospital_config_sha256=sha(CFG),
  warm_start=str(ORIG),warm_start_sha256=sha(ORIG),warm_start_update=4830,optimizer='fresh Adam',lr=0.01,
  seed=617037,weight_decay=0,max_grad_norm=0.5,max_updates=32,margin=0.2,stagnation_patience=4,min_improvement=1e-7,
  trainable=['ward_actor.2.weight[6:8]','ward_actor.2.bias[6:8]'],frozen='all other entries, all hidden layers, all other heads, critic',
  objective='Full batch, seed-weighted softplus of the losing minus winning effective logit. Weights from paired all-7 minus all-6 mean curriculum-joint reward. Include geometry prior in effective logit. Stop once minimum class margin over all logits reaches 0.2.',
  source='3 development seeds x 60 ticks x 11 wards x both original/code-7 observed states. No held-out input.',
  execution='Stock controller and checkpoint loader. Geometry-prior hybrid. Only for inference. No resume as PPO.',
  development_seeds=DEV))
print('Pretraining config',sha(C/'bounded-config.json'))
