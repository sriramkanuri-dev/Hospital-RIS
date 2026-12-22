"""Non-service (historical admission) runs must be identical with the before/after binaries.
Usage (root): PYTHONPATH='NS-3 Simulation/src:NS-3 Simulation/tests:.' .venv/bin/python nonservice_identity.py <out-dir>"""
import hashlib, json, sys
from pathlib import Path
from wardrl.hospital.settings import HospitalSettings
from hospital_ns3.ns3_adapter import run_channel_plan
from _action_fixture import BASE_CONFIG
O = Path(sys.argv[1]); res = {}
for label in ('before', 'after'):
    for seed in (48201, 95607):
        out = O / 'nonservice-identity' / f'{label}-{seed}'
        r = run_channel_plan('identity', 1, 'reflected', -1, 'pi4', seed, 6., .05, False, O / f'{label}-hospital-ns3',
                             HospitalSettings.load(BASE_CONFIG), packet_event_dir=out / 'events', stagger_fraction=0.,
                             control_callback=lambda st, _c: {}, control_interval=.05, server_arp_prefill=True, test_drop_first=1)
        (out / 'result.json').write_text(json.dumps(r, indent=1, sort_keys=True))
        ev = b''.join(p.read_bytes() for p in sorted((out / 'events').glob('*.csv')))
        res[(label, seed)] = (hashlib.sha256((out / 'result.json').read_bytes()).hexdigest(), hashlib.sha256(ev).hexdigest(), r['generated'], r['received'])
summary = {f'{s}': dict(before=res[('before', s)], after=res[('after', s)], identical=res[('before', s)] == res[('after', s)]) for s in (48201, 95607)}
(O / 'nonservice-identity' / 'summary.json').write_text(json.dumps(summary, indent=1)); print(json.dumps(summary, indent=1))
