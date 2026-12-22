"""Deterministic repeated real-AP-roam regression probe; no model weights used."""
import json
from pathlib import Path
from wardrl.hospital.settings import HospitalSettings
from hospital_ns3.ns3_adapter import run_channel_plan
root=Path(__file__).resolve().parents[6]
out=Path(__file__).resolve().parents[1]
settings=HospitalSettings.load(root/'NS-3 Simulation/config/dynamic-test/one-ward-two-beds.json')
mapping=settings.export(); mapping['wards'][0]['manual_aps']=2
settings=HospitalSettings.from_mapping(mapping)
aps=list(settings.simulation(4410).topology.wards[0].access_points)
pid=settings.simulation(4410).topology.wards[0].beds[0].id
state={'moves':0,'desired':None,'confirmed':[]}
def control(snapshot,channel):
    patient=next(row for row in snapshot['per_patient'] if row['patient_id']==pid)
    actual=patient.get('ap_id'); count=int(patient.get('handover_confirmations',0))
    while len(state['confirmed'])<count:
        state['confirmed'].append({'ap_id':actual,'received_at_confirmation':patient['received'],
                                   'time_s':snapshot['time_s']})
        state['moves']+=1; state['desired']=next(ap for ap in aps if ap!=state['desired'])
    if actual is not None and state['desired'] is None:
        state['desired']=next(ap for ap in aps if ap!=actual)
    if actual is not None and state['moves']<4200 and actual!=state['desired']:
        code=1 if state['desired']==aps[0] else 2
        return {'patient_ap_association':{str(pid):state['desired']},'ris_codes':{'1':code}}
    return {}
res=run_channel_plan('repeated-aid-exhaustion-stress',1,'reflected',-1,'pi4',4410,2400.,.25,False,
    root/'NS-3 Simulation/build/hospital-ns3',settings,packet_event_dir=out/'raw-results/repeated-roaming-stress-packets',
    control_callback=control,control_interval=.5)
row=res['per_channel'][0]['per_station_radio'][0]
result={'seed':4410,'duration_s':2400,'topology':'one ward, two beds, two APs; six requested return handovers',
        'patient_id':pid,'station':row,'controller_confirmations':state['confirmed'],
        'hospital':{k:res.get(k) for k in ('generated','received','pdr','mean_aoi_s','priority_weighted_aoi_s')},
        'packet_events_csv':res['per_channel'][0]['packet_events_csv'],
        'ns3_binary':str(root/'NS-3 Simulation/build/hospital-ns3')}
(out/'raw-results/repeated-roaming-stress.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'seed':4410,'confirmations':row['handover_confirmations'],
 'disassociation_acks':row['disassociation_frames_acked'],
 'old_ap_releases':row['old_ap_association_releases'], 'generated':row['generated'],
 'received':row['received'],'pdr':row['received']/row['generated'],'ap_index':row['ap_index']},indent=2))
