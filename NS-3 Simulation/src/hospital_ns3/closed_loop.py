"""Epoch-synchronous ns-3/Python controller experiment.

Each epoch is a real ns-3 packet run. Actual generated/received timestamps and
MAC failure counters inform the next controller action. ns-3 is recreated at
each control boundary; this intentionally exposes that MAC queues/association
state do not persist across epochs.
"""
from __future__ import annotations
import argparse, csv, json, math, sys, time
from dataclasses import replace
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[2]; PROJECT=ROOT.parent
sys.path.insert(0,str(PROJECT))
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.radio import WardRadio
from wardrl.hospital.sim import PRIORITIES
from .ns3_adapter import run_channel_plan
from .replay import StreamingAoI
from .runner import atomic_json


def load_checkpoint(path):
    import torch
    import numpy as np
    from wardrl.hospital.learning import HierarchicalPolicy
    torch.set_num_threads(6)
    # These locally generated checkpoints include NumPy scalar/dtype values in
    # their metrics. Retain PyTorch's restricted unpickler and narrowly allow
    # those metadata types; never silently fall back to unrestricted pickle.
    allowed=[np.core.multiarray.scalar,np.dtype]
    for name in ('Int64DType','Float64DType'):
        cls=getattr(getattr(np,'dtypes',None),name,None)
        if cls is not None:allowed.append(cls)
    with torch.serialization.safe_globals(allowed):
        state=torch.load(path,map_location='cpu',weights_only=True)
    config=state.get('config',{})
    model=HierarchicalPolicy(config.get('packet_options',0),config.get('joint_control',False))
    model.load_state_dict(state['model']);model.eval()
    # Same rule as training, benchmark.py, final_evaluation.py and runner.py:
    # these experiments were trained and evaluated with the geometry code prior.
    model.geometry_prior_enabled=config.get('experiment') in {'guided','freshness','curriculum'}
    model.compatible_actions=bool(config.get('ns3_compatible_actions',False))
    return model


def observation(settings, sim, metrics, batteries, code_by_ward, association_mode, patient_ap=None, charging_fraction=None,
                energy_rows=None, geometry=False):
    """Encode actual ns-3 age/PDR/goodput with modeled RF/channel features.

    Feature order and scaling follow ``wardrl.hospital.learning.observe``. RF power
    and stored energy come from this epoch's modeled ledger (``energy_rows``);
    stored energy is rescaled from the epoch to one simulator step so its scale
    matches training. The access-point feature uses the AP identifier, as in
    training. When ``geometry`` is true the training geometry prior is attached.
    """
    import torch
    from wardrl.hospital.learning import MAX_CODES
    rows_by_ward={w.id:[] for w in sim.topology.wards}
    per={int(x['station']):x for x in metrics.get('per_station',[])}
    ledger={int(x['patient_id']):x for x in (energy_rows or [])}
    epoch_s=float(metrics.get('epoch_duration_s') or 0.)
    step_scale=settings.network.interval_s/epoch_s if epoch_s>0 else 0.
    patient_map=sim.patients
    ward_for={bed.id:ward for ward in sim.topology.wards for bed in ward.beds}
    for patient_id,p in patient_map.items():
        ward=ward_for.get(patient_id)
        if ward is None: continue
        wid=ward.id
        stat=per.get(patient_id,{}); radio=sim.radios[wid]
        code=code_by_ward.get(wid,0); local=next(i for i,b in enumerate(ward.beds) if b.id==patient_id)
        gains=np.abs(radio.communication(code))**2
        ap_ids=list(ward.access_points);attached=(patient_ap or {}).get(patient_id)
        ap_index=ap_ids.index(attached) if attached in ap_ids else None
        # Training uses the gain to the associated AP, not the best alternative.
        gain=float(gains[local,ap_index]) if ap_index is not None else 0.
        priority=int(p.priority)
        age=float(stat.get('age_s',stat.get('mean_aoi_s',0.)))
        offered=int(stat.get('generated',0));got=int(stat.get('received',0))
        queue=float(stat.get('mac_queue_packets',max(offered-got,0)))
        # Training uses (AP identifier or 0) / AP count; AP identifiers start at 1.
        ap_feature=(attached/max(1,len(ap_ids))) if attached in ap_ids else 0.
        energy=ledger.get(patient_id,{})
        rf_w=float(energy.get('rf_received_w',0.));stored_step_j=float(energy.get('energy_stored_j',0.))*step_scale
        row=[priority/2,min(age/max(settings.network.deadlines_s[priority],1e-6),5)/5,
             settings.network.deadlines_s[priority]/max(settings.network.deadlines_s),
             min(queue,settings.network.queue_limit)/settings.network.queue_limit,
             batteries.get(patient_id,settings.network.initial_battery_j)/settings.network.battery_capacity_j,
             math.log1p(rf_w*1e8)/10,math.log1p(stored_step_j*1e8)/10,
             math.log1p(max(0.,float(stat.get('mean_rx_sinr_linear') or 0.)))/20,
             math.log1p(gain*1e12)/20,1-got/max(1,offered),
             float(stat.get('goodput_bps',0))/max(settings.network.ap_rate_bps,1),ap_feature]
        rows_by_ward[wid].append((patient_id,row))
    priors={}
    if geometry:
        from wardrl.hospital.learning import observe as training_observe
        priors={item[0]:item[6] for item in training_observe(sim,sim.snapshot(),True)}
    result=[]
    for ward in sim.topology.wards:
        rows=rows_by_ward[ward.id];n=len(ward.beds);a=len(ward.access_points)
        features=torch.tensor([r for _,r in rows],dtype=torch.float32).reshape(-1,12)
        charge=(charging_fraction.get(ward.id,.6) if isinstance(charging_fraction,dict) else (charging_fraction or .6))
        wf=torch.tensor([math.log1p(n)/5,math.log1p(a)/5,math.log1p(len(sim.topology.wards))/5,
                         1.,code_by_ward.get(ward.id,0)/max(1,MAX_CODES-1),charge],dtype=torch.float32)
        result.append((ward.id,tuple(pid for pid,_ in rows),features,wf,len(sim.radios[ward.id].codebook),a,priors.get(ward.id)))
    return result


def heuristic_action(summary, previous, base_interval, current_interval, code, assoc):
    pdr=float(summary.get('pdr',0.));age=float(summary.get('priority_weighted_mean_aoi_s',1e9))
    # A transparent demand controller: shrink sample interval when packet loss
    # or actual replay age is high; relax only after both remain in range.
    if pdr < .99:
        interval=min(base_interval*2.,current_interval*1.25)  # load backoff on observed loss
    elif age > .4:
        interval=max(.05,current_interval*.8)  # freshness action only when reliability is acceptable
    elif pdr > .999 and age < .25:
        interval=max(.05,current_interval*.95) if current_interval < base_interval else base_interval
    else: interval=current_interval
    next_code=code
    objective='meanlog' if pdr < .99 else 'minimax'
    if age>.4: next_code=-1  # recompute geometry-targeted code next epoch
    next_assoc='sticky' if pdr>=.99 else 'sinr'
    return {'sampling_interval_s':interval,'sampling_intervals_s':{},'ris_code':next_code,'ris_objective':objective,
            'association_mode':next_assoc,'association_modes':{},'ris_codes':{},'charging_fraction':.6,'charging_fractions':{},
            'controller_source':'ns-3 telemetry heuristic'}


def energy_epoch(settings, sim, events, summary, code_by_ward, charging_fraction, battery):
    """One-count ledger: actual packet events drive variable costs, RF lookup drives harvest."""
    from collections import Counter
    net=settings.network;dt=summary['epoch_duration_s']
    baseline_dbm=10*math.log10(max(settings.radio.sensor_power_w,1e-30)/1e-3)
    if isinstance(events,dict):
        # Continuous runner passes streaming per-patient counters, avoiding a
        # second in-memory copy of every packet in long simulations.
        generated=Counter({int(k):int(v) for k,v in events['generated_packets'].items()})
        received=Counter({int(k):int(v) for k,v in events['received_packets'].items()})
        tx_energy=Counter({int(k):float(v) for k,v in events['tx_energy_j'].items()})
    else:
        generated=Counter(int(e['station']) for e in events if e['event']=='generated')
        received=Counter(int(e['station']) for e in events if e['event']=='received')
        tx_energy=Counter()
        for event in events:
            if event['event']!='generated': continue
            power=float(event.get('tx_power_dbm') if event.get('tx_power_dbm') not in (None,'') else baseline_dbm)
            tx_energy[int(event['station'])] += net.transmit_j*10**((power-baseline_dbm)/10.)
    attempts=int(summary.get('mac_failed_data_attempts',0));total=max(1,sum(generated.values()))
    failure_share={pid:attempts*generated.get(pid,0)/total for pid in battery}
    rows=[];total_spent=total_stored=0.
    for ward in sim.topology.wards:
        radio=sim.radios[ward.id];code=code_by_ward.get(ward.id,0)
        for idx,bed in enumerate(ward.beds):
            pid=bed.id
            if pid not in battery: battery[pid]=net.initial_battery_j
            count=generated.get(pid,0);rx=received.get(pid,0)
            # Values are the configured sensor-model costs. Failed MAC attempts
            # are allocated proportionally because ns-3 currently exports only
            # an aggregate per-epoch retry count, not per-station attempt IDs.
            spend=(net.sleep_w*dt + count*(net.sample_j+net.processing_j+
                   net.active_w*net.sample_active_s+net.active_w*net.tx_active_extra_s)+
                   tx_energy.get(pid,0.)+
                   rx*net.reception_j+failure_share.get(pid,0.)*net.retransmission_j+net.leakage_w*dt)
            rf_w=(settings.radio.max_charging_w*10**(settings.radio.charger_gain_db/10)*radio.energy_gain[code,idx]
                  if code < radio.energy_gain.shape[0] else 0.)
            dc_w=float(sim.rectenna.dc_power_w(rf_w))
            duty=(charging_fraction.get(ward.id,.6) if isinstance(charging_fraction,dict) else charging_fraction)
            stored=dc_w*dt*duty*net.pmu_efficiency*net.charge_efficiency
            before=battery[pid];raw=before+stored-spend
            after=min(net.battery_capacity_j,max(0.,raw));clipped=max(0.,raw-net.battery_capacity_j)
            unmet=max(0.,spend-before-stored)
            battery[pid]=after;total_spent+=spend;total_stored+=stored
            rows.append({'patient_id':pid,'generated_packets':count,'received_packets':rx,
                         'energy_spent_j':spend,'rf_received_w':rf_w,'dc_power_w':dc_w,
                         'radio_tx_energy_j':tx_energy.get(pid,0.),
                         'energy_stored_j':stored,'battery_before_j':before,'battery_after_j':after,
                         'capacity_clipped_j':clipped,'energy_unserved_j':unmet})
    return {'duration_s':dt,'sensor_energy_spent_j':total_spent,'battery_energy_stored_j':total_stored,
            'net_energy_j':total_stored-total_spent,'energy_unserved_j':sum(x['energy_unserved_j'] for x in rows),
            'conservation_residual_j':sum(x['battery_after_j']-x['battery_before_j'] for x in rows)-
                 (total_stored-total_spent-sum(x['capacity_clipped_j'] for x in rows)+sum(x['energy_unserved_j'] for x in rows)),
            'per_patient':rows}


def run(args):
    settings=HospitalSettings.load(args.config);base_interval=args.interval
    current_interval=args.interval;code=args.ris_code;association='balanced';charging=.6;objective=args.ris_objective
    sampling_by_ward={};charging_by_ward={}
    model=load_checkpoint(args.checkpoint) if args.controller=='mahdrl' else None
    battery={pid:settings.network.initial_battery_j for pid in settings.simulation(args.seed).patients}
    epoch_rows=[];previous_ap={};elapsed=0.;summary={};codes={}
    stream_metrics=StreamingAoI(battery)
    live_path=args.live_telemetry
    args.output.parent.mkdir(parents=True,exist_ok=True)
    previous_patient_ids=set(battery);previous_mode=None
    for epoch in range(args.epochs):
        # A config sequence models topology changes at an epoch boundary. The
        # dynamic mode preserves battery by stable patient ID; static mode rejects changes.
        config_path=args.config_sequence[min(epoch,len(args.config_sequence)-1)] if args.config_sequence else args.config
        settings=HospitalSettings.load(config_path);sim=settings.simulation(args.seed)
        current_patient_ids=set(sim.patients)
        current_mode=getattr(settings.topology,'mode','dynamic')
        if epoch and (current_mode=='static' or previous_mode=='static') and current_patient_ids!=previous_patient_ids:
            raise ValueError('static infrastructure rejects patient topology changes between epochs')
        active_ids=set(sim.patients);battery={p:min(settings.network.battery_capacity_j,battery.get(p,settings.network.initial_battery_j)) for p in active_ids}
        # Key the trace folder by the output file, not controller+seed: two runs with the
        # same controller and seed in one folder (e.g. different epoch lengths) otherwise
        # overwrote each other's CSV files, leaving the first JSON pointing at foreign
        # evidence. For heuristic-seed2701.json this is the historical folder name.
        event_dir=args.output.parent/'closed-loop-events'/args.output.stem/f'epoch-{epoch:04d}';event_dir.mkdir(parents=True,exist_ok=True)
        payload=run_channel_plan('closed-loop',args.channels,args.propagation,code,args.profile,
             args.seed+epoch,args.epoch_s,current_interval,False,args.binary,settings,
             objective=objective,packet_event_dir=event_dir,
             association_mode=association,previous_association=previous_ap,
             inactive_patients={pid for pid,value in battery.items() if value < settings.network.cold_start_j},
             sampling_intervals=sampling_by_ward)
        codes={int(k):int(v) for k,v in payload['selected_codes'].items()}
        # Convert epoch-local ns-3 timestamps to one monotonic experiment clock.
        epoch_events=[]
        # Read only the CSV files this epoch's ns-3 runs wrote. A directory glob also
        # picked up files left by an earlier run with another RIS code or channel
        # count in the same output folder, merging stale receptions into PDR/AoI and
        # charging their packet energy twice.
        paths=[Path(item['packet_events_csv']) for item in payload['per_channel'] if item.get('packet_events_csv')]
        for path in paths:
            with path.open(newline='',encoding='utf-8') as stream:
                for row in csv.DictReader(stream):
                    if row['event'] not in ('generated','received'):continue
                    pid=int(row['patient_id']);gen=max(0.,float(row['generation_s'])-1.)+elapsed
                    rx=row.get('server_receive_s')
                    rx_t=max(0.,float(rx)-1.)+elapsed if rx else None
                    seq=int(row['sequence'])+epoch*100000
                    epoch_events.append({'event':row['event'],'station':pid,'sequence':seq,'generation_s':gen,
                         'server_receive_s':rx_t,'ward':int(row['ward']),'patient_id':pid})
                    if row.get('tx_power_dbm') not in (None,''):
                        epoch_events[-1]['tx_power_dbm']=float(row['tx_power_dbm'])
        epoch_events.sort(key=lambda e:(float(e['server_receive_s']) if e['event']=='received' else float(e['generation_s']),
                                         int(e['station']),int(e['sequence'])))
        # Historical clock (default): epochs advance by --epoch-s and a reception in
        # an epoch's 250 ms drain counts toward the next horizon, exactly as the
        # recorded closed-loop results. 'drain-inclusive' (opt-in) also advances the
        # clock by the drain, which adds 0.25 s per epoch with no new samples.
        drain=.25 if getattr(args,'epoch_clock','historical')=='drain-inclusive' else 0.
        elapsed+=args.epoch_s+drain
        priority_map={pid:PRIORITIES[p.priority] for pid,p in sim.patients.items()}
        priority_values={'normal':1.,'moderate':5.,'critical':10.}
        stream_metrics.weights=priority_values
        age=stream_metrics.update(epoch_events,elapsed,priorities=priority_map,expected_stations=active_ids)
        age['epoch_duration_s']=args.epoch_s+drain
        # aggregate actual radio counters from ns-3 channel subruns
        age['mac_failed_data_attempts']=payload['mac_failed_data_attempts']
        age['mean_rx_sinr_linear']=payload.get('mean_rx_sinr_linear')
        age['rx_sinr_samples']=payload.get('rx_sinr_samples',0)
        sinr_by_patient={int(x['patient_id']):x for channel in payload.get('per_channel',[])
                         for x in channel.get('per_patient_sinr',[])}
        for patient in age['per_station']:
            sinr=sinr_by_patient.get(int(patient['station']),{})
            patient['mean_rx_sinr_linear']=sinr.get('mean_linear')
            patient['rx_sinr_samples']=sinr.get('samples',0)
        energy=energy_epoch(settings,sim,epoch_events,age,codes,charging_by_ward or charging,battery)
        row={'epoch':epoch,'simulation_time_s':elapsed,'seed':args.seed+epoch,'controller':args.controller,
             'config':str(Path(config_path).resolve()),'topology_beds':len(current_patient_ids),
             'ns3':payload,'aoi':age,'energy':{k:v for k,v in energy.items() if k!='per_patient'},
             'control_applied_next_epoch':None}
        # Choose next actions from actual packet-event metrics. MAHDRL weights
        # map the observed ns-3 state into the project's shared 12-feature actor.
        if model is not None:
            import torch
            from wardrl.hospital.radio import MAX_CODES
            obs=observation(settings,sim,age,battery,codes,association,previous_ap,charging_by_ward or charging,
                            energy_rows=energy['per_patient'],geometry=getattr(model,'geometry_prior_enabled',False))
            with torch.no_grad():actions=model.decision(obs,greedy=True)[0]
            next_sampling={int(wid):float(np.clip(base_interval*action.sampling_scale,.05,base_interval*1.6)) for wid,action in actions.items()}
            next_codes={int(wid):int(action.code) for wid,action in actions.items()}
            next_association={int(wid):str(action.association_mode or 'balanced') for wid,action in actions.items()}
            next_charging={int(wid):float(action.charging_fraction) for wid,action in actions.items()}
            next_action={'sampling_intervals_s':next_sampling,'ris_codes':next_codes,
                         'association_modes':next_association,'charging_fractions':next_charging,
                         'controller_source':'MAHDRL greedy action from mapped actual ns-3 telemetry',
                         'geometry_prior':bool(getattr(model,'geometry_prior_enabled',False)),
                         'observation_mapping':'training-aligned: AP identifier, modeled RF power and per-step stored energy from the epoch ledger'}
        elif args.controller=='heuristic':
            next_action=heuristic_action(age,summary,base_interval,current_interval,code,association)
        else:
            next_action={'sampling_interval_s':base_interval,'sampling_intervals_s':sampling_by_ward,'ris_code':code,'ris_codes':code if isinstance(code,dict) else {},'association_mode':association,'association_modes':association if isinstance(association,dict) else {},'ris_objective':objective,
                         'charging_fraction':charging,'charging_fractions':charging_by_ward,'controller_source':'fixed baseline'}
        row['control_applied_next_epoch']=next_action
        row['battery_after_j']={str(pid):float(value) for pid,value in battery.items()}
        current_interval=float(next_action.get('sampling_interval_s',base_interval))
        sampling_by_ward={int(k):float(v) for k,v in next_action.get('sampling_intervals_s',{}).items()}
        code=next_action.get('ris_codes') or next_action.get('ris_code',code)
        if isinstance(code,dict):code={int(k):int(v) for k,v in code.items()}
        association=next_action.get('association_modes') or next_action.get('association_mode',association)
        if isinstance(association,dict):association={int(k):str(v) for k,v in association.items()}
        charging_by_ward={int(k):float(v) for k,v in next_action.get('charging_fractions',{}).items()}
        charging=float(next_action.get('charging_fraction',charging));objective=str(next_action.get('ris_objective',objective))
        previous_ap={int(k):int(v) for k,v in payload['patient_ap_association'].items()}
        summary=age
        epoch_rows.append(row);previous_patient_ids=current_patient_ids;previous_mode=current_mode
        live={'mode':'ns3-epoch-closed-loop','controller':args.controller,'epoch':epoch,
              'time_s':elapsed,'stations':age['stations'],'generated':age['generated'],'received':age['received'],
              'pdr':age['pdr'],'mean_aoi_s':age['mean_server_aoi_s'],
              'priority_weighted_aoi_s':age['priority_weighted_mean_aoi_s'],
              'maximum_aoi_s':age['maximum_instantaneous_aoi_s'],'mean_delay_s':age['mean_delay_s'],
              'goodput_bps':age['goodput_bps'],'mean_rx_sinr_linear':payload.get('mean_rx_sinr_linear'),
              'rx_sinr_samples':payload.get('rx_sinr_samples',0),'mac_failed_data_attempts':payload['mac_failed_data_attempts'],
              'mac_final_data_failures':payload['mac_final_data_failures'],'energy':{k:v for k,v in energy.items() if k!='per_patient'},
              'battery_metrics':energy['per_patient'],
              'events':[{'time_s':e['server_receive_s'],'ward':e['ward'],'bed':e['patient_id'],
                         'kind':'packet','delivered':True,'generation_s':e['generation_s'],
                         'evidence':'live ns-3 packet event','sequence':e['sequence']}
                        for e in epoch_events if e['event']=='received'][-500:],
              'patient_metrics':[{'id':int(x['station']),'priority':x['priority'],
                         'mean_aoi_s':x['mean_aoi_s'],'peak_aoi_s':x['peak_aoi_s'],
                         'pdr':x['pdr'],'offered':x['generated'],'received':x['received'],
                         'goodput_bps':x['goodput_bps']} for x in age.get('per_station',[])],
              'energy_source':'ngspice-calibrated Python RF/PMU ledger; ns-3 packet counts drive variable sensor costs',
              'controller_observation_source':'actual ns-3 packet event replay','control_next_epoch':next_action,
              'state_reset_boundary':'ns-3 Wi-Fi/MAC state resets at epoch boundary'}
        atomic_json(live_path,live)
        atomic_json(args.output,{'mode':'ns3-epoch-closed-loop','controller':args.controller,
                                 'epochs':epoch_rows,'latest':live,'battery_j':battery,
                                 'evidence_boundary':'packet activity from ns-3; RF/circuit energy is Python model; no hardware'})
        print(json.dumps({'epoch':epoch,'pdr':age['pdr'],'weighted_aoi_s':age['priority_weighted_mean_aoi_s'],
                         'mean_aoi_s':age['mean_server_aoi_s'],'energy_net_j':energy['net_energy_j'],
                         'sampling_interval_s':current_interval,'ris_code':code,'association':association}),flush=True)
    return args.output


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config',type=Path,default=ROOT/'config/hospital_v2_selected.json')
    ap.add_argument('--config-sequence',type=Path,nargs='*',default=None,help='Topology/config path per epoch for dynamic infrastructure validation')
    ap.add_argument('--output',type=Path,default=ROOT/'results/closed-loop/latest.json')
    ap.add_argument('--live-telemetry',type=Path,default=ROOT/'results/closed-loop/live-telemetry.json')
    ap.add_argument('--binary',type=Path,default=ROOT/'build/hospital-ns3')
    ap.add_argument('--controller',choices=('heuristic','mahdrl','fixed'),default='heuristic')
    ap.add_argument('--checkpoint',type=Path);ap.add_argument('--seed',type=int,default=1603)
    ap.add_argument('--epochs',type=int,default=3);ap.add_argument('--epoch-s',type=float,default=2.)
    ap.add_argument('--interval',type=float,default=.25);ap.add_argument('--channels',type=int,default=3)
    ap.add_argument('--propagation',choices=('direct','blocked','reflected','combined'),default='reflected')
    ap.add_argument('--ris-code',type=int,default=-1);ap.add_argument('--ris-objective',default='minimax')
    ap.add_argument('--profile',choices=('pi4','wifi6'),default='pi4')
    ap.add_argument('--epoch-clock',choices=('historical','drain-inclusive'),default='historical',
                    help='historical reproduces recorded results; drain-inclusive adds each 0.25 s ns-3 drain to the clock')
    args=ap.parse_args()
    if args.controller=='mahdrl' and not args.checkpoint:ap.error('--checkpoint required for mahdrl controller')
    if args.epoch_s<=0 or args.epochs<1 or args.interval<=0:ap.error('duration, epochs and interval must be positive')
    if args.checkpoint is not None and not args.checkpoint.is_file():ap.error(f'checkpoint not found: {args.checkpoint}')
    if not args.binary.is_file():ap.error('Build ns-3 first with scripts/build_ns3.sh')
    try:result=run(args)
    except ValueError as error:ap.exit(1,f'{ap.prog}: error: {error}\n')
    except KeyboardInterrupt:
        # Results are rewritten atomically after every epoch, so the file holds the completed epochs.
        ap.exit(130,f'{ap.prog}: interrupted; completed epochs remain in {args.output}\n')
    print(f'closed-loop results written to {result}')
if __name__=='__main__':main()
