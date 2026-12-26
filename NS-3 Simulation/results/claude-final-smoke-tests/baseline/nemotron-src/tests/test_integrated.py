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
