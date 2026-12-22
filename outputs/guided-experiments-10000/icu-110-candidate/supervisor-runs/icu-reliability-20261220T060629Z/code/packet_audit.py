"""Independent server-age integrals and denominator checks from exact packet events.
Times use ns-3's origin: warmup [0,1), traffic [1,1+T), drain [1+T,1+T+.25].
"""
from common import *
import numpy as np
import gzip,collections,statistics,struct,itertools,datetime
from collections import defaultdict,Counter
S=10**9
DEADLINES={'critical':2,'moderate':4,'normal':8}
WEIGHT={'critical':10,'moderate':5,'normal':1}
PRIO={'normal':0,'moderate':1,'critical':2}
TID={'normal':0,'moderate':4,'critical':6}
def ns(t):return round(float(t)*S)
def digest(h,record):h.update(json.dumps(record,sort_keys=True,separators=(',',':')).encode()+b'\n')
def sums(rows,field):return sum(r[field] for r in rows)
def percentiles(lo,hi,qs):
    """Quantiles of the continuous sawtooth under uniform time sampling.
    A segment contributes density one between its two ages. Sweep density changes.
    """
    assert (hi>=lo).all()
    n=len(lo)
    endpoints=np.concatenate((lo,hi))
    order=np.argsort(endpoints)
    x=endpoints[order]
    density=np.cumsum(np.where(order<n,1,-1))
    cum=np.r_[0,np.cumsum(density[:-1]*np.diff(x))]
    assert cum[-1]==sum(hi-lo) and cum[-1]>0
    ans=[]
    for q in qs:
        need=q*cum[-1]
        i=np.searchsorted(cum,need,side='left')
        ans.append(float(x[0]) if i==0 else float(x[i-1]+(need-cum[i-1])/density[i-1]))
    return ans
def ages(rx_pairs,duration,deadline):
    """Every valid packet advances max generation only, inclusive pre-delivery peak."""
    end=(1+duration)*S
    stop=end+S//4
    times=np.array([S]+[t for t,g in rx_pairs]+[stop],dtype=np.int64)
    gen=np.array([S]+[g for t,g in rx_pairs],dtype=np.int64)
    assert np.all(np.diff(times)>=0) and np.all(gen<=times[:-1])
    latest=np.maximum.accumulate(gen)
    lo,hi=times[:-1]-latest,times[1:]-latest
    assert np.all(lo>=0) and np.sum(hi-lo)==stop-S
    span=stop-S
    mean=float(np.dot((hi-lo).astype(float),.5*(hi+lo))/span)
    active=times[:-1]<=end
    hi_demand=np.minimum(times[1:][active],end)-latest[active]
    p95,p99,p999=percentiles(lo,hi,[.95,.99,.999])
    i=hi.argmax()
    j=int(hi_demand.argmax())
    delays=times[1:-1]-gen[1:]
    last_gen=max(0,len(times)-2)
    def above(s):return float(np.maximum(0,hi-np.maximum(lo,s*S)).sum()/S)
    return dict(mean_ms=mean/1e6,peak_ms=float(hi[i]/1e6),peak_at_s=float(times[i+1]/S-1),
      peak_from_generation_s=float(latest[i]/S-1),peak_at_drain_end=bool(i==last_gen),
      active_peak_ms=float(hi_demand[j]/1e6),active_peak_at_s=float(min(times[j+1],end)/S-1),
      time_p95_ms=p95/1e6,time_p99_ms=p99/1e6,time_p999_ms=p999/1e6,
      time_over_500ms_s=above(.5),time_over_deadline_s=above(deadline),
      initial_wait_ms=float((times[1]-S)/1e6),max_rx_gap_incl_edges_ms=float(np.diff(times).max()/1e6),
      max_rx_gap_ms=float(np.diff(times[1:-1]).max()/1e6) if len(times)>3 else None,
      last_rx_to_stop_ms=float((stop-times[-2])/1e6),stale_deliveries=int((gen<latest).sum()),
      max_latency_ms=float(delays.max()/1e6) if delays.size else None,
      p99_latency_ms=float(np.quantile(delays,.99)/1e6) if delays.size else None)
def load_observer(path,patients,duration):
    aux=path.with_suffix('.observer')
    mapping={}
    for channel in range(3):
        ids=[p for p,row in patients.items() if (row['ward']-1)%3==channel]
        for station,p in enumerate(ids):mapping[channel,station]=p
    by_pid=defaultdict(list);programs=defaultdict(list);initial=defaultdict(list)
    for ch in range(3):
        with (aux/f'packet-events-{ch}.csv').open() as f:
            for e in csv.DictReader(f):
                e['ns']=int(e['ns']); w=int(e['ward'])
                assert (w-1)%3==ch
                if e['event']=='ris':
                    programs[w].append((e['ns'],int(e['detail'])))
                    continue
                p=mapping[ch,int(e['station'])]
                assert patients[p]['ward']==w
                if e['event']=='applied':initial[p].append(e)
                else:by_pid[p].append(e)
    assert len(programs)==11 and all(len(rows)==duration for rows in programs.values())
    assert len(initial)==110 and all(len(v)==3 for v in initial.values())
    return mapping,by_pid,programs,initial
def action_audit(path,patients,duration,programs,initial):
    aux=path.with_suffix('.observer')
    action_hash,workload_hash,ap_hash,choice_hash=(hashlib.sha256() for _ in range(4))
    codes=Counter();targets=Counter()
    requests=collections.defaultdict(list)
    maxlag=0.
    decisions=0
    signature=None
    actions=[]
    expected=[{str(p):row['priority'] for p,row in patients.items()}]
    with gzip.open(aux/'control.jsonl.gz','rt') as f:
        for i,line in enumerate(f):
            ctrl=json.loads(line)
            assert ctrl['t']==i+1
            a=ctrl['action']
            assert all(a['patient_enabled'].values()) and len(a['patient_enabled'])==110
            assert all(v==7 for v in ctrl['initial'].values())
            if i:
                assert ctrl['applied_at_entry']==prev['ris_codes']
                if 'hospital_ap_enabled' in prev:
                    assert {k:int(v) for k,v in ctrl['on_entry_ap'].items()}==prev['hospital_ap_enabled']
            prev=a
            for ward,code in a['ris_codes'].items():
                t,confirmed=programs[int(ward)][i]
                assert confirmed==code and t>=(i+2)*S
                maxlag=max(maxlag,(t-(i+2)*S)/1e6)
                codes[code]+=1
            for pid,target in a.get('patient_ap_association',{}).items():
                targets[int(pid)]+=1;requests[int(pid)].append((i+2)*S)
            signature_i=[ctrl['priorities'],a['patient_sampling_intervals_s'],a['patient_sampling_thresholds_s'],a['patient_sampling_cooldowns_s'],a['patient_enabled']]
            if signature is None:
                signature=signature_i
                assert signature[0]=={k:PRIO[v] for k,v in expected[0].items()}
            assert signature_i==signature
            digest(action_hash,a);digest(workload_hash,signature_i)
            digest(ap_hash,ctrl['on_entry_ap']);digest(choice_hash,ctrl['choices'])
            if i<3:
                for p,r in patients.items():
                    e=initial[p][i]
                    cap,period,threshold,cooldown,tid,enabled=e['detail'].split('|')
                    assert int(e['ns'])==(i+2)*S and int(cap)==a.get('patient_packet_caps',{}).get(str(p),0)
                    assert int(tid)==TID[r['priority']] and int(enabled)==1
                    assert math.isclose(float(e['tx_dbm']),a['patient_tx_power_dbm'][str(p)],abs_tol=1e-6)
                    for j,value in enumerate((period,threshold,cooldown),1):
                        assert math.isclose(float(value),signature[j][str(p)],abs_tol=1e-10)
            actions.append(a.get('patient_packet_caps',{}))
            decisions+=1
    assert decisions==duration
    # Station-side patient trace comes from the interval before the next command.
    nlines=0;max_tick_residual=0.;cap_max=0;cap_drops=Counter();dead=0
    with path.with_suffix('.patients.jsonl').open() as f:
        for line in f:
            z=json.loads(line)
            i=int(z['time_s']);p=z['patient_id']
            assert z['priority']==patients[p]['priority'] and z['battery_j']>=.01
            assert z['packet_cap']==(actions[i-2].get(str(p),0) if i>=2 else 0)
            cap_drops[p]=int(z['packet_cap_drops_total'])
            cap_max=max(cap_max,z['packet_cap'])
            dead+=z['aoi_s']>DEADLINES[z['priority']]
            max_tick_residual=max(max_tick_residual,abs(z['aoi_s']-(1+z['time_s']-z['latest_generation_s'])))
            nlines+=1
    assert nlines==duration*110 and max_tick_residual<1.e-6
    return dict(action_sha256=action_hash.hexdigest(),sampling_and_priority_sha256=workload_hash.hexdigest(),
         ap_states_sha256=ap_hash.hexdigest(),internal_choices_sha256=choice_hash.hexdigest(),
         ris_confirmations=sum(codes.values()),applied_codes=sorted(codes),max_apply_lag_ms=maxlag,
         actual_profile_checks=330,cap_max=cap_max,cap_drops_at_last_tick=sum(cap_drops.values()),
         control_intervals=duration,tick_observations=nlines,tick_deadline_exceedances=dead,
         tick_deadline_fraction=dead/nlines,max_tick_aoi_identity_error_s=max_tick_residual,ap_requests=sum(targets.values())),requests
def packet_lists(path,r,mapping,duration):
    generated=defaultdict(list);received=defaultdict(list);retry=Counter();cap=Counter()
    cap_keys=set();packet_csv=[]
    for channel,file in enumerate(r['packet_event_csv']):
        file=path.parent/(path.stem+'-packet-events')/Path(file).name
        packet_csv.append(sha(file))
        assert file.name.endswith(f'channel{channel}.csv')
        with file.open(newline='') as stream:
            rows=csv.reader(stream);labels=next(rows)
            assert labels==['event','station','sequence','ward','bed_position','patient_id','generation_s','server_receive_s','age_s','tx_power_dbm']
            for kind,sta,seq,ward,local,p,g,rx,delay,power in rows:
                pid=int(p);idx=int(seq);stamp=ns(g)
                assert pid==mapping[channel,int(sta)] and int(ward)==(pid-1)//10+1 and int(local)==(pid-1)%10
                if kind=='generated':
                    assert len(generated[pid])==idx and S<=stamp<(1+duration)*S
                    generated[pid].append(stamp)
                else:
                    assert generated[pid][idx]==stamp
                    if kind=='received':
                        t=ns(rx)
                        assert stamp<=t<=(1+duration)*S+S//4 and abs(t-stamp-ns(delay))<=1
                        received[pid].append((t,stamp,idx))
                    elif kind=='retry':retry[pid,idx]+=1
                    elif kind=='cap_dropped':
                        cap[pid]+=1;cap_keys.add((pid,idx))
                    else:raise ValueError(kind)
    return generated,received,retry,cap,cap_keys,packet_csv
def analyze_case(path):
    path=Path(path)
    r=read(path);info=read(path.with_suffix('.observer')/'command.json')
    study=path.parent.parent
    extra=study==D/'association'
    assert study in (D,D/'association')
    runner=D/'code'/('join_scenario.py' if extra else 'scenario.py')
    assert info['config_sha256']==sha(CFG) and info['protocol_sha256']==sha(study/'protocol.json') and info['runner_sha256']==sha(runner)
    if extra:
        scheduled=info['phase'] not in ('standard','check-standard')
        assert info['extra_args']==['--associationSlotUs=4000' if scheduled else '--associationSlotUs=0']
        assert info['profile_sha256']==(sha(C/'association/access-profile.json') if scheduled else None)
        assert info['observer_sha256']==read(study/'build.json')['traced']['sha256']
    else:
        assert info['observer_sha256']==sha(TRACE)
    assert r['test_injected_drops']==0 if 'test_injected_drops' in r else not r['ns3_attributes']
    assert r['charger']=='off' and r['sampling_profile']=='priority-adaptive' and r['tpc_rule']=='receiver-aware'
    assert r['rssi_floor_dbm']==-82 and r['rssi_margin_db']==3 and r['server_arp_prefilled']
    assert r['channel_groups']==3 and r['control_interval_s']==1 and r['base_interval_s']==.25 and r['watchdog_ticks']==0
    assert all(s==1 for s in r['final_sampling_scales'].values())
    patients={p['patient_id']:p for p in r['per_patient']}
    assert list(patients)==list(range(1,111))
    assert all(row['ward']==(pid-1)//10+1 and row['priority']==row['base_priority'] for pid,row in patients.items())
    assert all(row['priority']=='critical' for pid,row in patients.items() if pid>100)
    duration=int(r['duration_s']);assert duration==info['seconds'] and r['controller_ticks_per_group']==[duration]*3
    mapping,by_pid,programs,initial=load_observer(path,patients,duration)
    audit,requests=action_audit(path,patients,duration,programs,initial)
    generated,received,retry,cap,cap_keys,packet_csv=packet_lists(path,r,mapping,duration)
    stop=(1+duration)*S+S//4
    seed=info['seed'];arm=info['arm']
    tags=dict(phase=info['phase'],arm=arm,seed=seed)
    patient_stats=[];mac_detail=[];losses=[];assoc_detail=[];stalls=[]
    for p,row in patients.items():
        stags={**tags,'patient':p,'ward':row['ward'],'priority':row['priority']}
        gs=np.asarray(generated[p],dtype='<i8')
        rxs=received[p]
        assert len(gs)==row['generated']>0 and len(rxs)==row['received']
        assert (np.diff(gs)>0).all() and len(set(idx for t,g,idx in rxs))==len(rxs)
        arrival={idx:t for t,g,idx in rxs}
        deadline=DEADLINES[row['priority']]
        matured=gs<=stop-deadline*S
        observed=ages([(t,g) for t,g,idx in rxs],duration,deadline)
        err_mean=abs(observed['mean_ms']-row['mean_aoi_s']*1000)
        err_peak=abs(observed['peak_ms']-row['peak_aoi_s']*1000)
        assert err_mean<1e-5 and err_peak<1e-5,(p,err_mean,err_peak)
        ev=by_pid[p]
        # Independent Wi-Fi final callbacks and decoded, reason-specific MPDU drop traces.
        finals=Counter(e['ns'] for e in ev if e['event']=='final')
        drops=[e for e in ev if e['event']=='drop' and e['reason']=='2']
        callback_count=finals.total()
        assert callback_count==row['mac_final_failed']
        matched=Counter()
        app=Counter(int(e['sequence']) for e in ev if e['event']=='app_retry')
        assert all(retry[p,k]==v for k,v in app.items())
        classes=Counter();phases=Counter();udp_keys=Counter()
        for e in drops:
            t=e['ns']
            idx=int(e['sequence'])
            if idx>=0:
                assert int(e['generation_ns'])==gs[idx]
                udp_keys[idx]+=1
            related=matched[t]<finals[t]
            if related:
                matched[t]+=1;classes[e['detail']]+=1
                phases['before_traffic' if t<S else 'before_control' if t<2*S else 'first_action' if t<3*S else 'later']+=1
            mac_detail.append({**stags,'t_ns':t,'frame':e['detail'],'reason_code':2,'wifi_sequence':int(e['wifi_sequence']),
              'udp_sequence':idx,'g_ns':int(e['generation_ns']),'server_rx_ns':arrival.get(idx,''),'tx_dbm':float(e['tx_dbm']),
              'associated':int(e['associated']),'bssid':e['bssid'],'simultaneous_final':related})
        transitions=[e for e in ev if e['event'] in ('assoc','deassoc')]
        assert sum(e['event']=='assoc' for e in transitions)==row['assoc_events']
        assert sum(e['event']=='deassoc' for e in transitions)==row['deassoc_events']
        first=next((e['ns'] for e in transitions if e['event']=='assoc'),stop)
        ts=np.array([e['ns'] for e in transitions],dtype=np.int64)
        assoc=np.array([False]+[e['event']=='assoc' for e in transitions])
        on=assoc[np.searchsorted(ts,gs,side='right')]
        startup=gs<first
        disconnected=(~on)&(~startup)
        phase0=gs<2*S;phase1=(gs>=2*S)&(gs<3*S)
        waits=[];had=False;at=0;last_bssid=None;changes=0
        for e in transitions:
            if e['event']=='assoc':
                if had:waits.append((e['ns']-at)/1e6)
                if last_bssid and last_bssid!=e['bssid']:changes+=1
                last_bssid=e['bssid']
                had=False
            else:at=e['ns'];had=True
            assoc_detail.append({**stags,'t_ns':e['ns'],'event':e['event'],'bssid':e['bssid'],'tx_dbm':float(e['tx_dbm'])})
        assert changes==row['handover_confirmations']
        missing=list(set(range(len(gs)))-set(arrival))
        viol=sum(int(matured[i] and t>gs[i]+S*deadline) for i,t in arrival.items())+sum(int(matured[i]) for i in missing)
        late=np.ones(len(gs),dtype=bool)
        if arrival:late[list(arrival)]=False
        for idx in sorted(missing):
            losses.append({**stags,'sequence':idx,'g_ns':int(gs[idx]),'matured':bool(matured[idx]),'cap_drop':(p,idx) in cap_keys,
                'associated_at_generation':bool(on[idx]),'udp_retry_limit':udp_keys[idx],'app_retries':app[idx],
                'end_minus_gen_ms':(stop-int(gs[idx]))/1e6})
        for idx,g in enumerate(gs):
            if (p,idx) in cap_keys:assert idx not in arrival
        if observed['peak_ms']>=500. or app or missing:
            stalls.append({**stags,'peak_ms':observed['peak_ms'],'peak_at_s':observed['peak_at_s'],
               'max_rx_gap_ms':observed['max_rx_gap_incl_edges_ms'],'app_retries':app.total(),
               'max_resends_same_sample':max(app.values(),default=0),'startup_offers':int(startup.sum()),
               'disconnected_offers':int(disconnected.sum()),'missing':len(missing),'decoded_udp_drops':udp_keys.total()})
        e=row['energy_totals_j']
        component_error=abs(e['spent_j']-sum(e[k] for k in ('floor_j','radio_data_j','radio_overhead_j','sampling_j')))
        balance_error=abs(row['battery_final_j']-(50+e['stored_j']-e['leakage_j']-e['overflow_j']-e['spent_j']))
        assert component_error<1e-7 and balance_error<1e-7 and e['unserved_j']==0 and row['battery_min_j']>=.01
        assert e['stored_j']==0 and row['battery_capacity_j']==50 and row['first_below_cold_start_s'] is None
        assert abs(e['sampling_j']-len(gs)*.000102)<1e-7
        deadlines=r['deadline_validation']['by_patient'][str(p)]
        assert deadlines['matured']==int(matured.sum()) and deadlines['violations']==viol
        assert int((~on).sum())==int(startup.sum()+disconnected.sum())
        assert callback_count==sum(matched.values()),(p,finals,matched)
        patient_stats.append({**stags,'generated':len(gs),'received':len(rxs),'lost':len(missing),'pdr':len(rxs)/len(gs),
          'generation_sha256':hashlib.sha256(gs.tobytes()).hexdigest(),
          'max_gen_gap_ms':float(np.diff(gs).max()/1e6) if len(gs)>1 else None,
          'matured':int(matured.sum()),'deadline_violations':viol,'censored':int((~matured).sum()),
          'pre_first_assoc_gen':int(startup.sum()),'later_disconnected_gen':int(disconnected.sum()),
          'disconnected_lost':int(((~on)&late).sum()),'pre_control_gen':int(phase0.sum()),'pre_control_lost':int((phase0&late).sum()),
          'first_control_gen':int(phase1.sum()),'first_control_lost':int((phase1&late).sum()),
          'after_control_gen':int((~(phase0|phase1)).sum()),'after_control_lost':int((~(phase0|phase1)&late).sum()),
          'first_assoc_ms':first/1e6,'assoc':row['assoc_events'],'deassoc':row['deassoc_events'],'ap_changes':changes,
          'ap_requests':len(requests[p]),'ap_rejections':row['handover_rejections'],'max_reassociation_wait_ms':max(waits,default=0.),
          'udp_resends':app.total(),'retried_udp_sequences':len(app),'max_resends_same_sample':max(app.values(),default=0),
          'mac_final':callback_count,'mac_final_udp':classes['UDP'],'mac_udp_unique':len(udp_keys),
          'mac_udp_subsequently_received':sum(idx in arrival for idx in udp_keys),
          'mac_final_assoc_req':classes['MGT_ASSOCIATION_REQUEST'],'mac_final_other':callback_count-classes['UDP']-classes['MGT_ASSOCIATION_REQUEST'],
          'mac_before_traffic':phases['before_traffic'],'mac_before_control':phases['before_control'],
          'mac_first_action':phases['first_action'],'mac_later':phases['later'],'mac_retries':row['retries'],
          'mpdu_tx':row['data_mpdu_tx'],'queue_expired':row['queue_expired'],'queue_dropped':row['queue_dropped'],
          'ip_dropped':row['ip_dropped'],'arp_dropped':row['arp_dropped'],'cap_drops':cap[p],
          **observed,'mean_reconstruction_error_ms':err_mean,'peak_reconstruction_error_ms':err_peak,
          'energy_j':e['spent_j'],'radio_data_j':e['radio_data_j'],'radio_overhead_j':e['radio_overhead_j'],
          'sampling_j':e['sampling_j'],'min_battery_j':row['battery_min_j'],'energy_balance_residual_j':balance_error})
    assert sum(retry.values())==sums(patient_stats,'udp_resends')
    assert sums(patient_stats,'mac_final')==r['mac_final_failures']
    assert sums(patient_stats,'generated')==r['generated'] and sums(patient_stats,'received')==r['received']
    assert len(losses)==r['generated']-r['received']
    assert abs(sums(patient_stats,'energy_j')-r['energy']['spent_j'])<1e-6
    assert abs(r['energy']['residual_j'])<1e-6 and r['energy']['unserved_j']==0 and not r['energy']['patients_below_cold_start']
    assert sums(patient_stats,'matured')==r['deadline_validation']['counts']['matured_packets']
    weights=[WEIGHT[p['priority']] for p in patient_stats]
    wmean=float(np.average([p['mean_ms'] for p in patient_stats],weights=weights))
    assert abs(wmean-r['priority_weighted_aoi_s']*1e3)<1e-5
    icu=[p for p in patient_stats if p['ward']==11]
    result={**tags,'duration_s':duration,'config_sha256':sha(CFG),'raw_sha256':sha(path),
       'packet_trace_sha256':hashlib.sha256(''.join(packet_csv).encode()).hexdigest(),
       'generated_times_sha256':hashlib.sha256(''.join(p['generation_sha256'] for p in patient_stats).encode()).hexdigest(),
       'icu_generated_times_sha256':hashlib.sha256(''.join(p['generation_sha256'] for p in icu).encode()).hexdigest(),
       **audit,'weighted_ms':r['priority_weighted_aoi_s']*1e3,'weighted_event_ms':wmean,
       'worst_mean_ms':max(p['mean_ms'] for p in patient_stats),'worst_mean_patient':max(patient_stats,key=lambda p:p['mean_ms'])['patient'],
       'icu_mean_ms':statistics.mean(p['mean_ms'] for p in icu),'icu_worst_mean_ms':max(p['mean_ms'] for p in icu),
       'icu_peak_ms':max(p['peak_ms'] for p in icu),'icu_peak_patient':max(icu,key=lambda p:p['peak_ms'])['patient'],
       'icu_active_peak_ms':max(p['active_peak_ms'] for p in icu),'icu_max_p99_ms':max(p['time_p99_ms'] for p in icu),
       'icu_max_p999_ms':max(p['time_p999_ms'] for p in icu),'icu_max_inter_rx_ms':max(p['max_rx_gap_incl_edges_ms'] for p in icu),
       'icu_max_inter_gen_ms':max(p['max_gen_gap_ms'] for p in icu),'icu_max_latency_ms':max(p['max_latency_ms'] for p in icu),
       'hospital_peak_ms':max(p['peak_ms'] for p in patient_stats),'hospital_max_p99_ms':max(p['time_p99_ms'] for p in patient_stats),
       'hospital_max_inter_rx_ms':max(p['max_rx_gap_incl_edges_ms'] for p in patient_stats),
       'icu_time_over_500ms_s':sums(icu,'time_over_500ms_s'),
       'icu_patients_over_peak':sum(p['peak_ms']>=500 for p in icu),
       'weighted_age_error_ms':abs(wmean-r['priority_weighted_aoi_s']*1e3),
       'max_patient_age_error_ms':max(p['mean_reconstruction_error_ms'] for p in patient_stats),
       'max_patient_peak_error_ms':max(p['peak_reconstruction_error_ms'] for p in patient_stats),
       'mac_failed_attempts':r['mac_failed_attempts_all_frames'],'discretionary_changes':r['ap_changes']['discretionary'],
       'safety_overrides':r['ap_activation_safety_overrides'],
       'spent_j':r['energy']['spent_j'],'leakage_j':r['energy']['leakage_j'],'unserved_j':r['energy']['unserved_j'],
       'radio_j':r['energy']['radio_data_j'],'overhead_j':r['energy']['radio_overhead_j'],
       'sampling_j':r['energy']['sampling_j'],'min_battery_j':r['energy']['battery_min_ever_j'],'residual_j':r['energy']['residual_j'],
       'max_patient_energy_residual_j':max(p['energy_balance_residual_j'] for p in patient_stats)}
    for group,prefix in [(patient_stats,''),(icu,'icu_')]:
        for k in ('generated','received','lost','matured','deadline_violations','censored','pre_first_assoc_gen','later_disconnected_gen',
                  'disconnected_lost','pre_control_gen','pre_control_lost','first_control_gen','first_control_lost','after_control_gen',
                  'after_control_lost','assoc','deassoc','ap_changes','ap_requests','ap_rejections','udp_resends','retried_udp_sequences',
                  'mac_final','mac_final_udp','mac_udp_unique','mac_udp_subsequently_received','mac_final_assoc_req','mac_final_other',
                  'mac_before_traffic','mac_before_control','mac_first_action','mac_later','mac_retries','mpdu_tx',
                  'queue_expired','queue_dropped','ip_dropped','arp_dropped','cap_drops'):
            result[prefix+k]=sums(group,k)
        result[prefix+'pdr']=sums(group,'received')/sums(group,'generated')
        result[prefix+'min_patient_pdr']=min(p['pdr'] for p in group)
        result[prefix+'deadline_fraction']=sums(group,'deadline_violations')/sums(group,'matured')
    if extra:
        net=read(CFG)['network'];additional=net['active_w']-net['sleep_w']
        waits=[];n_tx=0;n_retry=0;first_ms=[];extended_s=0.;phases=Counter()
        lookup={pid:(c,s) for (c,s),pid in mapping.items()}
        sizes=Counter(c for c,s in mapping)
        for p,ev in by_pid.items():
            c,s=lookup[p]
            assigned=120+(((s*17+7)%sizes[c])*4 if scheduled else 0)
            attempts=[e for e in ev if e['event']=='assoc_tx']
            retries=[e for e in ev if e['event']=='assoc_retry_tx']
            t=min([e['ns'] for e in attempts],default=stop)
            assert t>=assigned*10**6 and attempts
            n_tx+=len(attempts);n_retry+=len(retries)
            first_ms.append(t/1e6)
            phases[c,t//1000000]+=1
            extended_s+=(assigned-120)*.001
            patient_stats[p-1].update(passive_dwell_ms=assigned,first_assoc_req_ms=t/1e6,
                assoc_requests_sent=len(attempts),assoc_request_retries=len(retries))
            waits.append(patient_stats[p-1]['first_assoc_ms'])
        result.update(association_slot_us=4000 if scheduled else 0,
             mean_first_assoc_ms=statistics.mean(waits),max_first_assoc_ms=max(waits),
             first_request_latest_ms=max(first_ms),first_request_earliest_ms=min(first_ms),
             max_same_channel_first_requests_in_1ms=max(phases.values()),
             assoc_request_tx=n_tx,assoc_request_retries=n_retry,
             nominal_added_wait_s=extended_s,extra_listen_estimate_j=extended_s*additional,
             initial_join_listen_sensitivity_j=sum(waits)/1000*additional)
    return result,patient_stats,mac_detail,losses,assoc_detail,stalls

def save_case(path,directory):
    output=directory/path.stem
    if (output/'audit.json').exists():
        old=read(output/'audit.json')
        assert old['raw_sha256']==sha(path)
        return old
    data,*tables=analyze_case(path)
    output.mkdir(parents=True,exist_ok=False)
    for k,rows in zip(['patients','mac-drops','missing','associations','retry-or-peak'],tables):
        if rows:write_csv(output/f'{k}.csv',rows)
    save(output/'audit.json',data)
    print(path.stem,'n',data['generated'],'lost',data['lost'],'ICU',data['icu_generated'],data['icu_lost'],
        'peak',round(data['icu_peak_ms'],4),'MAC',data['mac_final'],'UDP',data['mac_final_udp'],flush=True)
    return data
if __name__=='__main__':
    check_inputs()
    q=Path(sys.argv[1]);phase=q.name;root=D/q.parent
    assert root in (D,D/'association')
    directory=root/'analysis'/phase
    if len(sys.argv)>2:paths=[root/phase/(stem+'.json') for stem in sys.argv[2:]]
    else:
        paths=sorted(p for p in (root/phase).glob('*.json') if p.with_suffix('.observer').is_dir())
    assert paths
    for path in paths:save_case(path,directory)
