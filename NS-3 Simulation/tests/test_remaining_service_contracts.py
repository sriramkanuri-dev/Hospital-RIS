"""Close remaining service evidence gaps without asserting full backend parity."""
import csv, json, os
from pathlib import Path
from dataclasses import replace
from collections import deque
import numpy as np
import pytest
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import WardAction, HospitalSimulation
from wardrl.hospital.radio import WardRadio
from hospital_ns3.ns3_adapter import run_channel_plan
from hospital_ns3.persistent_hospital import persistent_rate_allocation_caps
from hospital_ns3.deadline_metrics import analyze_packet_events
from _action_fixture import BASE_CONFIG, BINARY


def save(root,name,data):
    with (root/name).open('x') as f:json.dump(data,f,indent=2,default=lambda x:x.item())


@pytest.fixture
def artifact(tmp_path,request):
    base=Path(os.environ.get('HOSPITAL_REMAINING_PARITY_DIR',str(tmp_path)))
    out=base/request.node.name;out.mkdir(parents=True,exist_ok=False)
    return out


def test_score_allocation_gap_is_material_above_minimum(artifact):
    s=HospitalSettings.load(BASE_CONFIG);sim=s.simulation(48301);ward=sim.topology.wards[0]
    n=s.network;ids=sorted(sim.patients);action=WardAction(rate_fraction=.4,patient_weights={ids[0]:1.,ids[1]:1.})
    actual=persistent_rate_allocation_caps({ward.id:action},[ward],{p:1 for p in ids},network=n,
        control_interval_s=.05,python_step_s=.05,return_rates=True,queued_patients=set(ids))
    # Identical supplied allocator state. Python aoi score depends on class/age/SINR/queue.
    for i,pid in enumerate(ids):
        p=sim.patients[pid];p.priority=i*2;p.queue=deque([0.]);p.latest_generation_s=0.;p.last_service_s=0.
    now=1.;signal=10.
    scores=np.array([sim._score('aoi',sim.patients[p],signal,0.,now)+now/max(n.deadlines_s) for p in ids])
    expected=HospitalSimulation._allocate(scores,np.full(2,n.max_patient_rate_bps),n.ward_rate_bps*.4,n.min_patient_rate_bps)
    save(artifact,'comparison.json',dict(seed=48301,scores=scores.tolist(),python_rates=expected.tolist(),ns3_rates=actual,
        status='known_gap_weights_only_allocator_omits_base_score'))
    assert not np.allclose(expected,list(actual.values()))
    assert expected[1]>expected[0] and actual[ids[0]]==actual[ids[1]]


def test_python_offline_buffer_uses_residual_credit(artifact):
    s=HospitalSettings.load(BASE_CONFIG);n=replace(s.network,adaptive_sampling=False,adaptive_backpressure=False,
        priority_change_probability=0.,sampling_intervals_s=(10.,)*3,min_patient_rate_bps=32000.)
    s=replace(s,network=n);sim=s.simulation(48302);ward=sim.topology.wards[0]
    code=WardRadio(ward,s.radio).coverage_code('reflected')
    for p in sim.patients.values():
        p.next_sample_s=10.;p.buffer.append(('normal',99,-1.));p.buffered_count=1;p.credit_bits=1023.
        p.queue.append(0.);p.queue_sequences.append(1)
    sim.step('aoi',{ward.id:WardAction(code=code)})
    events=list(sim.events);records={pid:dict(buffered_attempted=p.buffered_attempted,
        buffered_delivered=p.buffered_delivered,live_received=p.received,latest_generation_s=p.latest_generation_s) for pid,p in sim.patients.items()}
    save(artifact,'python.json',dict(seed=48302,events=events,patients=records,
        ns3_counterpart='absent; no offline eventual-delivery queue protocol'))
    assert any(e['kind']=='buffered_packet' for e in events)
    assert all(p.latest_generation_s>=0 for p in sim.patients.values())


@pytest.mark.parametrize('control_interval',[.05,.1])
def test_midrun_sampling_and_real_mac_failure_conserve_application_records(artifact,control_interval):
    s=HospitalSettings.load(BASE_CONFIG);s=replace(s,network=replace(s.network,adaptive_sampling=False,
        adaptive_backpressure=False,priority_change_probability=0.,queue_limit=1))
    patients=s.simulation(48303).patients;ticks=[]
    def control(state,_channel):
        ticks.append(state);t=float(state['time_s'])-1.
        # Keep the outage < a beacon-loss train, allowing genuine data MAC final failures.
        loss=-55. if 1.0<=t<1.4 else 0.
        return dict(patient_service_bps={str(p):32000. for p in patients},
            patient_service_queue_limits={str(p):1 for p in patients},
            patient_sampling_intervals_s={str(p):(.05 if t<2. else .1) for p in patients},
            patient_link_shadowing_db={f'{p}:1':loss for p in patients})
    result=run_channel_plan('service-gaps',1,'reflected',-1,'pi4',48303,4.,.05,False,BINARY,s,
        packet_event_dir=artifact/'events',stagger_fraction=0.,control_callback=control,
        control_interval=control_interval,server_arp_prefill=True)
    save(artifact,'result.json',result);save(artifact,'ticks.json',ticks)
    events=[r for f in (artifact/'events').glob('*.csv') for r in csv.DictReader(f.open())]
    final=result['per_channel'][0]['per_patient_radio']
    assert sum(r['mac_final_failed'] for r in final)>0,'genuine MAC loss fixture required'
    for row in final:
        assert row['generated']==row['received']+row['application_pending_packets']+row['service_queue_dropped']+row['service_superseded']
        assert row['application_pending_packets']<=1
    for pid in patients:
        gen={int(r['sequence']):float(r['generation_s']) for r in events if r['event']=='generated' and int(r['patient_id'])==pid}
        rx=[r for r in events if r['event']=='received' and int(r['patient_id'])==pid]
        assert len({r['sequence'] for r in rx})==len(rx)
        assert all(gen[int(r['sequence'])]==float(r['generation_s'])<=float(r['server_receive_s']) for r in rx)
        assert all(float(r['generation_s'])>=1. for r in events if r['patient_id']==str(pid))
        times=sorted(gen.values());late=[t for t in times if t>3.2]
        assert all(abs(b-a-.1)<1e-7 for a,b in zip(late,late[1:])),late
    dl=analyze_packet_events([str(x) for x in (artifact/'events').glob('*.csv')],
        {p:'normal' for p in patients},{'normal':.2},5.25)
    save(artifact,'deadline.json',dl)


def test_multiple_atomic_attempts_are_an_explicit_backend_gap(artifact):
    s=HospitalSettings.load(BASE_CONFIG)
    s=replace(s,network=replace(s.network,adaptive_sampling=False,adaptive_backpressure=False,
        priority_change_probability=0.,sampling_intervals_s=(.05,)*3,min_patient_rate_bps=32000.))
    sim=s.simulation(48304);ward=sim.topology.wards[0];code=WardRadio(ward,s.radio).coverage_code('reflected')
    class Fail:
        def __init__(self,rng):self.rng=rng
        def random(self,*a,**kw):return np.ones_like(self.rng.random(*a,**kw))
    sim.packet_rng=Fail(sim.packet_rng);rows=[]
    for _ in range(6):
        sim.events.clear();sim.step('aoi',{ward.id:WardAction(code=code)})
        rows.append(dict(time_s=sim.time_s,events=list(sim.events),patients={pid:dict(attempted=p.attempted,credit=p.credit_bits) for pid,p in sim.patients.items()}))
    save(artifact,'python.json',dict(seed=48304,steps=rows,
        difference='Python can retry several atomic attempts per 50 ms; ns-3 submits once per quantum and waits for MAC queue'))
    assert any(sum(e['kind']=='packet' and e['bed']==pid for e in r['events'])>1 for r in rows for pid in sim.patients)


def test_queued_allocator_uses_shared_class_age_fairness_score(artifact):
    from hospital_ns3.persistent_hospital import persistent_service_scores
    s=HospitalSettings.load(BASE_CONFIG);sim=s.simulation(48301);ward=sim.topology.wards[0]
    ids=sorted(sim.patients);n=s.network;now=1.
    choices={ward.id:WardAction(rate_fraction=.4,patient_weights={ids[0]:2.,ids[1]:.5})}
    rows={p:dict(age_s=1.,application_pending_packets=1,last_application_send_s=0.) for p in ids}
    for i,pid in enumerate(ids):
        p=sim.patients[pid];p.priority=i*2;p.queue=deque([0.]);p.latest_generation_s=0.;p.last_service_s=0.
    original=[(p.latest_generation_s,list(p.queue),p.last_service_s) for p in sim.patients.values()]
    debt={ids[0]:2.,ids[1]:4.}
    supplied=persistent_service_scores(sim,rows,{p:10. for p in ids},choices,now,debt)
    expected_scores=np.array([sim._score('aoi',sim.patients[p],10.,0.,now)*choices[ward.id].patient_weights[p]+now/max(n.deadlines_s)+debt[p]/10 for p in ids])
    assert list(supplied.values())==pytest.approx(expected_scores)
    expected=HospitalSimulation._allocate(expected_scores,np.full(2,n.max_patient_rate_bps),n.ward_rate_bps*.4,n.min_patient_rate_bps)
    actual=persistent_rate_allocation_caps(choices,[ward],{p:1 for p in ids},network=n,control_interval_s=.05,
        python_step_s=.05,return_rates=True,queued_patients=set(ids),patient_scores=supplied)
    assert list(actual.values())==pytest.approx(expected)
    assert original==[(p.latest_generation_s,list(p.queue),p.last_service_s) for p in sim.patients.values()]
    save(artifact,'matched-scores.json',dict(seed=48301,python_scores=expected_scores.tolist(),ns3_scores=supplied,
        python_rates=expected.tolist(),ns3_rates=actual))
