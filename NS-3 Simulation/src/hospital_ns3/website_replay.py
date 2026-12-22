"""Launch existing two sites with an explicitly labelled recorded ns-3 event overlay.

The shared Python simulation remains responsible for interactive controls and battery
telemetry. Recorded ns-3 packet deliveries drive the animation and network PDR/AoI
fields; the two evidence streams are labelled and never merged silently.
"""
from __future__ import annotations
import argparse,asyncio,csv,json,socket,sys,time,os
from collections import defaultdict
from contextlib import asynccontextmanager
from pathlib import Path
from starlette.staticfiles import StaticFiles
ROOT=Path(__file__).resolve().parents[2]; PROJECT=ROOT.parent
sys.path.insert(0,str(PROJECT))
from wardrl.hospital.api import Service,create_app
from wardrl.hospital.settings import HospitalSettings
from wardrl.hospital.radio import WardRadio
from wardrl.hospital.topology import HospitalTopology

class Tape:
    def __init__(self,folder,config,duration,offset=1.):
        self.folder=Path(folder);self.duration=duration+.25;self.offset=offset;self.generated=[];self.received=[];self.summary={}
        for file in sorted(self.folder.glob('*.csv')):
            with file.open(newline='',encoding='utf-8') as f:
                for row in csv.DictReader(f):
                    try:
                        item={**row,'event':row['event'].lower(),'ward':int(row['ward']),'bed_position':int(row['bed_position']),
                            'patient_id':int(row['patient_id']),'sequence':int(row['sequence']),
                            'generation_s':max(0.,float(row['generation_s'])-offset),
                            'server_receive_s':max(0.,float(row['server_receive_s'])-offset) if row.get('server_receive_s') else None}
                    except (KeyError,ValueError): continue
                    (self.generated if item['event']=='generated' else self.received).append(item)
        for item in self.generated: item['_time']=item['generation_s']
        for item in self.received: item['_time']=item['server_receive_s'] or 0.
        self.generated.sort(key=lambda x:x['_time']);self.received.sort(key=lambda x:x['_time'])
        summary_paths=sorted(self.folder.glob('ns3-summary-seed*.json'))
        summary_path=summary_paths[-1] if summary_paths else self.folder.parent/'latest.json'
        if summary_path.exists():
            try:self.summary=json.loads(summary_path.read_text())
            except (OSError,json.JSONDecodeError):pass
        self.gen_cursor=0;self.rx_cursor=0;self.offered=defaultdict(set);self.received_ids=defaultdict(set)
        self.latest_gen=defaultdict(float);self.last_age={};self.latest_delay={};self.latest_events=[]
        self.last_clock=-1.;self.ap_by_bed={};self.patient_priority={}
    def setup(self,sim):
        for ward in sim.topology.wards:
            radio=sim.radios[ward.id];code=radio.coverage_code(objective=radio.config.code_objective)
            gains=abs(radio.communication(code))**2; usage=[0.]*len(ward.access_points);ap_ids=list(ward.access_points)
            for pos,bed in enumerate(ward.beds):
                idx=max(range(len(ap_ids)),key=lambda k:float(gains[pos][k])/(1.+usage[k]));usage[idx]+=1
                self.ap_by_bed[bed.id]=ap_ids[idx]
    def advance(self,sim,payload,view):
        clock=min(self.duration,max(0.,sim.time_s));new=[]
        while self.gen_cursor<len(self.generated) and self.generated[self.gen_cursor]['_time']<=clock:
            row=self.generated[self.gen_cursor];self.offered[row['patient_id']].add(row['sequence']);self.gen_cursor+=1
        while self.rx_cursor<len(self.received) and self.received[self.rx_cursor]['_time']<=clock:
            row=self.received[self.rx_cursor];pid=row['patient_id'];seq=row['sequence']
            self.received_ids[pid].add(seq)
            if row['generation_s']>self.latest_gen[pid]:self.latest_gen[pid]=row['generation_s']
            self.latest_delay[pid]=max(0.,row['_time']-row['generation_s'])
            new.append({'time_s':row['_time'],'ward':row['ward'],'bed':row['patient_id'],
                'ap':self.ap_by_bed.get(row['patient_id'],1),'kind':'packet','delivered':True,
                'generation_s':row['generation_s'],'evidence':'recorded ns-3 reception','sequence':seq})
            self.rx_cursor+=1
        if clock>self.last_clock:
            self.latest_events=new;self.last_clock=clock
        else:new=self.latest_events
        telemetry=payload['telemetry'];patients=telemetry.get('patients',[]);ages=[];weights=[];byward=defaultdict(list)
        # The 'animation' view trims patient rows to id/ap/priority/rf_w/dc_w, so ward and
        # priority weight come from the simulation itself (a KeyError here broke the
        # animation page's event stream in replay mode).
        ward_of={bed.id:ward.id for ward in sim.topology.wards for bed in ward.beds}
        for patient in patients:
            pid=patient['id'];aoi=max(0.,clock-self.latest_gen[pid]);patient['aoi_s']=aoi
            patient['offered']=len(self.offered[pid])
            patient['received']=len(self.received_ids[pid])
            patient['goodput_bps']=len(self.received_ids[pid])*1024/max(clock,.05)
            patient['delay_s']=self.latest_delay.get(pid,patient.get('delay_s'))
            ages.append(aoi);weights.append(float(patient.get('priority_weight',sim.config.weights[sim.patients[pid].priority])));byward[patient.get('ward',ward_of[pid])].append(aoi)
        metrics=telemetry.get('metrics',{})
        if ages:
            metrics['mean_aoi_s']=sum(ages)/len(ages);metrics['max_aoi_s']=max(ages)
            metrics['p95_aoi_s']=sorted(ages)[int(.95*(len(ages)-1))]
            metrics['weighted_aoi_s']=sum(a*w for a,w in zip(ages,weights))/max(sum(weights),1e-30)
            metrics['ward_mean_aoi_s']={str(w):sum(v)/len(v) for w,v in byward.items() if v}
            metrics['delivered']=sum(map(len,self.received_ids.values()))
        telemetry['time_s']=clock;telemetry['packet_source']='recorded ns-3 packet events'
        telemetry['rf_energy_source']='live Python model using selected configuration; not ns-3 measurement'
        payload['events']=new if view=='animation' else new[-256:]
        total_generated=sum(map(len,self.offered.values()));total_received=sum(map(len,self.received_ids.values()))
        payload['packet_replay']={'source':'recorded ns-3 event CSV','clock_s':clock,
            'generated':total_generated,'received':total_received,'pdr':total_received/max(1,total_generated),
            'goodput_bps':total_received*1024/max(clock,.05),'events_replayed':self.rx_cursor,
            'events_total':len(self.received),'mac_failed_data_attempts':self.summary.get('mac_failed_data_attempts'),
            'mac_final_data_failures':self.summary.get('mac_final_data_failures'),
            'spectrum_or_controller_feedback':'none; recorded packet run is immutable'}
        payload['controller']='Recorded ns-3 packet replay + live Python RF/energy simulation'
        if clock>=self.duration: payload['replay_complete']=True
        return payload

def find_service(app):
    for route in app.routes:
        endpoint=getattr(route,'endpoint',None)
        for cell in getattr(endpoint,'__closure__',()) or ():
            try:value=cell.cell_contents
            except ValueError:continue
            if isinstance(value,Service):return value
    raise RuntimeError('Could not attach the website adapter to the shared hospital service')

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--config',type=Path,default=ROOT/'config/hospital_v2_selected.json')
    parser.add_argument('--database',type=Path,default=ROOT/'results/website.sqlite3');parser.add_argument('--event-dir',type=Path);parser.add_argument('--live-telemetry',type=Path,default=Path(os.environ['NS3_LIVE_TELEMETRY']) if os.environ.get('NS3_LIVE_TELEMETRY') else None)
    parser.add_argument('--duration',type=float,default=8.);parser.add_argument('--drain-s',type=float,default=.25);args=parser.parse_args()
    settings=HospitalSettings.load(args.config);app=create_app(args.database,settings);service=find_service(app)
    # Serve the two existing website pages with folder-local scripts that label packet replay.
    for route in app.routes:
        if getattr(route,'path',None)=='/assets':route.app=StaticFiles(directory=str(ROOT/'web'))
    tape=Tape(args.event_dir,args.config,args.duration) if args.event_dir else None
    if tape or args.live_telemetry:
        if tape: tape.setup(service.simulation)
        base_payload=service.payload
        def decorated(include_topology=True,view='full'):
            payload=base_payload(include_topology=include_topology,view=view)
            if tape: payload=tape.advance(service.simulation,payload,view)
            if args.live_telemetry and args.live_telemetry.exists():
                try: live=json.loads(args.live_telemetry.read_text())
                except (OSError,json.JSONDecodeError): live={}
                tele=payload.setdefault('telemetry',{});m=tele.setdefault('metrics',{})
                tele['time_s']=live.get('time_s',tele.get('time_s',0.));tele['packet_source']='live ns-3 packet events'
                tele['packet_telemetry_scope']=live.get('telemetry_scope','full selected run')
                tele['rf_energy_source']=live.get('energy_source','separate Python energy ledger')
                if live.get('mean_rx_sinr_linear') is not None: tele['ns3_mean_rx_sinr_linear']=live['mean_rx_sinr_linear']
                for dst,src in [('mean_aoi_s','mean_aoi_s'),('max_aoi_s','maximum_aoi_s'),
                                ('weighted_aoi_s','priority_weighted_aoi_s'),('p95_aoi_s','p95_aoi_s'),
                                ('delivered','received')]:
                    if src in live:m[dst]=live[src]
                patients=tele.get('patients',[]);pm={int(x['id']):x for x in live.get('patient_metrics',[])}
                energy=live.get('battery_metrics',[]);em={int(x['patient_id']):x for x in energy}
                for patient in patients:
                    pid=int(patient['id']);r=pm.get(pid);e=em.get(pid)
                    if r:
                        patient.update({k:r[k] for k in ('mean_aoi_s','peak_aoi_s','offered','received','goodput_bps','current_age_s') if k in r})
                        if r.get('sinr_mean_linear') is not None: patient['sinr']=r['sinr_mean_linear']
                        elif live.get('mean_rx_sinr_linear') is not None: patient['sinr']=live['mean_rx_sinr_linear']
                        patient['aoi_s']=r.get('current_age_s',r.get('mean_aoi_s',patient.get('aoi_s')))
                    if e:
                        patient['battery_j']=e.get('battery_after_j',patient.get('battery_j'))
                        patient['battery_net_j']=e.get('battery_after_j',0.)-e.get('battery_before_j',0.)
                        patient['rf_w']=e.get('rf_received_w',patient.get('rf_w'))
                if view=='animation' and 'events' in live: payload['events']=live.get('events',[])
                payload['packet_replay']={'source':'live ns-3 epoch events','clock_s':live.get('time_s',0.),
                    'generated':live.get('generated',0),'received':live.get('received',0),'pdr':live.get('pdr',0.),
                    'goodput_bps':live.get('goodput_bps',0.),'controller':live.get('controller'),
                    'epoch':live.get('epoch'),'mean_rx_sinr_linear':live.get('mean_rx_sinr_linear'),'rx_sinr_samples':live.get('rx_sinr_samples'),
                    'mac_failed_data_attempts':live.get('mac_failed_data_attempts'),
                    'mac_final_data_failures':live.get('mac_final_data_failures')}
                if live.get('channel_group') is not None:
                    payload['packet_replay']['channel_group']=live['channel_group']
                    payload['packet_replay']['channel_groups']=live.get('channel_groups')
                    payload['packet_replay']['telemetry_scope']=live.get('telemetry_scope')
                if live.get('mode')=='persistent-ns3-controller-in-loop':
                    payload['packet_replay']['source']='live persistent ns-3 packet events'
                    payload['controller']=f"Live persistent ns-3 controller ({live.get('controller','controller')})"
                else:
                    payload['controller']=f"Live ns-3 epoch closed loop ({live.get('controller','controller')})"
            return payload
        service.payload=decorated
        original_context=app.router.lifespan_context
        @asynccontextmanager
        async def lifespan(application):
            async with original_context(application):
                service.running=True
                service.controller=('Recorded ns-3 packet replay + Python energy model' if tape else
                                    'Live ns-3 epoch telemetry overlay + shared Python simulator')
                async def finish():
                    replay_end=args.duration+args.drain_s
                    while service.simulation.time_s<replay_end and service.running:await asyncio.sleep(.1)
                    if service.simulation.time_s>=replay_end:service.running=False;service.revision+=1
                # The recorded tape has a fixed end, so replay stops the shared simulator
                # there. Live closed-loop telemetry has no such end: stopping the shared
                # Python simulator after the replay length (about 25 s of wall time)
                # froze the website controls documented to keep driving it.
                task=asyncio.create_task(finish()) if tape else None
                try:yield
                finally:
                    if task is not None:task.cancel();await asyncio.gather(task,return_exceptions=True)
        app.router.lifespan_context=lifespan
    listeners=[]
    try:
        for port in (8501,8502):
            sock=socket.socket();listeners.append(sock);sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);sock.bind(('127.0.0.1',port));sock.listen(128)
        import uvicorn
        uvicorn.Server(uvicorn.Config(app)).run(sockets=listeners)
    finally:
        for sock in listeners:sock.close()
if __name__=='__main__':main()
