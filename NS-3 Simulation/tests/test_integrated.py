from __future__ import annotations
import sys, csv
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1];PROJECT=ROOT.parent
BINARY=ROOT/'build/hospital-ns3'
sys.path.insert(0,str(PROJECT));sys.path.insert(0,str(ROOT/'src'))
from hospital_ns3.replay import summarize
from hospital_ns3.runner import python_run
from wardrl.hospital.settings import HospitalSettings


def test_selected_topology_and_passive_ris():
    settings=HospitalSettings.load(ROOT/'config/hospital_v2_selected.json')
    sim=settings.simulation(2303);top=sim.topology
    assert len(top.wards)==11 and sum(len(w.beds) for w in top.wards)==110
    assert sum(len(w.access_points) for w in top.wards)==23
    assert sum(len(w.beds) for w in top.wards if w.config.kind=='icu')==10
    assert len(sim.radios)==11 and len(sim.patients)==110
    assert settings.radio.elements==512 and settings.network.battery_capacity_j==32.


def test_replay_pdr_and_server_aoi_ignore_out_of_order_updates():
    # Synthetic unit-test events, not reported as experiment evidence.
    events=[
      {'event':'generated','station':0,'sequence':1,'generation_s':.1,'server_receive_s':None,'age_s':None},
      {'event':'generated','station':0,'sequence':2,'generation_s':.2,'server_receive_s':None,'age_s':None},
      {'event':'received','station':0,'sequence':2,'generation_s':.2,'server_receive_s':.25,'age_s':.05},
      {'event':'received','station':0,'sequence':1,'generation_s':.1,'server_receive_s':.3,'age_s':.2},
    ]
    result=summarize(events,.5,priorities={0:'critical'})
    assert result['generated']==2 and result['received']==2 and result['pdr']==1.
    assert result['priority_weighted_mean_aoi_s']>=0.
    assert result['per_station'][0]['peak_aoi_s']<=.5


def test_python_integrated_run_and_energy_causality(tmp_path):
    config=ROOT/'config/hospital_v2_selected.json'
    settings=HospitalSettings.load(config);sim=settings.simulation(441)
    before={pid:p.battery_j for pid,p in sim.patients.items()}
    result=sim.step(policy='fair')
    rows={p['id']:p for p in result['patients']}
    for pid,row in rows.items():
        expected=before[pid]+row['battery_net_j']
        assert row['battery_j']==pytest.approx(expected,abs=1e-9)
        assert 0.<=row['battery_j']<=settings.network.battery_capacity_j
        assert row['stored_j']<=row['dc_w']*settings.network.interval_s*settings.network.pmu_efficiency*settings.network.charge_efficiency+1e-15
    events=tmp_path/'python-events.jsonl'
    output=python_run(config,441,.5,'fair',events_path=events)
    assert Path(output['packet_events_jsonl'])==events.resolve() and events.stat().st_size>0
    assert output['beds']==110 and output['received']<=output['generated']
    assert 0<=output['pdr']<=1 and output['battery_survivors']==110
    assert output['mean_rf_received_w']>=0 and output['mean_dc_harvested_w']>=0


def test_closed_loop_backoff_and_energy_conservation():
    from hospital_ns3.closed_loop import heuristic_action, energy_epoch
    low=heuristic_action({'pdr':.95,'priority_weighted_mean_aoi_s':.2},{},.25,.25,-1,'balanced')
    assert low['sampling_interval_s']>.25  # observed packet loss reduces offered load
    settings=HospitalSettings.load(ROOT/'config/hospital_v2_selected.json')
    sim=settings.simulation(992)
    summary={'epoch_duration_s':1.,'per_station':[], 'mac_failed_data_attempts':0}
    battery={pid:settings.network.initial_battery_j for pid in sim.patients}
    codes={w.id:w.radios[0] if hasattr(w,'radios') else 0 for w in sim.topology.wards}
    ledger=energy_epoch(settings,sim,[],summary,codes,.6,battery)
    assert abs(ledger['conservation_residual_j'])<1e-9
    assert ledger['net_energy_j']<0  # no artificial charging; configured sleep load exceeds modeled RF harvest


def test_expected_offline_station_has_aging_without_fake_packets():
    result=summarize([],1.,expected_stations={7})
    assert result['stations']==1 and result['generated']==0 and result['received']==0
    assert result['per_station'][0]['mean_aoi_s']==pytest.approx(.5)
    assert result['per_station'][0]['pdr']==0.


def test_closed_loop_energy_counts_ns3_packet_events_once():
    from hospital_ns3.closed_loop import energy_epoch
    settings=HospitalSettings.load(ROOT/'config/hospital_v2_selected.json')
    sim=settings.simulation(993);pid=next(iter(sim.patients));battery={k:settings.network.initial_battery_j for k in sim.patients}
    events=[{'event':'generated','station':pid},{'event':'received','station':pid}]
    result=energy_epoch(settings,sim,events,{'epoch_duration_s':1.,'mac_failed_data_attempts':0},
                        {w.id:0 for w in sim.topology.wards},.6,battery)
    assert sum(x['generated_packets'] for x in result['per_patient'])==1
    n=len(sim.patients);net=settings.network
    expected=n*(net.sleep_w+net.leakage_w)+(net.sample_j+net.processing_j+
             net.active_w*net.sample_active_s+net.transmit_j+net.active_w*net.tx_active_extra_s+net.reception_j)
    assert result['sensor_energy_spent_j']==pytest.approx(expected,abs=1e-12)
    assert abs(result['conservation_residual_j'])<1e-9


def test_streaming_aoi_matches_batch_and_has_bounded_duplicate_state():
    from hospital_ns3.replay import StreamingAoI, summarize
    events=[
      {'event':'generated','station':1,'sequence':0,'generation_s':.1},
      {'event':'received','station':1,'sequence':0,'generation_s':.1,'server_receive_s':.12},
      {'event':'generated','station':2,'sequence':0,'generation_s':.2},
      {'event':'received','station':2,'sequence':0,'generation_s':.2,'server_receive_s':.24},
      {'event':'generated','station':1,'sequence':1,'generation_s':.3},
      {'event':'received','station':1,'sequence':1,'generation_s':.3,'server_receive_s':.34},
    ]
    priorities={1:'critical',2:'normal'}; weights={'normal':1.,'moderate':5.,'critical':10.}
    batch=summarize(events,.5,priorities=priorities,weights=weights,expected_stations={1,2})
    stream=StreamingAoI({1,2},weights=weights)
    first=stream.update(events[:2],.2,priorities)
    result=stream.update(events[2:],.5,priorities)
    assert result['generated']==batch['generated'] and result['received']==batch['received']
    assert result['mean_server_aoi_s']==pytest.approx(batch['mean_server_aoi_s'])
    assert result['priority_weighted_mean_aoi_s']==pytest.approx(batch['priority_weighted_mean_aoi_s'])
    assert result['maximum_instantaneous_aoi_s']==pytest.approx(batch['maximum_instantaneous_aoi_s'])
    assert len(stream.state[1]['rx_seen'])<=stream.duplicate_window


@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
def test_persistent_ns3_controller_keeps_run_alive_and_exports_patient_sinr(tmp_path):
    from hospital_ns3.ns3_adapter import run_channel_plan
    cfg=ROOT/'config/dynamic-test/one-ward-two-beds.json'
    settings=HospitalSettings.load(cfg); ticks=[]
    def control(state,channel):
        ticks.append((state,channel))
        return {'interval_s':.25,'tx_power_dbm':17.}
    result=run_channel_plan('persistent-test',1,'reflected',-1,'pi4',8123,1.5,.25,False,
        BINARY,settings,packet_event_dir=tmp_path/'events',control_callback=control,
        control_interval=.5)
    assert ticks and result['generated']>0
    assert isinstance(result['per_channel'][0]['controller_ticks'],int)
    patients=result['per_channel'][0]['per_patient_sinr']
    assert len(patients)==2 and all(x['samples']>0 for x in patients)
    csv_path=Path(result['per_channel'][0]['packet_events_csv'])
    with csv_path.open(newline='') as f: rows=list(csv.DictReader(f))
    assert rows and all(row.get('tx_power_dbm') not in ('',None) for row in rows)


@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
@pytest.mark.parametrize('seed',[4401,4402,4403])
def test_explicit_target_ap_roaming_is_confirmed_and_packets_continue(tmp_path,seed):
    from hospital_ns3.ns3_adapter import run_channel_plan
    settings=HospitalSettings.load(ROOT/'config/dynamic-test/one-ward-two-beds.json')
    mapping=settings.export(); mapping['wards'][0]['manual_aps']=2
    settings=HospitalSettings.from_mapping(mapping)
    topology=settings.simulation(seed).topology
    aps=list(topology.wards[0].access_points)
    patient_id=topology.wards[0].beds[0].id
    assert len(aps)==2
    state={'initial_ap':None,'target_ap':None,'requested':False,'returned':False,'confirmed':[]}
    def control(snapshot,channel):
        patient=next(row for row in snapshot['per_patient'] if row['patient_id']==patient_id)
        actual=patient.get('ap_id')
        if actual is not None and patient.get('handover_confirmations',0)>len(state['confirmed']):
            state['confirmed'].append((snapshot['time_s'],actual,patient['generated'],patient['received']))
        if not state['requested'] and actual is not None:
            state['initial_ap']=actual
            state['target_ap']=next(ap for ap in aps if ap!=actual)
            state['requested']=True
            code=1 if state['target_ap']==aps[0] else 2
            return {'patient_ap_association':{str(patient_id):state['target_ap']},
                    'ris_codes':{'1':code}}
        if state['requested'] and not state['returned'] and actual==state['target_ap']:
            state['returned']=True
            code=1 if state['initial_ap']==aps[0] else 2
            return {'patient_ap_association':{str(patient_id):state['initial_ap']},
                    'ris_codes':{'1':code}}
        return {}
    result=run_channel_plan('target-roam-test',1,'reflected',-1,'pi4',seed,6.,.25,False,
        BINARY,settings,packet_event_dir=tmp_path/f'events-{seed}',control_callback=control,
        control_interval=.5)
    station=result['per_channel'][0]['per_station_radio'][0]
    assert state['requested'] and state['returned']
    assert station['handover_requests']==2 and station['handover_confirmations']==2
    assert station['deassoc_events']==2 and station['assoc_events']==3
    assert station['handover_rejections']==0 and station['ap_index']==aps.index(state['initial_ap'])
    assert result['pdr']>=.95 and station['received']>0
    assert len(state['confirmed'])==2
    assert state['confirmed'][0][1]==state['target_ap']
    assert state['confirmed'][1][1]==state['initial_ap']
    # Server-side receives continue after both actual association confirmations;
    # generation and receive counters are monotonic across the same STA/socket.
    csv_path=Path(result['per_channel'][0]['packet_events_csv'])
    with csv_path.open(newline='') as f: packet_rows=list(csv.DictReader(f))
    confirm2=state['confirmed'][1][0]
    assert any(row['event']=='received' and float(row['server_receive_s'])>=confirm2
               for row in packet_rows)
    offered_after=sum(row['event']=='generated' and float(row['generation_s'])>=confirm2
                      for row in packet_rows)
    delivered_after=sum(row['event']=='received' and float(row['generation_s'])>=confirm2
                        for row in packet_rows)
    assert offered_after>=8 and delivered_after/offered_after>=.99
    assert 0.<station['last_handover_time_s']-station['handover_request_time_s']<.2
    assert station['arp_dropped']==0 and station['ip_dropped']==0


@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
def test_repeated_roaming_releases_ap_aid_before_station_returns(tmp_path):
    """Repeated target-AP returns must reuse released AIDs and preserve UDP service."""
    from hospital_ns3.ns3_adapter import run_channel_plan
    settings=HospitalSettings.load(ROOT/'config/dynamic-test/one-ward-two-beds.json')
    mapping=settings.export(); mapping['wards'][0]['manual_aps']=2
    settings=HospitalSettings.from_mapping(mapping)
    topology=settings.simulation(4410).topology
    aps=list(topology.wards[0].access_points); patient_id=topology.wards[0].beds[0].id
    state={'moves':0,'desired':None,'confirmed':[]}
    def control(snapshot,channel):
        patient=next(row for row in snapshot['per_patient'] if row['patient_id']==patient_id)
        actual=patient.get('ap_id')
        count=int(patient.get('handover_confirmations',0))
        while len(state['confirmed'])<count:
            state['confirmed'].append((actual,patient['received']))
            state['moves']+=1
            state['desired']=next(ap for ap in aps if ap!=state['desired'])
        if actual is not None and state['desired'] is None:
            state['desired']=next(ap for ap in aps if ap!=actual)
        if actual is not None and state['moves']<6 and actual!=state['desired']:
            code=1 if state['desired']==aps[0] else 2
            return {'patient_ap_association':{str(patient_id):state['desired']},
                    'ris_codes':{'1':code}}
        return {}
    result=run_channel_plan('repeated-aid-release-test',1,'reflected',-1,'pi4',4410,16.,.25,False,
        BINARY,settings,packet_event_dir=tmp_path/'repeated-aid-events',control_callback=control,
        control_interval=.5)
    station=result['per_channel'][0]['per_station_radio'][0]
    assert station['handover_confirmations']>=6
    assert station['disassociation_frames_acked']>=6
    assert station['old_ap_association_releases']>=6
    assert station['received']>=station['generated']-station['handover_confirmations']-2
    assert state['confirmed'] and station['received']>state['confirmed'][-1][1]
    assert station['ap_index'] is not None


@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
def test_unheard_target_ap_is_rejected_without_disconnecting_current_station():
    from hospital_ns3.ns3_adapter import run_channel_plan
    settings=HospitalSettings.load(ROOT/'config/dynamic-test/one-ward-two-beds.json')
    mapping=settings.export(); mapping['wards'][0]['manual_aps']=2
    settings=HospitalSettings.from_mapping(mapping)
    topology=settings.simulation(4404).topology; aps=list(topology.wards[0].access_points)
    patient_id=topology.wards[0].beds[0].id; requested=False
    def control(snapshot,channel):
        nonlocal requested
        patient=next(row for row in snapshot['per_patient'] if row['patient_id']==patient_id)
        if not requested:
            requested=True
            return {'patient_ap_association':{str(patient_id):aps[1]},
                    'patient_link_shadowing_db':{f'{patient_id}:{aps[1]}':-200.0}}
        return {}
    result=run_channel_plan('unheard-target-test',1,'reflected',-1,'pi4',4404,3.,.25,False,
        BINARY,settings,control_callback=control,control_interval=.5)
    station=result['per_channel'][0]['per_station_radio'][0]
    assert requested and station['handover_rejections']==1
    assert station['handover_requests']==0 and station['deassoc_events']==0
    assert station['received']>0 and station['ap_index'] is not None


@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
def test_icu_radio_failure_with_explicit_target_ap_failover(tmp_path):
    from hospital_ns3.ns3_adapter import run_channel_plan
    settings=HospitalSettings.load(ROOT/'config/dynamic-test/one-ward-two-beds.json')
    mapping=settings.export();mapping['wards'][0]['manual_aps']=3
    mapping['wards'][0]['kind']='icu';mapping['radio']['direct']=True
    settings=HospitalSettings.from_mapping(mapping)
    topology=settings.simulation(5001).topology;ward=topology.wards[0]
    patient_id=ward.beds[0].id;ap_ids=list(ward.access_points);initial={}
    def control(snapshot,channel):
        patient=next(row for row in snapshot['per_patient'] if row['patient_id']==patient_id)
        if patient.get('ap_id') is not None and not initial:
            initial['ap_id']=patient['ap_id']
            initial['ap_index']=ap_ids.index(patient['ap_id'])
            initial['target']=next(ap for ap in ap_ids if ap!=patient['ap_id'])
            return {'patient_ap_association':{str(patient_id):initial['target']},
                    'ap_enabled':{str(initial['ap_index']):0}}
        return {}
    result=run_channel_plan('icu-ap-failover',1,'combined',-1,'pi4',5001,5.,.25,False,
        BINARY,settings,packet_event_dir=tmp_path/'icu-ap-failover-events',
        control_callback=control,control_interval=.5)
    station=result['per_channel'][0]['per_station_radio'][0]
    assert initial and station['ap_index']==ap_ids.index(initial['target'])
    assert station['handover_confirmations']==1 and station['deassoc_events']==1
    assert station['arp_dropped']==0 and station['ip_dropped']==0
    assert station['received']>=station['generated']-1


@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
def test_persistent_shared_ris_action_changes_reflected_link_gain(tmp_path):
    from hospital_ns3.ns3_adapter import run_channel_plan
    settings=HospitalSettings.load(ROOT/'config/dynamic-test/one-ward-two-beds.json')
    means=[]
    for code in (0,7):
        result=run_channel_plan('ris-action',1,'reflected',-1,'pi4',8134,2.5,.25,False,
            BINARY,settings,packet_event_dir=tmp_path/f'code-{code}',
            control_callback=lambda state,channel,c=code:{'interval_s':.25,'tx_power_dbm':17.,'ris_codes':{'1':c}},
            control_interval=.5)
        assert result['per_channel'][0]['controller_ticks']
        means.append(result['mean_rx_sinr_linear'])
    assert means[0] != pytest.approx(means[1],rel=1e-3)


# Regression tests for defects found by the 2026-12-12 smoke and regression audit.


def test_cli_traces_follow_output_and_spare_recorded_evidence(tmp_path):
    import json,os,subprocess
    recorded=ROOT/'results/python-events-seed1603.jsonl'
    before=recorded.stat().st_mtime_ns if recorded.exists() else None
    output=tmp_path/'variant.json'
    env={**os.environ,'PYTHONPATH':f"{ROOT/'src'}:{PROJECT}"}
    subprocess.run([sys.executable,'-m','hospital_ns3.runner','--mode','python','--seed','1603','--duration','.2',
                    '--output',str(output)],check=True,capture_output=True,env=env,cwd=tmp_path)
    result=json.loads(output.read_text())
    assert Path(result['packet_events_jsonl'])==tmp_path/'variant-events.jsonl'
    assert (recorded.stat().st_mtime_ns if recorded.exists() else None)==before


def test_per_ward_code_file_label_is_portable():
    from hospital_ns3.ns3_adapter import _code_label
    assert _code_label(-1)=='-1' and _code_label(3)=='3'
    label=_code_label({2:7,1:5})
    assert label=='ward1-5_ward2-7' and not set(label)&set(' {}:,\\/')


def test_persistent_channel_barrier_rejects_missing_or_skewed_groups():
    from hospital_ns3.ns3_adapter import _validate_channel_barrier
    aligned={0:{'time_s':2.0},1:{'time_s':2.0000000001},2:{'time_s':2.0}}
    _validate_channel_barrier({0,1,2},aligned)
    with pytest.raises(RuntimeError,match='missing groups'):
        _validate_channel_barrier({0,1,2},{0:aligned[0],1:aligned[1]})
    with pytest.raises(RuntimeError,match='synchronization'):
        _validate_channel_barrier({0,1},{0:{'time_s':2.0},1:{'time_s':2.01}})


@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
def test_closed_loop_ignores_stale_event_files_from_earlier_runs(tmp_path):
    import argparse,json
    from hospital_ns3.closed_loop import run
    output=tmp_path/'run.json'
    epoch=tmp_path/'closed-loop-events'/output.stem/'epoch-0000';epoch.mkdir(parents=True)
    stale=epoch/'closed-loop-reflected-code9-seed3401-channel0.csv'
    rows=['event,station,sequence,ward,bed_position,patient_id,generation_s,server_receive_s,age_s']
    rows+=[f'received,0,{n},1,0,1,1.1,1.2,0.1' for n in range(500)]
    stale.write_text('\n'.join(rows)+'\n')
    args=argparse.Namespace(config=ROOT/'config/hospital_v2_selected.json',config_sequence=None,output=output,
        live_telemetry=tmp_path/'live.json',binary=BINARY,controller='fixed',checkpoint=None,seed=3401,epochs=1,
        epoch_s=.5,interval=.25,channels=3,propagation='reflected',ris_code=-1,ris_objective='minimax',profile='pi4')
    run(args)
    epoch_row=json.loads(output.read_text())['epochs'][0]
    assert epoch_row['aoi']['received']==epoch_row['ns3']['received']
    assert epoch_row['aoi']['generated']==epoch_row['ns3']['generated']
    assert abs(epoch_row['energy']['conservation_residual_j'])<1e-9
    assert stale.exists()  # earlier evidence is left untouched


def test_mahdrl_observation_matches_training_feature_definitions():
    from hospital_ns3.closed_loop import observation
    settings=HospitalSettings.load(ROOT/'config/hospital_v2_selected.json');sim=settings.simulation(2801)
    ward=sim.topology.wards[0];bed=ward.beds[0];ap_ids=list(ward.access_points)
    energy=[{'patient_id':bed.id,'rf_received_w':1e-6,'energy_stored_j':2e-7}]
    obs=observation(settings,sim,{'per_station':[],'epoch_duration_s':2.},{},{},'balanced',
                    {bed.id:ap_ids[0]},.6,energy_rows=energy,geometry=True)
    features=obs[0][2][0]
    assert float(features[11])==pytest.approx(ap_ids[0]/len(ap_ids))  # identifier, as in observe()
    assert float(features[5])>0 and float(features[6])>0  # modeled RF and stored energy are not zeroed
    assert all(item[6] is not None for item in obs)  # geometry prior attached, as in training/evaluation
    assert all(item[6] is None for item in observation(settings,sim,{'per_station':[]},{},{},'balanced'))


def test_energy_ledger_streaming_counters_match_packet_rows():
    from hospital_ns3.closed_loop import energy_epoch
    settings=HospitalSettings.load(ROOT/'config/dynamic-test/one-ward-two-beds.json')
    sim=settings.simulation(8142); pids=sorted(sim.patients)
    events=[{'event':'generated','station':pids[0],'tx_power_dbm':17.},
            {'event':'received','station':pids[0]},
            {'event':'generated','station':pids[1],'tx_power_dbm':16.}]
    codes={str(w.id):0 for w in sim.topology.wards}
    initial={pid:settings.network.initial_battery_j for pid in sim.patients}
    rows=energy_epoch(settings,sim,events,{'epoch_duration_s':1.,'mac_failed_data_attempts':1},codes,.6,initial)
    baseline=10*__import__('math').log10(settings.radio.sensor_power_w/1e-3)
    tx={pids[0]:settings.network.transmit_j*10**((17.-baseline)/10.),
        pids[1]:settings.network.transmit_j*10**((16.-baseline)/10.)}
    counters={'generated_packets':{pids[0]:1,pids[1]:1},'received_packets':{pids[0]:1},'tx_energy_j':tx}
    initial={pid:settings.network.initial_battery_j for pid in sim.patients}
    streamed=energy_epoch(settings,sim,counters,{'epoch_duration_s':1.,'mac_failed_data_attempts':1},codes,.6,initial)
    assert streamed['sensor_energy_spent_j']==pytest.approx(rows['sensor_energy_spent_j'])
    assert streamed['battery_energy_stored_j']==pytest.approx(rows['battery_energy_stored_j'])
    assert streamed['net_energy_j']==pytest.approx(rows['net_energy_j'])
    assert abs(streamed['conservation_residual_j'])<1e-9


@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
def test_closed_loop_runs_sharing_a_folder_keep_their_own_event_files(tmp_path):
    import argparse,json
    from hospital_ns3.closed_loop import run
    def go(name,epoch_s):
        args=argparse.Namespace(config=ROOT/'config/hospital_v2_selected.json',config_sequence=None,
            output=tmp_path/f'{name}.json',live_telemetry=tmp_path/f'{name}-live.json',binary=BINARY,
            controller='fixed',checkpoint=None,seed=3402,epochs=1,epoch_s=epoch_s,interval=.25,channels=3,
            propagation='reflected',ris_code=-1,ris_objective='minimax',profile='pi4')
        run(args);return json.loads(args.output.read_text())['epochs'][0]
    first=go('long',1.);go('short',.5)
    paths=[Path(c['packet_events_csv']) for c in first['ns3']['per_channel']]
    generated=sum(sum(1 for line in p.read_text().splitlines() if line.startswith('generated,')) for p in paths)
    assert generated==first['ns3']['generated']  # first run's evidence was not overwritten


# ---- Claude final smoke test regressions (D11-D17) and persistent hospital runner ----

@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
def test_first_geometry_edge_line_is_applied(tmp_path):
    """D11: the only sensor-AP path loss is the first edge line; dropping it leaves 200 dB and no delivery."""
    import json, subprocess
    geometry=tmp_path/'geometry.txt'
    geometry.write_text('1 1\n0 0 1 0 1 0.25 1\n5 0 3 0 1 0.25 1\n0 1 -1 60.0\n')
    out=subprocess.run([str(BINARY),f'--input={geometry}','--duration=2','--interval=0.25','--seed=7'],
                       capture_output=True,text=True,check=True)
    result=json.loads(out.stdout)
    assert result['generated']>0 and result['received']==result['generated']


def test_streaming_aoi_defers_late_receptions_exactly_like_summarize():
    """D12: receptions after a horizon count as delivered and enter AoI at the next horizon."""
    from hospital_ns3.replay import StreamingAoI
    first=[{'event':'generated','station':1,'sequence':0,'generation_s':.5},
           {'event':'received','station':1,'sequence':0,'generation_s':.5,'server_receive_s':.6},
           {'event':'generated','station':1,'sequence':1,'generation_s':1.9},
           {'event':'received','station':1,'sequence':1,'generation_s':1.9,'server_receive_s':2.1},
           {'event':'generated','station':2,'sequence':0,'generation_s':1.0}]
    second=[{'event':'generated','station':1,'sequence':2,'generation_s':2.05},
            {'event':'received','station':1,'sequence':2,'generation_s':2.05,'server_receive_s':2.08},
            {'event':'generated','station':2,'sequence':1,'generation_s':3.},
            {'event':'received','station':2,'sequence':1,'generation_s':3.,'server_receive_s':3.2}]
    priorities={1:'critical',2:'normal'}
    stream=StreamingAoI(weights={'normal':1.,'moderate':5.,'critical':10.})
    for events,horizon,cumulative in ((first,2.,first),(second,4.,first+second)):
        got=stream.update(events,horizon,priorities=priorities,expected_stations={1,2})
        want=summarize(cumulative,horizon,priorities=priorities,expected_stations={1,2})
        for key in ('generated','received','pdr','mean_server_aoi_s','priority_weighted_mean_aoi_s',
                    'maximum_instantaneous_aoi_s','mean_delay_s','goodput_bps'):
            assert got[key]==pytest.approx(want[key],rel=1e-12,abs=1e-15),key
        for a,b in zip(got['per_station'],want['per_station']):
            assert a['mean_aoi_s']==pytest.approx(b['mean_aoi_s'],rel=1e-12) and a['received']==b['received']


@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
def test_closed_loop_default_clock_reproduces_historical_epoch_horizon(tmp_path):
    """D12: the default epoch clock advances by --epoch-s only (recorded results use it)."""
    import json, subprocess, os
    env={**os.environ,'PYTHONPATH':f"{ROOT/'src'}:{PROJECT}"}
    out=tmp_path/'loop.json'
    subprocess.run([sys.executable,'-m','hospital_ns3.closed_loop','--config',str(ROOT/'config/dynamic-test/one-ward-two-beds.json'),
                    '--controller','fixed','--seed','11','--epochs','2','--epoch-s','1','--output',str(out),
                    '--live-telemetry',str(tmp_path/'live.json')],check=True,capture_output=True,env=env)
    epochs=json.loads(out.read_text())['epochs']
    assert [e['aoi']['duration_s'] for e in epochs]==[1.,2.]


def _persistent(tmp_path,*extra,config='config/hospital_v2_selected.json'):
    import json
    from hospital_ns3.persistent_hospital import main
    out=tmp_path/'run.json'
    main(['--config',str(ROOT/config),'--output',str(out),'--duration','3','--control-interval','1',*extra])
    return json.loads(out.read_text()),out


@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
def test_persistent_hospital_concurrent_barrier_energy_and_state(tmp_path):
    """Concurrent channel groups tick together; ledger conserves energy; MAC state is not rebuilt."""
    import json
    result,out=_persistent(tmp_path,'--seed','31')
    assert result['channel_groups']==3 and result['controller_ticks_per_group']==[3,3,3]
    assert result['ticks']==3 and len(result['per_patient'])==110
    assert abs(result['energy']['residual_j'])<1e-9 and result['energy']['unserved_j']==0.
    # Ticks do not rebuild association state: a per-tick rebuild would give >= 3 x 110
    # association events. ns-3 itself may disassociate a sensor after missed beacons.
    assert 110<=result['assoc_events']<2*110 and result['deassoc_events']<=result['assoc_events']-100
    assert all(p['sinr_samples']>0 for p in result['per_patient'])
    rows=[json.loads(line) for line in Path(result['tick_trace']).read_text().splitlines()]
    assert [round(r['time_s'],6) for r in rows]==[1.,2.,3.]
    assert result['mean_tx_power_ratio']<1.  # receiver-aware TPC lowered sensor power
    assert result['pdr']>.99
    live=json.loads((tmp_path/'run-live.json').read_text())
    assert len(live['control_action']['charging_fraction'])==11
    assert live['control_action']['charging_model'].startswith('Python RF propagation')


def test_receiver_aware_tpc_respects_rssi_floor_and_recovers():
    """The simulator TPC rule alone drives RSSI below ns-3's -82 dBm preamble floor."""
    from types import SimpleNamespace
    from hospital_ns3.persistent_hospital import HospitalController, COUNTERS
    settings=HospitalSettings.load(ROOT/'config/dynamic-test/one-ward-two-beds.json')
    sim=settings.simulation(3); pid=next(iter(sim.patients))
    def controller(rule):
        args=SimpleNamespace(interval=.25,propagation='reflected',charger='on',initial_battery_j=None,tpc=True,
                             tpc_rule=rule,rssi_floor_dbm=-82.,rssi_margin_db=3.,control_interval=1.)
        return HospitalController(args,settings,sim)
    delta={k:0. for k in COUNTERS}
    delta.update(sinr_samples=10.,sinr_sum_linear=10*50.,rx_signal_dbm_sum=10*-75.,data_mpdu_tx=10.)
    python_rule=controller('python-sinr-only'); aware=controller('receiver-aware')
    p_dbm=python_rule.tpc(pid,delta); a_dbm=aware.tpc(pid,delta)
    assert -75.+(p_dbm-python_rule.nominal)<-81.9          # simulator rule alone: at/below the floor
    assert -75.+(a_dbm-aware.nominal)>=-79.-1e-9           # receiver-aware: floor + 3 dB margin kept
    aware.power[pid]=a_dbm
    silent={k:0. for k in COUNTERS}; silent['data_mpdu_tx']=5.
    assert aware.tpc(pid,silent)==pytest.approx(aware.nominal)  # attempts but no decode -> nominal


@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
def test_sensor_power_action_leaves_access_points_at_configured_power(tmp_path):
    """D13: a global sensor power action used to retune every radio, access points included."""
    from hospital_ns3.ns3_adapter import run_channel_plan
    settings=HospitalSettings.load(ROOT/'config/dynamic-test/one-ward-two-beds.json')
    result=run_channel_plan('ap-power',1,'reflected',-1,'pi4',8155,2.,.25,False,BINARY,settings,
                            control_callback=lambda state,channel:{'tx_power_dbm':5.},control_interval=.5)
    channel=result['per_channel'][0]
    nominal=10*__import__('math').log10(settings.radio.sensor_power_w/1e-3)
    assert all(abs(p-nominal)<1e-6 for p in channel['ap_tx_power_dbm'])
    ratio=[x['tx_power_ratio_sum']/x['data_mpdu_tx'] for x in channel['per_station_radio'] if x['data_mpdu_tx']]
    assert ratio and max(ratio)<1.  # sensors did transmit below nominal after the action


@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
def test_energy_causality_gates_sensors_before_cold_start(tmp_path):
    """Energy causality: no sensor ever spends energy it does not hold (unserved = 0, battery >= 0)."""
    result,_=_persistent(tmp_path,'--seed','32','--initial-battery-j','.02','--tpc','off','--charger','off')
    assert result['energy']['unserved_j']==0. and result['energy']['battery_min_ever_j']>=0.
    assert abs(result['energy']['residual_j'])<1e-9
    assert result['generated']<110*3/.25  # some sensors were gated off before exhausting their battery


def test_replay_animation_view_rows_without_ward_do_not_break_the_feed(tmp_path):
    """D16: the 'animation' view trims patient rows (no ward); replay overlay raised KeyError."""
    from hospital_ns3.website_replay import Tape
    settings=HospitalSettings.load(ROOT/'config/hospital_v2_selected.json'); sim=settings.simulation(1603)
    event_dir=tmp_path/'events';event_dir.mkdir()
    with (event_dir/'fixture.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=('event','ward','bed_position','patient_id','sequence','generation_s','server_receive_s'))
        writer.writeheader()
        writer.writerow(dict(event='generated',ward=1,bed_position=0,patient_id=1,sequence=1,generation_s=4.5,server_receive_s=''))
        writer.writerow(dict(event='received',ward=1,bed_position=0,patient_id=1,sequence=1,generation_s=4.5,server_receive_s=4.6))
    tape=Tape(event_dir,ROOT/'config/hospital_v2_selected.json',8.)
    tape.setup(sim); sim.time_s=4.
    snapshot=sim.snapshot()
    snapshot['patients']=[{k:row[k] for k in ('id','ap','priority','rf_w','dc_w') if k in row} for row in snapshot['patients']]
    payload=tape.advance(sim,{'telemetry':snapshot,'events':[]},'animation')
    metrics=payload['telemetry']['metrics']
    assert len(metrics['ward_mean_aoi_s'])==11 and payload['events']
    full=tape.advance(sim,{'telemetry':sim.snapshot(),'events':[]},'full')['telemetry']['metrics']
    assert metrics['weighted_aoi_s']==pytest.approx(full['weighted_aoi_s'])  # same weights in both views


@pytest.mark.skipif(not BINARY.is_file(),reason='ns-3 executable not built')
def test_persistent_ns3_children_stop_when_controller_is_killed(tmp_path):
    """D15: ns-3 children used to keep simulating, uncontrolled, after their controller died."""
    import os, signal, subprocess, time
    env={**os.environ,'PYTHONPATH':f"{ROOT/'src'}:{PROJECT}"}
    runner=subprocess.Popen([sys.executable,'-m','hospital_ns3.persistent_hospital','--seed','41','--duration','120',
                             '--control-interval','1','--output',str(tmp_path/'run.json')],env=env,
                            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    children=[]
    for _ in range(100):
        children=[int(p) for t in os.listdir(f'/proc/{runner.pid}/task')
                  for p in Path(f'/proc/{runner.pid}/task/{t}/children').read_text().split()]
        if len(children)==3: break
        time.sleep(.1)
    assert len(children)==3
    runner.send_signal(signal.SIGKILL); runner.wait()
    deadline=time.monotonic()+5
    while time.monotonic()<deadline and any(Path(f'/proc/{c}').exists() and 'Z' not in Path(f'/proc/{c}/stat').read_text().split()[2] for c in children):
        time.sleep(.1)
    assert not any(Path(f'/proc/{c}').exists() and 'Z' not in Path(f'/proc/{c}/stat').read_text().split()[2] for c in children)
