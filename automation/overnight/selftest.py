#!/usr/bin/env python3
"""Harmless tests of continuation, retry, persisted state and duplicate lock."""
import json, os, pathlib, subprocess, sys, tempfile, time

src=pathlib.Path(__file__).resolve().parent
runner=(src/'runner.py').read_text()
with tempfile.TemporaryDirectory(prefix='overnight-selftest-') as td:
    root=pathlib.Path(td); d=root/'automation/overnight'; d.mkdir(parents=True)
    # Isolated runner copy uses test queue/state/output and injected harmless codex.
    (d/'runner.py').write_text(runner.replace("ROOT = pathlib.Path(__file__).resolve().parents[2]",f"ROOT = pathlib.Path({str(root)!r})"))
    (d/'recovery_prompt.md').write_text('test prompt')
    tasks=[{'id':'A','depends':[],'prompt':'first'},{'id':'B','depends':['A'],'prompt':'second'}]
    (d/'task_queue.json').write_text(json.dumps({'tasks':tasks}))
    state={'tasks':{x['id']:{'status':'PENDING','attempt':0} for x in tasks},'current_task':None}
    (d/'execution_state.json').write_text(json.dumps(state)); (d/'recovery_log.jsonl').touch()
    (d/'stub.py').write_text("#!/usr/bin/env python3\nimport json,os,pathlib,sys,time\ns=json.loads(pathlib.Path(os.environ['STATE_FILE']).read_text()); task=s['current_task']; p=pathlib.Path(os.environ['TEST_COUNT']+'-'+task); n=int(p.read_text()) if p.exists() else 0; p.write_text(str(n+1)); time.sleep(.15)\nif n>0:\n s['tasks'][task]['status']='PASSED'; s['tasks'][task]['checkpoint']='stub'; pathlib.Path(os.environ['STATE_FILE']).write_text(json.dumps(s))\nsys.exit(1 if n==0 else 0)\n")
    env=os.environ.copy(); env.update(OVERNIGHT_CODEX=sys.executable,OVERNIGHT_OUT=str(root/'out'),TEST_COUNT=str(root/'count'))
    # Wrapper interface expected by runner: python executable receives 'exec ...'; use shell wrapper.
    wrapper=root/'codex'; wrapper.write_text(f'#!/bin/sh\nexec {sys.executable} {d}/stub.py "$@"\n'); wrapper.chmod(0o755); env['OVERNIGHT_CODEX']=str(wrapper)
    # Stub marks the current task passed only on successful invocation.
    env['STATE_FILE']=str(d/'execution_state.json')
    p=subprocess.run([sys.executable,str(d/'runner.py')],env=env,timeout=12,capture_output=True,text=True)
    final=json.loads((d/'execution_state.json').read_text())
    assert p.returncode==0 and all(final['tasks'][x]['status']=='PASSED' for x in ('A','B')), (p.stdout,p.stderr,final)
    assert final['tasks']['A']['attempt']==2 and final['tasks']['B']['attempt']==2, final
    assert len((d/'recovery_log.jsonl').read_text().splitlines())>=6
    # duplicate lock: hold runner lock and confirm second runner exits 2.
    lock=open(d/'runner.lock','w'); import fcntl; fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    p2=subprocess.run([sys.executable,str(d/'runner.py')],env=env,capture_output=True,text=True)
    assert p2.returncode==2 and 'already active' in p2.stdout
print('PASS: dependency continuation after normal exit; retry after simulated failure; persistent state/checkpoints; bounded retry; duplicate lock')
