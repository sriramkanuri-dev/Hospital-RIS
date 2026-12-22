"""One batch, sequential independent cases. Skip only verified completed cases. Refuse to replace interrupted work."""
from common import *
from record import run
import fcntl,shutil
phase=sys.argv[1]
if phase=='dev':
    seeds=DEV
    seconds=60
    arms=sys.argv[2:]
elif phase=='held':
    selection=read(D/'promotion.json')
    assert selection['promoted'] and not sys.argv[2:]
    seeds=read(D/'protocol.json')['held_out']['seeds']
    seconds=read(D/'protocol.json')['held_out']['seconds']
    arms=selection['held_arms']
else:raise ValueError(phase)
assert arms and len(set(arms))==len(arms)
with (D/'batch.lock').open('a') as lock:
    fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    for seed in seeds:
        for arm in arms:
            key=f'{phase}-{arm}-{seed}'
            manifest=D/'logs'/f'{key}.json'
            if manifest.exists() and read(manifest)['exit_code']!=0:
                # One import-time failure was logged before ns-3 started. Preserve that diagnostic.
                assert not (D/phase/f'{arm}-{seed}.observer').exists()
                key+='-retry'
                manifest=D/'logs'/f'{key}.json'
            if manifest.exists():
                info=read(manifest)
                assert info['exit_code']==0 and sha(info['log'])==info['sha256']
                assert (D/phase/f'{arm}-{seed}.json').is_file()
                print('Already complete',key,flush=True)
                continue
            assert shutil.disk_usage('.').free>8*1024**3
            code=run(key,['.venv/bin/python',D/'code/scenario.py',phase,arm,seed,seconds],display=False)
            if code:sys.exit(code)
            payload=read(D/phase/f'{arm}-{seed}.json')
            print(payload['generated'],payload['received'],payload['mac_final_failures'],max(p['peak_aoi_s'] for p in payload['per_patient'] if p['ward']==11),flush=True)
