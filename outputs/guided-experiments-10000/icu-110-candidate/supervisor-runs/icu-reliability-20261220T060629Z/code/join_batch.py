"""Independent MAC engineering study. No fresh seed allowed before both development gates."""
from common import *
from record import run
import fcntl,shutil
B=D/'association'
p=read(B/'protocol.json')
mode=sys.argv[1]
if mode=='dev':
    jobs=[('check-standard','ris-head',71001,60)]
    jobs.extend(('dev',a,s,60) for s in DEV for a in ['ris-head',*p['development']['comparators']])
    jobs.extend((phase,'ris-head',s,60) for s in p['development']['extra_seeds'] for phase in ('standard','spaced'))
elif mode=='held':
    decision=read(B/'promotion.json')
    assert decision['promoted'] and sha(B/'promotion.json')==(B/'promotion.sha256').read_text().split()[0]
    jobs=[('held',a,s,p['held_out']['seconds']) for s in p['held_out']['seeds'] for a in decision['held_arms']]
else:raise ValueError(mode)
with (B/'study.lock').open('a') as lock:
    fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    print('Separate association study case count',len(jobs),flush=True)
    assert len(set(jobs))==len(jobs)
    for phase,arm,seed,seconds in jobs:
        key=f'join-{phase}-{arm}-{seed}'
        stem=B/phase/f'{arm}-{seed}'
        meta=D/'logs'/(key+'.json')
        if meta.exists():
            item=read(meta)
            assert item['exit_code']==0 and sha(item['log'])==item['sha256'] and stem.with_suffix('.json').exists()
            print('Already complete',key,flush=True)
            continue
        assert shutil.disk_usage('.').free>9*1024**3
        rc=run(key,['.venv/bin/python',D/'code/join_scenario.py',phase,arm,seed,seconds],display=False)
        if rc:sys.exit(rc)
        payload=read(stem.with_suffix('.json'))
        print(phase,arm,seed,payload['generated'],payload['received'],payload['mac_final_failures'],max(p['peak_aoi_s'] for p in payload['per_patient'] if p['ward']==11),flush=True)
        if phase=='check-standard':
            ref=read(D/'dev/ris-head-71001.json')
            assert ref['per_patient']==payload['per_patient'] and ref['energy']==payload['energy']
            assert [sha(p) for p in ref['packet_event_csv']]==[sha(p) for p in payload['packet_event_csv']]
            print('Opt-out verified. Identical packet files, patient outcomes and energy.',flush=True)
