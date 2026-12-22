"""Trace the existing persistent ns-3 execution, using the same action executor for matched arms.
This script runs one case in its own process. No change is made to the shared project code.
"""
from common import *
D=D/'association'
TRACE=D/'tracing/hospital-join-observe'
import argparse, dataclasses, gzip, collections
import numpy as np
import torch
from hospital_ns3 import persistent_hospital as ph
from wardrl.hospital.sim import WardAction,sampling_controls

def canon(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False)
def put(out,row):out.write(canon(row)+'\n')
def inputs(arm):
    if arm in ('frozen','frozen-reset','hybrid7'):return ORIG
    if arm=='ris-head':return C/'ris-head.pt'
    return None

class GeometryPolicy:
    """Deterministic comparator. No learned decisions. Use the native admission and AP hooks."""
    geometry_prior_enabled=False
    def __init__(self,controller,mode):
        self.c=controller
        self.mode=mode
    def decision(self,obs,greedy=True):
        out={}
        for wid,ids,_patients,_wf,_nc,naps,_prior in obs:
            code=self.c.sim.radios[wid].coverage_code(self.c.args.propagation,objective='minimax')
            out[wid]=WardAction(code=int(code),charging_fraction=0.,rate_fraction=1.,
              patient_weights={p:1. for p in ids},ap_limit=naps,max_packets=1.,sampling_scale=1.,
              association_mode='sinr' if self.mode=='geo-sinr' else 'balanced')
        return out,None,None,None,None

def run(phase,arm,seed,seconds,directory):
    check_inputs()
    protocol=read(D/'protocol.json')
    assert sha(D/'protocol.json')=='cf0dac462d7a814cf787f53e6562abc049936ef657fa8a7895467b3470e26028'
    assert sha(C/'association/access-profile.json')==protocol['access_profile_sha256']
    assert sha(C/'ris-head.pt')==protocol['access_profile']['checkpoint_sha256']
    assert sha(TRACE)==read(D/'build.json')['traced']['sha256']
    extra=['--associationSlotUs=0'] if phase in ('standard','check-standard') else [protocol['access_profile']['cli']]
    os.environ['HOSPITAL_NS3_EXTRA_ARGS']=' '.join(extra)
    if phase=='held':
        selection=read(D/'promotion.json')
        assert selection['promoted'] and arm in selection['held_arms']
        assert sha(D/'protocol.json')==selection['protocol_sha256']
        assert sha(Path(__file__))==selection['runner_sha256']
        assert seed in protocol['held_out']['seeds'] and seconds==protocol['held_out']['seconds']
        if inputs(arm):assert sha(inputs(arm))==selection['controller_sha256']
    else:
        assert seconds==60
        if phase in ('standard','spaced'):
            assert seed in protocol['development']['extra_seeds'] and arm=='ris-head'
        else:
            assert seed in DEV and phase in ('dev','check-standard')
    assert arm in ('ris-head','heuristic','geo-balanced','geo-stable','geo-sinr')
    assert arm in ('heuristic','frozen','frozen-reset','hybrid7','ris-head','geo-balanced','geo-sinr','geo-stable')
    if arm=='frozen-reset':
        assert (D/'diagnostics/stale-power-evidence.json').is_file()
    out=directory/f'{arm}-{seed}.json'
    assert not out.exists()
    aux=out.with_suffix('.observer')
    aux.mkdir(parents=True,exist_ok=False)
    os.environ['HOSPITAL_TRACE_DIR']=str(aux.resolve())
    argv=['--config',str(CFG),'--output',str(out),'--binary',str(TRACE),
          '--duration',str(seconds),'--interval','.25','--control-interval','1',
          '--sampling-profile','priority-adaptive','--charger','off','--initial-battery-j','50',
          '--server-arp-prefill','--seed',str(seed),'--event-trace','--propagation','reflected',
          '--controller','mahdrl' if inputs(arm) else 'heuristic']
    if inputs(arm):argv+=['--checkpoint',str(inputs(arm))]
    if arm!='heuristic':
        argv+=['--mahdrl-rate-allocation','on','--mahdrl-ap-activation','on']
    if arm=='hybrid7':argv+=['--ris-policy','geometry-minimax']
    before=sha(inputs(arm)) if inputs(arm) else None
    identity=dict(cohort_id=D.name,phase=phase,arm=arm,seed=seed,seconds=seconds,config_sha256=sha(CFG),
        protocol_sha256=sha(D/'protocol.json'),argv=argv,runner_sha256=sha(__file__),
        observer_sha256=sha(TRACE),checkpoint_sha256=before,extra_args=extra,
        profile_sha256=protocol['access_profile_sha256'] if extra[0].endswith('4000') else None,
        method='geometry-minimax heuristic, matched hooks' if arm.startswith('geo-') else
               'original heuristic (historical gate)' if arm=='heuristic' else
               'geometry-minimax override hybrid' if arm=='hybrid7' else 'curriculum policy with geometry prior (hybrid)')
    print(canon(identity),flush=True)
    save(aux/'command.json',identity)
    controls=gzip.open(aux/'control.jsonl.gz','xt',compresslevel=2)
    obslog=gzip.open(aux/'policy.jsonl.gz','xt',compresslevel=2)
    n_resets=0
    class Observer(ph.HospitalController):
        def __init__(self,*a,**kw):
            super().__init__(*a,**kw)
            assert len(self.sim.patients)==110 and len(self.sim.topology.wards)==11
            assert self.dynamics is None
            self.initial=dict(self.codes)
            if arm.startswith('geo-'):
                self.model=GeometryPolicy(self,arm)
            if self.model is not None:
                decide=self.model.decision
                def wrapped(obs,greedy=True):
                    ctx=[]
                    handle=None
                    sample_logits=inputs(arm) and (phase!='held' or self.last_time<=4)
                    if sample_logits:
                        assert self.model.geometry_prior_enabled
                        handle=self.model.ward_actor.register_forward_hook(lambda m,i,o:ctx.append((i[0].tolist(),o.detach().tolist())))
                    try: result=decide(obs,greedy=greedy)
                    finally:
                        if handle:handle.remove()
                    self.choices=result[0]
                    assert all(a.sampling_scale==1. for a in self.choices.values()),'workload mismatch'
                    if sample_logits:
                        assert len(ctx)==len(obs)==11
                        for row,(context,logits) in zip(obs,ctx):
                            wid,ids,features,wf,ncodes,naps,prior=row
                            assert prior is not None
                            actual=np.array(logits[:ncodes])+prior.numpy()
                            assert int(actual.argmax())==self.choices[wid].code
                            put(obslog,dict(t=self.last_time-1,ward=wid,pids=ids,features=features.tolist(),
                                   wf=wf.tolist(),context=context,logits=logits[:ncodes],
                                   prior=prior.tolist(),greedy=int(actual.argmax()),aps=naps))
                    return result
                self.model.decision=wrapped
        def deltas(self,rows):
            self._inc=super().deltas(rows)
            return self._inc
        def heuristic(self,window,rows,now):
            if not arm.startswith('geo-'):
                return super().heuristic(window,rows,now)
            # Same WardAction -> patient caps, AP controls and TPC as checkpoint arms.
            self.mahdrl(rows,self._inc,self.args.control_interval)
            if arm=='geo-stable':
                # Keep an existing live link with predicted power above the receiver requirement.
                # Otherwise use the balanced request (including unassociated recovery).
                for pid in list(self.association_targets):
                    ward=self.ward_of[pid]
                    ap=rows[pid]['ap_id']
                    if self.ap_available.get((ward.id,ap),False):
                        loc=next(i for i,b in enumerate(ward.beds) if b.id==pid)
                        apidx=list(ward.access_points).index(ap)
                        gains=self.csi_gains(ward,self.codes[ward.id])
                        if self.uplink_feasible(gains)[loc,apidx]:
                            self.association_targets.pop(pid)
        def tpc(self,pid,delta):
            nonlocal n_resets
            w=self.ward_of[pid].id
            if arm=='frozen-reset' and self.codes[w]!=self.previous_codes[w]:
                n_resets+=1
                return self.nominal
            return super().tpc(pid,delta)
        def tick(self,states):
            self.previous_codes=dict(self.codes)
            applied={int(k):int(v) for state in states.values() for k,v in state['applied_ris_codes'].items()}
            if self.last_time>1.:
                assert applied==self.previous_codes,(applied,self.previous_codes)
            assert not any(s.get('events_dropped') or s.get('test_injected_drops') for s in states.values())
            res=super().tick(states)
            now,dt,rows,deltas,window,energy=res
            a=self.action()
            for pid,patient in self.sim.patients.items():
                k=str(pid)
                desired=sampling_controls(self.net,patient.priority,1.)
                assert a['patient_sampling_intervals_s'][k]==desired['interval_s']
                assert a['patient_sampling_thresholds_s'][k]==desired['threshold_s']
                assert a['patient_sampling_cooldowns_s'][k]==desired['cooldown_s']
            assert all(a['patient_enabled'].values())
            arec=dict(t=now-1,applied_at_entry=applied,initial=self.initial,
                priorities={p:int(x.priority) for p,x in self.sim.patients.items()},
                on_entry_ap={f"{x['ward']}:{x['ap_id']}":x['enabled'] for s in states.values() for x in s['ap_status']},
                action=a,choices={int(w):dataclasses.asdict(c) for w,c in getattr(self,'choices',{}).items()})
            put(controls,arec)
            return res
    ph.HospitalController=Observer
    torch.set_num_threads(1)
    try:ph.main(argv)
    finally:
        controls.close();obslog.close()
    r=read(out)
    assert r['controller_ticks_per_group']==[seconds]*3 and r['server_arp_prefilled']
    assert abs(r['energy']['residual_j'])<1e-6 and r['energy']['unserved_j']==0
    assert len(r['per_patient'])==110 and len(r['packet_event_csv'])==3
    assert len(list(aux.glob('packet-events-*.csv')))==3
    if before:assert before==sha(inputs(arm))
    icu=[p for p in r['per_patient'] if p['ward']==11]
    print(canon(dict(arm=arm,peak_ms=max(p['peak_aoi_s'] for p in icu)*1e3,mac=r['mac_final_failures'],
        hospital_gen=r['generated'],icu_gen=sum(p['generated'] for p in icu),icu_rx=sum(p['received'] for p in icu),
        changes=r['ap_changes'],resets=n_resets,energy=r['energy']['spent_j'])))
if __name__=='__main__':
    phase,arm,seed,seconds=sys.argv[1:]
    run(phase,arm,int(seed),int(seconds),D/phase)
