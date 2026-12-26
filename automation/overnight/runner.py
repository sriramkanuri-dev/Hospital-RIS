#!/usr/bin/env python3
"""Small persistent, bounded-session Codex task runner."""
import datetime as dt, fcntl, json, os, pathlib, signal, subprocess, sys, time

ROOT = pathlib.Path(__file__).resolve().parents[2]
HERE = pathlib.Path(__file__).resolve().parent
STATE = HERE / 'execution_state.json'
QUEUE = HERE / 'task_queue.json'
HEART = HERE / 'heartbeat.json'
LOG = HERE / 'recovery_log.jsonl'
OUT = pathlib.Path(os.environ.get('OVERNIGHT_OUT', ROOT / 'outputs/overnight-20261222T1959+0530'))
DEADLINE = dt.datetime.fromisoformat('2026-12-23T05:00:00+05:30')
STOP = False

def now(): return dt.datetime.now().astimezone().isoformat(timespec='seconds')
def atomic(path, obj):
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(obj, indent=2)+'\n'); os.replace(tmp, path)
def log(event, **kw):
    with LOG.open('a') as f: f.write(json.dumps({'time':now(),'event':event,**kw})+'\n')
def handler(_s,_f):
    global STOP; STOP=True
def main():
    HERE.mkdir(parents=True, exist_ok=True); OUT.mkdir(parents=True, exist_ok=True)
    lock = open(HERE/'runner.lock','w')
    try: fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError: print('runner already active'); return 2
    signal.signal(signal.SIGTERM, handler); signal.signal(signal.SIGINT, handler)
    tasks=json.loads(QUEUE.read_text())['tasks']; state=json.loads(STATE.read_text())
    log('runner_started',pid=os.getpid(),deadline=DEADLINE.isoformat())
    while not STOP:
        atomic(HEART, {'time':now(),'pid':os.getpid(),'task':state.get('current_task'),'memory':None})
        if dt.datetime.now().astimezone() >= DEADLINE: log('deadline'); break
        done={k for k,v in state['tasks'].items() if v['status']=='PASSED'}
        eligible=next((t for t in tasks if state['tasks'][t['id']]['status'] in ('PENDING','INTERRUPTED','RETRYING') and set(t.get('depends',[])) <= done),None)
        if not eligible:
            pending=[v['status'] for v in state['tasks'].values() if v['status'] in ('PENDING','INTERRUPTED','RETRYING')]
            if not pending: break
            log('no_eligible_task'); time.sleep(10); continue
        tid=eligible['id']; item=state['tasks'][tid]; item.update(status='RUNNING',attempt=item.get('attempt',0)+1,start_time=now(),stage='codex_exec'); state['current_task']=tid; atomic(STATE,state)
        prompt=f"Read {HERE/'recovery_prompt.md'} and task state. Execute only task {tid}: {eligible['prompt']}\nUpdate execution_state.json for evidence and outcome. Preserve historical files; write new evidence under {OUT}. Do not claim unverified results."
        codex=os.environ.get('OVERNIGHT_CODEX','codex')
        cmd=[codex,'exec','--cd',str(ROOT),'--ask-for-approval','never','-c','model_reasoning_effort=medium','--json',prompt]
        log('session_start',task=tid,attempt=item['attempt'],command=cmd)
        with (OUT/f'{tid}-attempt{item["attempt"]}.jsonl').open('w') as output:
            try: rc=subprocess.run(cmd,stdout=output,stderr=subprocess.STDOUT,timeout=max(60,(DEADLINE-dt.datetime.now().astimezone()).total_seconds())).returncode
            except subprocess.TimeoutExpired: rc=124
        item['exit_code']=rc; item['end_time']=now(); item['stage']='returned'
        # Codex must explicitly persist the task result. A clean exit alone is not a pass.
        current=json.loads(STATE.read_text()); item=current['tasks'][tid]
        if item.get('status')=='RUNNING':
            item['status']='RETRYING' if item.get('attempt',0)<3 else 'BLOCKED'; item['error']=f'Codex exited {rc} without verified terminal task state'; item['next_recovery_action']='Inspect attempt log and resume task' 
        item['exit_code']=rc; current['current_task']=None; atomic(STATE,current); state=current
        log('session_end',task=tid,exit_code=rc,status=item['status'])
        time.sleep(2)
    state=json.loads(STATE.read_text()); state['runner_status']='STOPPED'; state['stopped_at']=now(); atomic(STATE,state)
    (OUT/'MORNING_SUMMARY.md').write_text('# Overnight runner summary\n\nGenerated '+now()+'\n\n'+''.join(f"- {k}: {v['status']} (attempts {v.get('attempt',0)})\\n" for k,v in state['tasks'].items()))
    log('runner_stopped',pid=os.getpid()); return 0
if __name__=='__main__': sys.exit(main())
