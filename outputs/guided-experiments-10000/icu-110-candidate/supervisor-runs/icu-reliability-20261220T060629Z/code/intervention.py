"""Check tracing parity and isolate the TPC/RIS timing error before a development ablation."""
from common import *
from wardrl.hospital.settings import HospitalSettings
import gzip,numpy as np
from collections import Counter
check_inputs()
def rows(file):
    with open(file,newline='') as f:yield from csv.DictReader(f)
def controls(root):
    with gzip.open(root/'control.jsonl.gz','rt') as f:return [json.loads(s) for s in f]
summary,checks,mechanism=[],[],[]
for seed in DEV:
    sim=HospitalSettings.load(CFG).simulation(seed)
    radio=sim.radios[11]; bed=next(i for i,b in enumerate(radio.ward.beds) if b.id==109)
    key=f'frozen-{seed}'
    both={}
    for arm in ['frozen','hybrid7','heuristic']:
        slug=f'{arm}-{seed}'
        path=D/'dev'/f'{slug}.json'
        r=read(path); both[arm]=r
        if arm!='hybrid7':
            ref=read(V/'dev'/f'{"frozen-best" if arm=="frozen" else arm}-{seed}.json')
            timing={'wall_s','python_cpu_s','python_peak_rss_mib','ns3_children_cpu_s','ns3_children_peak_rss_mib','simulated_s_per_wall_s','tick_trace','live_telemetry','packet_event_csv','patient_trace'}
            diffs=[k for k in ref if k not in timing and ref[k]!=r.get(k)]
            assert not diffs,diffs
            trace=D/'dev'/f'{slug}.patients.jsonl'
            jitter=[]
            for a,b in zip(trace.open(),Path(ref['patient_trace']).open(),strict=True):
                if a==b:continue
                u,w=map(json.loads,(a,b))
                first_sinr=u.pop('mean_sinr_linear_tick')
                old_sinr=w.pop('mean_sinr_linear_tick')
                assert u==w and math.isclose(first_sinr,old_sinr,rel_tol=1e-8)
                if first_sinr!=old_sinr:jitter.append(abs(first_sinr-old_sinr))
            checks.append(dict(arm=arm,seed=seed,unchanged_payload_fields=len(ref.keys()-timing),
                old_trace_sha256=sha(ref['patient_trace']),observed_trace_sha256=sha(trace),
                tick_sinr_roundoff_rows=len(jitter),max_tick_sinr_abs_difference=max(jitter,default=0.)))
        aux=path.with_suffix('.observer')
        s=controls(aux)
        if arm=='frozen':
            first=s[0]
        elif arm=='hybrid7':
            assert first['choices']==s[0]['choices'] and first['initial']==s[0]['initial']
            assert first['priorities']==s[0]['priorities']
            assert first['action']['patient_tx_power_dbm']['109']==s[0]['action']['patient_tx_power_dbm']['109']
        tr=[json.loads(line) for line in path.with_suffix('.patients.jsonl').read_text().splitlines() if '"patient_id":109,' in line]
        assert tr[0]['ap_id']==1
        ch=next(p for p in r['packet_event_csv'] if 'channel1.csv' in p)
        p109=[row for row in rows(ch) if row['patient_id']=='109']
        station=p109[0]['station']
        events=list(rows(aux/'packet-events-1.csv'))
        sta=[e for e in events if e['station']==station]
        code=int(s[0]['action']['ris_codes']['11'])
        t0=min(int(e['ns']) for e in events if e['ward']=='11' and e['event']=='ris' and int(e['detail'])==code)/1e9
        failures=[e for e in sta if e['event']=='drop' and e['reason']=='2' and e['detail']=='UDP' and 2e9<=int(e['ns'])<3e9]
        seq5=[e for e in p109 if int(e['sequence'])==5]
        received=next(e for e in seq5 if e['event']=='received')
        power=float(s[0]['action']['patient_tx_power_dbm']['109'])
        ap=radio.ap_ids.index(tr[0]['ap_id'])
        rx=lambda c:power+10*np.log10(np.abs(radio.communication(c,'reflected')[bed,ap])**2)
        peak=max(p['peak_aoi_s'] for p in r['per_patient'] if p['ward']==11)
        vals=dict(seed=seed,arm=arm,patient=109,before_code=s[0]['initial']['11'],after_code=code,
            applied_s=t0,ap_before=tr[0]['ap_id'],ap_after=tr[1]['ap_id'],nr_deassociations=sum(e['event']=='deassoc' for e in sta),
            tx_dbm=power,model_rx_old_dbm=float(rx(7)),model_rx_new_dbm=float(rx(code)),
            receiver_floor_dbm=-82,data_decodes=tr[1]['sinr_samples_delta'],limit_drops=len(failures),
            udp_sequences=','.join(sorted({e['sequence'] for e in failures})),observed_at_next_tick_dbm=tr[1]['tx_power_dbm'],
            seq5_generation_s=float(received['generation_s']),seq5_receive_s=float(received['server_receive_s']),
            seq5_app_retries=sum(e['event']=='retry' for e in seq5),generated=tr[-1]['generated_total'],
            icu_peak_ms=peak*1e3,hospital_mac=r['mac_final_failures'])
        if arm=='frozen':
            assert vals['before_code']==7 and code==6
            assert vals['data_decodes']==0 and len(failures)>0 and vals['udp_sequences']=='5'
            assert vals['model_rx_new_dbm']<-82 and vals['model_rx_old_dbm']>-82
            assert vals['nr_deassociations']==0 and all(e['associated']=='1' for e in failures)
            assert len(failures)==sum(e['event']=='final' and 2e9<=int(e['ns'])<3e9 for e in sta)
        else:assert code==7
        summary.append(vals)
    f,h=both['frozen'],both['hybrid7']
    peak=lambda r:max(p['peak_aoi_s'] for p in r['per_patient'] if p['ward']==11)
    mechanism.append(dict(seed=seed,same_initial_policy_actions=True,lower_peak=peak(h)<peak(f),
         mac_reduction=f['mac_final_failures']-h['mac_final_failures'],icu_peak_reduction_ms=(peak(f)-peak(h))*1000))
assert all(p['lower_peak'] and p['mac_reduction']>0 for p in mechanism)
save(D/'diagnostics/observer-equivalence.json',dict(comparisons=checks,excluded_fields=sorted(timing),
     note='Identical historical result fields except timing, resources and output paths. Tick rows checked separately. Only observed differences are small SINR roundoff values, counted above.'))
write_csv(D/'diagnostics/first-switch.csv',summary)
save(D/'diagnostics/stale-power-evidence.json',dict(mechanism=mechanism,by_arm=summary,
     note='ns-3 absolute times. Received power for the undecoded interval is a geometry prediction. Actual decodes and retries are traced. Each frozen burst occurs on AP 1.'))
print(summary[0]);print(mechanism);print('Parity',len(checks),'runs')
