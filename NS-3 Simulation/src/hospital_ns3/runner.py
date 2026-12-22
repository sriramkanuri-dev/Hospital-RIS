"""CLI for Python, ns-3, and event-replay modes; results remain in this folder."""
from __future__ import annotations
import argparse,csv,json,math,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
PROJECT=ROOT.parent
sys.path.insert(0,str(PROJECT))
from wardrl.hospital.settings import HospitalSettings
from .ns3_adapter import run_channel_plan
from wardrl.hospital.sim import POLICIES, PRIORITIES, WardAction
from .replay import load_events,summarize


def atomic_json(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n',encoding='utf-8');tmp.replace(path)


def python_run(config,seed,duration,controller,checkpoint=None,settings_override=None,interval_override=None,events_path=None):
    settings=settings_override or HospitalSettings.load(config)
    if interval_override is not None and settings_override is None:
        from dataclasses import replace
        network=replace(settings.network,interval_s=interval_override,packet_bits=1024,
            sampling_intervals_s=(interval_override,)*3,adaptive_sampling=False,adaptive_backpressure=False,
            adaptive_stale_replacement=False,priority_change_probability=0.,event_driven_packets=True,
            reuse_channels=3,initial_battery_j=settings.network.battery_capacity_j)
        settings=replace(settings,network=network)
    sim=settings.simulation(seed)
    model=None
    if controller.startswith('mahdrl'):
        if checkpoint is None: raise ValueError('MAHDRL controller requires --checkpoint')
        import torch
        from wardrl.hospital.learning import HierarchicalPolicy,observe
        torch.set_num_threads(6)
        state=torch.load(checkpoint,map_location='cpu',weights_only=True)
        model=HierarchicalPolicy(state['config'].get('packet_options',0),state['config'].get('joint_control',False));model.load_state_dict(state['model'])
        model.geometry_prior_enabled=state['config'].get('experiment') in {'guided','freshness','curriculum'};model.eval()
        model.compatible_actions=bool(state['config'].get('ns3_compatible_actions',False))
    steps=math.ceil(duration/settings.network.interval_s); rows=[];events=[];seen=set();net_energy=0.;sinr_values=[];goodput_values=[];rf_values=[];dc_values=[]
    for _ in range(steps):
        actions={}
        if model is not None:
            import torch
            with torch.no_grad(): actions=model.decision(observe(sim,sim.snapshot(),getattr(model,'geometry_prior_enabled',False)),greedy=True)[0]
        elif controller=='geometry':
            from dataclasses import replace
            for wid,radio in sim.radios.items(): actions[wid]=replace(WardAction(),code=radio.coverage_code())
        if controller=='mahdrl_geometry':
            from dataclasses import replace
            for wid,radio in sim.radios.items(): actions[wid]=replace(actions.get(wid,WardAction()),code=radio.coverage_code())
        policy=controller if controller in POLICIES else 'fair'
        result=sim.step(policy=policy,actions=actions)
        rows.append(result['metrics'])
        for event in sim.events:
            token=json.dumps(event,sort_keys=True)
            if token not in seen: seen.add(token);events.append(dict(event))
        net_energy+=sum(p.get('battery_net_j',0.) for p in result['patients'])
        for patient in result['patients']:
            for key,store in (('sinr',sinr_values),('goodput_bps',goodput_values),('rf_w',rf_values),('dc_w',dc_values)):
                if patient.get(key) is not None: store.append(float(patient[key]))
    snap=sim.snapshot();patients=snap['patients']; flat=[x for x in patients]
    def mean(k):
        xs=[float(x[k]) for x in flat if x.get(k) is not None]
        return sum(xs)/len(xs) if xs else None
    # Write the trace where the caller asks. The historical default location is kept
    # for library callers, but the CLI always derives a run-specific path from --output
    # so a new run cannot overwrite recorded evidence such as python-events-seed1603.jsonl.
    events_path=Path(events_path) if events_path is not None else ROOT/'results'/f'python-events-seed{seed}.jsonl'
    events_path.parent.mkdir(parents=True,exist_ok=True)
    with events_path.open('w',encoding='utf-8') as f:
        for item in events: f.write(json.dumps(item,allow_nan=False)+'\n')
    return {'evidence':('matched fixed-cadence Python event-timing model' if interval_override is not None else 'Python mathematical/event-timing model'),'mode':'python','controller':controller,'seed':seed,
        'config':str(Path(config).resolve()),'duration_requested_s':duration,'duration_simulated_s':sim.time_s,
        'beds':len(patients),'generated':sum(p['offered'] for p in flat),'received':sum(p['received'] for p in flat),
        'pdr':sum(p['received'] for p in flat)/max(1,sum(p['offered'] for p in flat)),
        'weighted_time_average_aoi_s':sum(x['weighted_aoi_s'] for x in rows)/max(1,len(rows)),
        'mean_patient_aoi_s':mean('aoi_s'),'worst_patient_average_aoi_s':max((p['mean_aoi_s'] for p in flat),default=None),
        'maximum_patient_peak_aoi_s':max((p['peak_aoi_s'] for p in flat),default=None),
        'mean_sinr_linear':sum(sinr_values)/len(sinr_values) if sinr_values else None,'mean_goodput_bps':sum(goodput_values)/len(goodput_values) if goodput_values else None,
        'mean_rf_received_w':sum(rf_values)/len(rf_values) if rf_values else None,'mean_dc_harvested_w':sum(dc_values)/len(dc_values) if dc_values else None,
        'net_battery_energy_j':net_energy,
        'battery_survivors':sum(p.get('battery_j',0.)>settings.network.cold_start_j for p in flat),
        'packet_events_jsonl':str(events_path.resolve()),'evidence_boundary':'modeled RF and energy; not packet-level ns-3 or hardware'}


def ns3_run(config,seed,duration,interval,propagation,channels,code,objective,profile,binary,event_dir=None):
    settings=HospitalSettings.load(config)
    event_dir=Path(event_dir) if event_dir is not None else ROOT/'results'/'packet-events';event_dir.mkdir(parents=True,exist_ok=True)
    payload=run_channel_plan('selected-config',channels,propagation,code,profile,seed,duration,interval,False,binary,settings,
        objective=objective,packet_event_dir=event_dir)
    atomic_json(event_dir/f'ns3-summary-seed{seed}.json',payload)
    payload.update({'mode':'ns3','evidence':'ns-3 3.44 packet-level simulation','config':str(Path(config).resolve(),),
        'controller_effect':'No live controller feedback: AP mapping/channel plan/RIS code are fixed before the packet run.',
        'energy_model':'Computed separately by Python mode with the same config/seed; not coupled to ns-3 packet callbacks.'})
    return payload


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=('python','ns3','replay'),required=True)
    parser.add_argument('--config',type=Path,default=ROOT/'config/hospital_v2_selected.json')
    parser.add_argument('--output',type=Path,default=ROOT/'results/latest.json')
    parser.add_argument('--seed',type=int,default=2303);parser.add_argument('--duration',type=float,default=8.)
    parser.add_argument('--interval',type=float,default=None);parser.add_argument('--drain-s',type=float,default=.25)
    parser.add_argument('--controller',choices=('fair','aoi','equal','edf','geometry','mahdrl','mahdrl_geometry'),default='fair')
    parser.add_argument('--checkpoint',type=Path)
    parser.add_argument('--propagation',choices=('direct','blocked','reflected','combined'),default='reflected')
    parser.add_argument('--channels',type=int,default=3);parser.add_argument('--ris-code',type=int,default=-1)
    parser.add_argument('--ris-objective',default='minimax');parser.add_argument('--profile',choices=('pi4','wifi6'),default='pi4')
    parser.add_argument('--binary',type=Path,default=ROOT/'build/hospital-ns3')
    parser.add_argument('--event-dir',type=Path,default=None,
        help='ns3 mode: folder for packet-event CSV files and the run summary. Default: <output stem>-packet-events beside --output')
    parser.add_argument('--events',type=Path,nargs='*');parser.add_argument('--event-time-offset-s',type=float,default=1.0)
    args=parser.parse_args();ROOT.joinpath('results').mkdir(parents=True,exist_ok=True)
    if args.controller.startswith('mahdrl') and args.mode=='python':
        if args.checkpoint is None: parser.error('--checkpoint is required for MAHDRL controllers')
        if not args.checkpoint.is_file(): parser.error(f'checkpoint not found: {args.checkpoint}')
    missing=[str(x) for x in (args.events or []) if not Path(x).is_file()]
    if args.mode=='replay' and missing: parser.error('event file(s) not found: '+', '.join(missing))
    try: run_mode(parser,args)
    except ValueError as error: parser.exit(1,f'{parser.prog}: error: {error}\n')
    except KeyboardInterrupt: parser.exit(130,f'{parser.prog}: interrupted; no result written to {args.output}\n')


def run_mode(parser,args):
    output=args.output.resolve()
    if args.mode=='python': result=python_run(args.config,args.seed,args.duration,args.controller,args.checkpoint,interval_override=args.interval,
        events_path=output.with_name(output.stem+'-events.jsonl'))
    elif args.mode=='ns3':
        if not args.binary.is_file(): parser.error(f'ns-3 binary missing; run scripts/build_ns3.sh first: {args.binary}')
        interval=args.interval if args.interval is not None else .25
        event_dir=args.event_dir if args.event_dir is not None else output.with_name(output.stem+'-packet-events')
        result=ns3_run(args.config,args.seed,args.duration,interval,args.propagation,args.channels,args.ris_code,args.ris_objective,args.profile,args.binary,event_dir)
        # Paired energy ledger is explicit, separately computed Python evidence.
        from dataclasses import replace
        base=HospitalSettings.load(args.config)
        net=replace(base.network,interval_s=interval,packet_bits=1024,sampling_intervals_s=(interval,)*3,
            adaptive_sampling=False,adaptive_backpressure=False,adaptive_stale_replacement=False,
            priority_change_probability=0.,event_driven_packets=True,reuse_channels=args.channels,
            initial_battery_j=base.network.battery_capacity_j)
        radio=replace(base.radio,direct=(args.propagation=='combined'))
        paired=replace(base,network=net,radio=radio)
        energy=python_run(args.config,args.seed,args.duration,'fair',settings_override=paired,
            events_path=output.with_name(output.stem+'-paired-python-events.jsonl'))
        result['paired_python_energy_ledger']={k:energy[k] for k in ('mean_rf_received_w','mean_dc_harvested_w','net_battery_energy_j','battery_survivors','packet_events_jsonl')}
    else:
        if not args.events: parser.error('--events must name one or more recorded CSV files')
        events=load_events(args.events)
        for row in events:
            row['generation_s']=max(0.,row['generation_s']-args.event_time_offset_s)
            if row.get('server_receive_s') is not None: row['server_receive_s']=max(0.,row['server_receive_s']-args.event_time_offset_s)
        settings=HospitalSettings.load(args.config);cohort=settings.simulation(args.seed)
        priority_map={pid:PRIORITIES[patient.priority] for pid,patient in cohort.patients.items()}
        weight_map=dict(zip(PRIORITIES,settings.network.weights))
        result=summarize(events,args.duration+args.drain_s,priorities=priority_map,weights=weight_map)
        result.update({'traffic_duration_s':args.duration,'drain_s':args.drain_s,'event_time_offset_s':args.event_time_offset_s,
                       'priority_source':'matching synthetic Python seed cohort; priority values are not ns-3 packet fields'})
        result.update({'mode':'replay','event_files':[str(Path(x).resolve()) for x in args.events]})
    atomic_json(args.output,result)
    print(json.dumps(result,indent=2,allow_nan=False))
if __name__=='__main__':main()
