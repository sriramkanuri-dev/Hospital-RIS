"""Persistent ns-3 controller-in-the-loop experiment runner.

One ns-3 simulation process is kept alive per independent reused-channel group.
A Unix-domain socket synchronizes controller decisions at simulated-time ticks;
no MAC/PHY/association queues are rebuilt within a group run.
"""
from __future__ import annotations
import argparse, csv, json, math, sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]; PROJECT=ROOT.parent
sys.path.insert(0,str(PROJECT))
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.sim import PRIORITIES
from .ns3_adapter import run_channel_plan
from .replay import StreamingAoI
from .closed_loop import energy_epoch
from .runner import atomic_json


def patient_packet_caps(choices, wards):
    """Expand each ward's WardAction.max_packets to stable patient IDs."""
    return {int(bed.id): float(choices[ward.id].max_packets)
            for ward in wards for bed in ward.beds
            if ward.id in choices and choices[ward.id].max_packets is not None}


def scheduling_tid(priority, learned_weight=1.0):
    """Map external patient priority and policy weight to an 802.11e TID.

    The mapping uses IEEE 802.11e access categories: TID 0 is best effort,
    TID 4 is video and TID 6 is voice. Critical is immutable voice priority.
    Moderate can move from best effort to video, while Normal can be promoted
    from best effort to video. Neither lower class enters voice AC.
    """
    weight = float(learned_weight)
    if not math.isfinite(weight):
        weight = 1.0
    weight = min(10.0, max(0.1, weight))
    if priority == "critical":
        return 6
    if priority == "moderate":
        return 4 if weight >= 1.0 else 0
    if priority != "normal":
        raise ValueError(f"unknown patient priority: {priority}")
    return 4 if weight >= 2.5 else 0


def patient_priority_tids(choices, patients, wards):
    """Translate WardAction.patient_weights while preserving static priority floors."""
    result = {}
    for ward in wards:
        action = choices.get(ward.id)
        learned = action.patient_weights or {} if action is not None else {}
        for bed in ward.beds:
            patient = patients[bed.id]
            result[int(bed.id)] = scheduling_tid(
                ("normal", "moderate", "critical")[int(patient.priority)],
                learned.get(bed.id, 1.0),
            )
    return result


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--config',type=Path,default=ROOT/'config/hospital_v2_selected.json')
    ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--seed',type=int,default=8801)
    ap.add_argument('--duration',type=float,default=8.)
    ap.add_argument('--interval',type=float,default=.25)
    ap.add_argument('--channels',type=int,default=3)
    ap.add_argument('--control-interval',type=float,default=1.)
    ap.add_argument('--tx-power-dbm',type=float,default=None,
                    help='Initial conducted sensor power; defaults to the selected config')
    ap.add_argument('--propagation',choices=('direct','blocked','reflected','combined'),default='reflected')
    ap.add_argument('--controller',choices=('fixed','heuristic','mahdrl'),default='heuristic')
    ap.add_argument('--checkpoint',type=Path,default=None)
    args=ap.parse_args()
    settings=HospitalSettings.load(args.config); sim=settings.simulation(args.seed)
    model=None
    if args.controller=='mahdrl':
        if args.checkpoint is None: ap.error('--checkpoint is required for --controller mahdrl')
        from .closed_loop import load_checkpoint
        model=load_checkpoint(args.checkpoint)
    out=args.output.resolve(); out.parent.mkdir(parents=True,exist_ok=True)
    event_dir=out.parent/(out.stem+'-packet-events'); event_dir.mkdir(parents=True,exist_ok=True)
    initial_dbm=(10*math.log10(settings.radio.sensor_power_w/1e-3)
                 if args.tx_power_dbm is None else args.tx_power_dbm)
    state_by_channel={}; action_by_channel={}; trace_path=out.with_suffix('.controller-trace.jsonl'); trace_count=0
    trace_path.write_text('',encoding='utf-8')
    live_path=out.with_name(out.stem+'-live.json')
    from wardrl.hospital.radio import WardRadio
    ris_code_by_ward={w.id:WardRadio(w,settings.radio).coverage_code('reflected',objective='minimax')
                      for w in sim.topology.wards}
    patient_ap={bed.id:next(iter(w.access_points)) for w in sim.topology.wards for bed in w.beds}
    def controller(state, channel):
        previous=state_by_channel.get(channel,{})
        if args.controller=='fixed':
            action={'interval_s':args.interval,'tx_power_dbm':initial_dbm}
        elif args.controller=='mahdrl':
            from .closed_loop import observation
            per=[]
            for row in state.get('per_patient',[]):
                per.append({'station':int(row['patient_id']),'mean_aoi_s':float(row['age_s']),
                    'generated':int(row['generated']),'received':int(row['received']),
                    'goodput_bps':int(row['received'])*1024/max(float(state['time_s']),1e-9),
                    'pdr':int(row['received'])/max(1,int(row['generated']))})
            metrics={'per_station':per,'mean_rx_sinr_linear':float(state.get('mean_rx_sinr_linear',0.)),
                     'epoch_duration_s':max(float(state.get('time_s',0.)),1e-9)}
            batteries={pid:settings.network.initial_battery_j for pid in sim.patients}
            obs=observation(settings,sim,metrics,batteries,ris_code_by_ward,'balanced',patient_ap,.6,
                            energy_rows=[],geometry=True)
            import torch
            with torch.inference_mode():
                choices,_,_,_,_=model.decision(obs,greedy=True)
            codes={int(w):int(a.code) for w,a in choices.items()}
            intervals={int(w):float(args.interval*a.sampling_scale) for w,a in choices.items()}
            # WardAction.max_packets is a per-patient application admission cap
            # for one controller interval. Expand it to stable patient IDs;
            # the adapter then maps IDs to group-local ns-3 station indices.
            packet_caps=patient_packet_caps(choices,sim.topology.wards)
            priority_tids=patient_priority_tids(choices,sim.patients,sim.topology.wards)
            action={'sampling_intervals_s':intervals,'ris_codes':codes,
                    'patient_packet_caps':packet_caps,
                    'patient_priority_tids':priority_tids,
                    'tx_power_dbm':initial_dbm,
                    'action_provenance':'greedy trained MAHDRL; live ns-3 state observation'}
            ris_code_by_ward.update(codes)
        else:
            cadence=float(previous.get('interval_s',args.interval))
            tx=float(previous.get('tx_power_dbm',initial_dbm))
            # Back off only after observed packet loss; recover cadence after two
            # clean controller ticks. No benchmark workload is modified silently:
            # all selected cadence/power changes are persisted below.
            delta=int(state.get('generated_delta',0)); pdr=float(state.get('pdr',0.))
            if delta>=20 and pdr<.99:
                cadence=min(args.interval*2.,cadence*1.15)
                tx=min(20.,tx+1.)
            elif delta>=20 and pdr>.999 and float(state.get('maximum_age_s',0.))<.5:
                cadence=max(args.interval,cadence*.95)
                tx=max(10.,tx-.25)
            action={'interval_s':cadence,'tx_power_dbm':tx}
        state_by_channel[channel]=action; action_by_channel[channel]=action
        trace_row={'channel':channel,'time_s':state.get('time_s'),
            'generated_total':state.get('generated_total'),'received_total':state.get('received_total'),
            'generated_delta':state.get('generated_delta'),'pdr':state.get('pdr'),
            'maximum_age_s':state.get('maximum_age_s'),'mean_rx_sinr_linear':state.get('mean_rx_sinr_linear'),
            'mac_failed_data_attempts':state.get('mac_failed_data_attempts'),
            'mac_final_data_failures':state.get('mac_final_data_failures'),'action':action}
        with trace_path.open('a',encoding='utf-8') as stream:
            stream.write(json.dumps(trace_row,separators=(',',':'))+'\n');stream.flush()
        # Count the trace on disk without retaining all controller observations.
        nonlocal trace_count
        trace_count += 1
        live_events=[]
        for event in state.get('events',[]):
            item=dict(event)
            for key in ('generation_s','server_receive_s'):
                if item.get(key) is not None: item[key]=max(0.,float(item[key])-1.)
            live_events.append(item)
        current_patients=[{'id':int(x['patient_id']),'priority':sim.patients[int(x['patient_id'])].priority,
            'current_age_s':max(0.,float(x['age_s'])),'offered':int(x['generated']),
            'received':int(x['received']),'sinr_mean_linear':x.get('sinr_mean_linear'),
            'sinr_samples':x.get('sinr_samples',0)} for x in state.get('per_patient',[])]
        atomic_json(live_path,{'mode':'persistent-ns3-controller-in-loop','controller':args.controller,
            'time_s':max(0.,float(state.get('time_s',1.))-1.),'generated':state.get('generated_total',0),
            'received':state.get('received_total',0),'pdr':state.get('pdr',0.),
            'mean_rx_sinr_linear':state.get('mean_rx_sinr_linear'),
            'patient_metrics':current_patients,'events':live_events,
            'channel_group':channel,'channel_groups':args.channels,
            'telemetry_scope':'current channel group; independent groups execute sequentially',
            'energy_source':'separate ngspice-calibrated Python RF/PMU model; no ns-3 energy-source claim',
            'control_action':action,'control_applied':'sampling interval, sensor TX power, and shared ward RIS phase'})
        return action
    payload=run_channel_plan('continuous',args.channels,args.propagation,-1,'pi4',args.seed,
        args.duration,args.interval,False,ROOT/'build/hospital-ns3',settings,
        objective='minimax',packet_event_dir=event_dir,association_mode='balanced',
        control_callback=controller,control_interval=args.control_interval,tx_power_dbm=initial_dbm)
    event_files=[Path(x['packet_events_csv']) for x in payload['per_channel'] if x.get('packet_events_csv')]
    # Each patient belongs to exactly one channel group. Reduce event CSV rows
    # in bounded chunks so memory is independent of experiment duration.
    duration=args.duration+.25
    priorities={pid:PRIORITIES[p.priority] for pid,p in sim.patients.items()}
    channel_summaries=[]; generated=Counter(); received=Counter(); tx_energy=Counter()
    baseline_dbm=10*math.log10(max(settings.radio.sensor_power_w,1e-30)/1e-3)
    for path in event_files:
        accumulator=StreamingAoI(weights={'normal':1.,'moderate':5.,'critical':10.})
        batch=[]; batch_end=0.
        with path.open(newline='',encoding='utf-8') as stream:
            for row in csv.DictReader(stream):
                kind=row['event']
                if kind not in {'generated','received'}: continue
                pid=int(row['patient_id']); seq=int(row['sequence'])
                gen=max(0.,float(row['generation_s'])-1.)
                rx=(max(0.,float(row['server_receive_s'])-1.) if row.get('server_receive_s') else None)
                event={'event':kind,'station':pid,'patient_id':pid,'sequence':seq,
                       'generation_s':gen,'server_receive_s':rx}
                if kind=='generated':
                    generated[pid]+=1
                    power=float(row['tx_power_dbm']) if row.get('tx_power_dbm') else baseline_dbm
                    tx_energy[pid]+=settings.network.transmit_j*10**((power-baseline_dbm)/10.)
                    batch_end=max(batch_end,gen)
                else:
                    received[pid]+=1; batch_end=max(batch_end,rx or gen)
                batch.append(event)
                if len(batch)>=256:
                    accumulator.update(batch,batch_end);batch=[]
        if batch: accumulator.update(batch,batch_end)
        channel_summaries.append(accumulator.update([],duration))
    per_station=[p for part in channel_summaries for p in part['per_station']]
    for patient in per_station:
        patient['priority']=priorities.get(int(patient['station']),'normal')
    count_stations=max(1,len(per_station)); total_gen=sum(generated.values()); total_rx=sum(received.values())
    total_weight=sum({'normal':1.,'moderate':5.,'critical':10.}.get(p['priority'],1.) for p in per_station)
    summary={'evidence':'bounded streaming reduction of recorded ns-3 packet events','duration_s':duration,
        'stations':len(per_station),'generated':total_gen,'received':total_rx,'pdr':total_rx/max(1,total_gen),
        'mean_server_aoi_s':sum(p['mean_aoi_s'] for p in per_station)/count_stations,
        'priority_weighted_mean_aoi_s':sum(p['mean_aoi_s']*{'normal':1.,'moderate':5.,'critical':10.}.get(p['priority'],1.) for p in per_station)/max(total_weight,1e-30),
        'maximum_instantaneous_aoi_s':max((p['peak_aoi_s'] for p in per_station),default=0.),
        'mean_delay_s':sum(float(part['mean_delay_s'] or 0.)*sum(p['received'] for p in part['per_station']) for part in channel_summaries)/max(1,total_rx),
        'goodput_bps':total_rx*1024/duration,'per_station':per_station}
    packet_counters={'generated_packets':generated,'received_packets':received,'tx_energy_j':tx_energy}
    battery={pid:settings.network.initial_battery_j for pid in sim.patients}
    energy=energy_epoch(settings,sim,packet_counters,{'epoch_duration_s':duration,
        'mac_failed_data_attempts':payload['mac_failed_data_attempts']},
        payload['selected_codes'],.6,battery)
    result={'mode':'persistent-ns3-controller-in-loop','seed':args.seed,
        'config':str(args.config.resolve()),'duration_s':args.duration,'traffic_interval_s':args.interval,
        'control_interval_s':args.control_interval,'channel_groups':args.channels,
        'initial_tx_power_dbm':initial_dbm,
        'controller':args.controller,'topology':{'wards':11,'patients':110,'aps':23,
            'one_shared_passive_ris_per_ward':True,'one_rf_charger_per_ward':True},
        'state_reset_within_channel_run':False,
        'control_actions_supported':['sensor_sampling_interval','sensor_tx_power','shared_per_ward_RIS_code'],
        'control_actions_not_supported':['live_AP_reassociation','live_RF_charger_power'],
        'checkpoint':str(args.checkpoint.resolve()) if args.checkpoint else None,
        'live_telemetry_file':str(live_path),
        'packet_metrics':payload,'event_summary':summary,
        'energy_ledger':{k:v for k,v in energy.items() if k!='per_patient'},
        'per_patient_energy':energy['per_patient'],'controller_trace_file':str(trace_path),
        'control_ticks':trace_count,
        'packet_event_files':[str(p) for p in event_files],
        'evidence_note':'ns-3 packet/MAC/SINR events; RF harvest is a calibrated mathematical ledger; not hardware evidence.'}
    atomic_json(out,result)
    csv_path=out.with_suffix('.csv')
    with csv_path.open('w',newline='',encoding='utf-8') as f:
        fields=['station','priority','generated','received','pdr','mean_aoi_s','peak_aoi_s','goodput_bps']
        writer=csv.DictWriter(f,fieldnames=fields); writer.writeheader(); writer.writerows(summary['per_station'])
    print(json.dumps({'output':str(out),'pdr':summary['pdr'],'weighted_aoi_s':summary['priority_weighted_mean_aoi_s'],
        'mean_aoi_s':summary['mean_server_aoi_s'],'maximum_aoi_s':summary['maximum_instantaneous_aoi_s'],
        'control_ticks':trace_count,'net_energy_j':energy['net_energy_j'],
        'conservation_residual_j':energy['conservation_residual_j']},indent=2))

if __name__=='__main__': main()
