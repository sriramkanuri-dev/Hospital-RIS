#!/usr/bin/env python3
"""Continue only pending cases of the signed held-out campaign.

Each case is an independent process with its own output paths and temporary
ns-3 geometry directory. Up to four cases (12 ns-3 channel-group processes on
16 cores) run concurrently; the signed scenario.py, inputs, seeds, durations and
arms are unchanged. The campaign lock prevents concurrent batch launches.
"""
from __future__ import annotations
import concurrent.futures as cf
import datetime
import fcntl
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path.cwd()
D = ROOT / 'outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/icu-reliability-20261220T060629Z'
sys.path.insert(0, str(D / 'code'))
from record import run  # noqa: E402
from common import read, sha  # noqa: E402

WORKERS = 4

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def complete(key, manifest_path, out_path):
    if not manifest_path.is_file():
        return False
    info = read(manifest_path)
    assert info['exit_code'] == 0, (key, info['exit_code'])
    assert sha(info['log']) == info['sha256'], key
    assert out_path.is_file(), key
    return True

def execute(case):
    key, arm, seed, seconds = case
    manifest = D / 'logs' / f'{key}.json'
    out = D / 'held' / f'{arm}-{seed}.json'
    if complete(key, manifest, out):
        return key, 'already-complete', None
    t0 = time.monotonic()
    print(f'START {key} {now()}', flush=True)
    code = run(key, ['.venv/bin/python', str(D / 'code/scenario.py'),
                     'held', arm, str(seed), str(seconds)], display=False)
    elapsed = time.monotonic() - t0
    if code:
        print(f'FAIL {key} code={code} elapsed={elapsed:.1f}s {now()}', flush=True)
        return key, 'failed', code
    assert complete(key, manifest, out), key
    payload = read(out)
    icu = [p for p in payload['per_patient'] if p['ward'] == 11]
    summary = {
        'key': key, 'generated': payload['generated'], 'received': payload['received'],
        'mac_final_failures': payload['mac_final_failures'],
        'icu_peak_ms': max(p['peak_aoi_s'] for p in icu) * 1e3,
        'priority_weighted_aoi_s': payload['priority_weighted_aoi_s'],
        'energy_spent_j': payload['energy']['spent_j'],
    }
    print(f'DONE {key} elapsed={elapsed:.1f}s {json.dumps(summary, sort_keys=True)} {now()}', flush=True)
    return key, 'complete', 0

def main():
    selection = read(D / 'promotion.json')
    protocol = read(D / 'protocol.json')
    assert selection['promoted'] and selection['phase'] == 'development -> held-out only'
    assert not sys.argv[1:], 'no arm override is allowed for the signed campaign'
    assert sha(D / 'protocol.json') == selection['protocol_sha256']
    arms = selection['held_arms']
    seeds = protocol['held_out']['seeds']
    seconds = protocol['held_out']['seconds']
    assert arms and len(set(arms)) == len(arms)
    cases = [(f'held-{arm}-{seed}', arm, seed, seconds)
             for seed in seeds for arm in arms if arm in selection['held_arms']]
    assert len(cases) == 90
    pending = [c for c in cases
               if not complete(c[0], D / 'logs' / f'{c[0]}.json', D / 'held' / f'{c[1]}-{c[2]}.json')]
    print(f'campaign cases={len(cases)} complete={len(cases)-len(pending)} pending={len(pending)} '
          f'workers={WORKERS} started={now()}', flush=True)
    with (D / 'batch.lock').open('a') as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        with cf.ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futures = [pool.submit(execute, c) for c in pending]
            failures = []
            for fut in cf.as_completed(futures):
                key, status, code = fut.result()
                if status not in ('complete', 'already-complete'):
                    failures.append((key, code))
        finished = sum(complete(c[0], D / 'logs' / f'{c[0]}.json', D / 'held' / f'{c[1]}-{c[2]}.json')
                       for c in cases)
        print(f'FINISHED complete={finished}/{len(cases)} failures={failures} at={now()}', flush=True)
        if failures or finished != len(cases):
            return 1
    return 0

if __name__ == '__main__':
    sys.exit(main())
