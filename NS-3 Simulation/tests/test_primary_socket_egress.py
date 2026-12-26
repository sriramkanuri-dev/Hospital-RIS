"""Primary UDP egress must survive a connected-route reorder with a second STA."""
import csv
import json
import os
from pathlib import Path

import pytest
from wardrl.hospital.settings import HospitalSettings
from hospital_ns3.ns3_adapter import run_channel_plan

ROOT=Path(__file__).resolve().parents[2]
BINARY=Path(os.environ.get('HOSPITAL_EGRESS_BINARY',ROOT/'NS-3 Simulation/build/hospital-ns3'))


@pytest.mark.parametrize('seed',[97301,97302])
def test_primary_delivery_recovers_after_reassociation_with_backup_off(tmp_path,seed):
    raw=json.loads((ROOT/'NS-3 Simulation/config/dynamic-test/one-ward-two-beds.json').read_text())
    raw['wards'][0].update(kind='icu',manual_aps=2)
    raw['network']['priority_change_probability']=0.
    config=tmp_path/'config.json';config.write_text(json.dumps(raw))
    settings=HospitalSettings.load(config)
    assert all(p.priority==2 for p in settings.simulation(seed).patients.values())
    def action(state, _channel):
        now=state['time_s']
        return {'patient_ap_association':{'1':1,'2':1},
                'patient_reassociate':{'1':int(abs(now-3.)<1e-8)},
                'hospital_ap_enabled':{'1:1':1,'1:2':int(now<3.)}}
    events=tmp_path/'events'
    payload=run_channel_plan('egress',1,'combined',-1,'pi4',seed,10.,.2,False,
        BINARY,settings,packet_event_dir=events,control_callback=action,control_interval=.25,
        server_arp_prefill=True,failover_icu=True,stagger_fraction=0.)
    channel=payload['per_channel'][0]
    assert channel['redundant_radios']==2
    rows=[r for p in events.glob('*.csv') for r in csv.DictReader(p.open())]
    for pid in (1,2):
        fresh=[r for r in rows if r['event']=='received' and int(r['patient_id'])==pid
               and float(r['generation_s'])>=8.]
        assert len(fresh)>=5, (pid,len(fresh),channel['per_patient_radio'])


def test_patient109_delivers_fresh_samples_after_original_stall(tmp_path):
    """Production regression: same checkpoint/seed/actions; 12s includes the 6.321s stall."""
    from hospital_ns3 import persistent_hospital
    base=ROOT/'outputs/guided-experiments-10000/icu-110-candidate'
    output=tmp_path/'patient109'
    persistent_hospital.main([
        '--binary',str(BINARY),'--config',str(base/'final-optimization/candidates/dynamic-20261214/config/hospital_v2_dynamic_50j_rxfloor.json'),
        '--checkpoint',str(base/'best.pt'),'--output',str(output),'--seed','97301','--duration','12',
        '--interval','.05','--sampling-profile','priority-adaptive','--control-interval','.25',
        '--server-arp-prefill','--channels','3','--propagation','reflected','--controller','mahdrl',
        '--reward-profile','curriculum-joint','--ris-policy','geometry-live-minimax','--tpc','on',
        '--charger','off','--mahdrl-association','parity','--mahdrl-rate-allocation','on',
        '--mahdrl-ap-activation','on','--mahdrl-packet-caps','off','--mahdrl-service-allocation','off',
        '--watchdog-ticks','3','--ns3-attribute','ns3::HospitalStaWifiMac::MakeBeforeBreak=true',
        '--residence-guard','on','--ris-association-aware','on','--icu-redundancy','failover',
        '--failover-no-delivery-timeout','.25','--event-trace'])
    result=json.loads(output.read_text())
    patient=next(p for p in result['per_patient'] if p['patient_id']==109)
    assert patient['received']>8,patient
    events=[r for p in (tmp_path/'patient109-packet-events').glob('*.csv') for r in csv.DictReader(p.open())]
    assert any(r['event']=='received' and r['patient_id']=='109' and float(r['generation_s'])>=11.
               for r in events)
    assert patient['generated']==(patient['received']+patient['application_pending_packets']+
                                  patient['application_expired']-patient['expired_late_received'])
