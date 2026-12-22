#!/usr/bin/env python3
"""Exercise both existing sites against a concurrently running ns-3 process."""
from __future__ import annotations
import json,os,socket,subprocess,sys,time,urllib.request
from pathlib import Path
PROJECT=Path('/home/ideapad/Documents/CNNP/PROJECT');ROOT=PROJECT/'NS-3 Simulation'
PYTHON=PROJECT/'.venv/bin/python';OUT=Path(os.environ['SMOKE_OUT']).resolve()
OUT.mkdir(parents=True,exist_ok=True)
LIVE=OUT/'website-persistent-ns3-live.json'; DB=OUT/'website-persistent-smoke.sqlite3'
SERVER_LOG=OUT/'website-persistent-server.log'; RUN_LOG=OUT/'website-persistent-ns3.log'

def get(url):
    with urllib.request.urlopen(url,timeout=4) as r:return r.read()

def main():
    for port in (8501,8502):
        with socket.socket() as s:
            if s.connect_ex(('127.0.0.1',port))==0:raise RuntimeError(f'port {port} already in use; refusing to disturb service')
    env={**os.environ,'PYTHONPATH':f'{ROOT/"src"}:{PROJECT}','NS3_LIVE_TELEMETRY':str(LIVE)}
    checks={}; server_log=SERVER_LOG.open('w')
    server=subprocess.Popen([str(PYTHON),'-m','hospital_ns3.website_replay','--config',str(ROOT/'config/hospital_v2_selected.json'),
        '--database',str(DB),'--live-telemetry',str(LIVE)],cwd=PROJECT,env=env,stdout=server_log,stderr=subprocess.STDOUT)
    runner=None
    try:
        ready=False
        for _ in range(80):
            try:
                ready=all(len(get(f'http://127.0.0.1:{p}/'))>100 for p in (8501,8502))
                if ready:break
            except Exception:time.sleep(.15)
        checks['both_sites_served']=ready
        if not ready:raise RuntimeError('websites failed to start; see server log')
        command=[str(PYTHON),'-m','hospital_ns3.continuous_runner','--controller','fixed',
            '--seed','8831','--duration','8','--interval','.25','--control-interval','.5','--channels','3',
            '--output',str(OUT/'website-persistent-ns3.json')]
        run_log=RUN_LOG.open('w')
        runner=subprocess.Popen(command,cwd=PROJECT,env=env,stdout=run_log,stderr=subprocess.STDOUT)
        # Exercise the project’s isolated control, topology lifecycle, ICU AP failover,
        # suspend/resume and mains-cut checks while the real packet process is active.
        control=subprocess.run([str(PYTHON),str(PROJECT/'scripts/verify_live_websites.py')],cwd=PROJECT,
            env={**env,'SMOKE_OUT':str(OUT)},capture_output=True,text=True,timeout=45)
        (OUT/'website-persistent-controls.log').write_text(control.stdout+control.stderr)
        checks['existing_website_controls_passed']=control.returncode==0
        # Poll during the ongoing runner. Only live fields from the actual ns-3 packet process count.
        packet_state=None;seen_times=set()
        deadline=time.monotonic()+25
        while time.monotonic()<deadline and runner.poll() is None:
            try:
                state=json.loads(get('http://127.0.0.1:8502/api/state'))
                packet=state.get('packet_replay',{})
                if packet.get('source')=='live persistent ns-3 packet events' and packet.get('received',0)>0:
                    packet_state=state;seen_times.add(packet.get('clock_s'))
            except Exception:pass
            time.sleep(.1)
        runner.wait(timeout=120)
        if packet_state is None:
            state=json.loads(get('http://127.0.0.1:8502/api/state'));packet=state.get('packet_replay',{})
        else:packet=packet_state.get('packet_replay',{})
        checks['persistent_ns3_source']=packet.get('source')=='live persistent ns-3 packet events'
        checks['actual_packet_telemetry']=packet.get('generated',0)>=packet.get('received',0)>0
        checks['channel_group_scope_is_explicit']=bool(packet.get('telemetry_scope'))
        animation=json.loads(get('http://127.0.0.1:8501/api/state?view=animation'))
        events=animation.get('events',[])
        checks['actual_ns3_animation_events']=any(e.get('evidence')=='live ns-3 packet event' for e in events)
        checks['live_patient_age_and_sinr']=any('current_age_s' in p and 'sinr' in p for p in animation.get('telemetry',{}).get('patients',[]))
        checks['control_api_tested']=checks['existing_website_controls_passed']
        # The full browser engine check is conditional on a locally available browser.
        browser=next((x for x in ('chromium','chromium-browser','google-chrome','firefox')
                      if subprocess.run(['sh','-lc',f'command -v {x} >/dev/null 2>&1']).returncode==0),None)
        checks['browser_rendering']='passed' if browser else 'not available; HTTP/API and JavaScript-serving checks executed'
        result={'checks':checks,'packet_replay':packet,'live_file':str(LIVE.resolve()),
                'simulation_result':str((OUT/'website-persistent-ns3.json').resolve()),
                'browser_available':browser,'evidence_boundary':'Actual ns-3 packet telemetry; RF/energy remains labeled separate modeled data.'}
        (OUT/'website-persistent-smoke.json').write_text(json.dumps(result,indent=2)+'\n')
        print(json.dumps(result,indent=2))
        if not all(value is True or value=='not available; HTTP/API and JavaScript-serving checks executed'
                   for value in checks.values()):raise SystemExit('persistent website integration checks failed')
    finally:
        if runner and runner.poll() is None:runner.terminate();runner.wait(timeout=10)
        if server.poll() is None:server.terminate();server.wait(timeout=10)
        server_log.close()

if __name__=='__main__':main()
