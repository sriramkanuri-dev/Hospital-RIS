"""Matched single-ward tests under ns-3. Only ward 11 gets 7 (or only ward 11 stays on 6)."""
from scenario import *
from record import run as record
if __name__=='__main__':
    if len(sys.argv)==1:
        for seed in DEV:
            for name in ['icu7-only','icu6-only']:
                rc=record(f'check-{name}-{seed}',['.venv/bin/python',D/'code/icu_only.py',name,seed],display=False)
                if rc:sys.exit(rc)
    else:
        name,seed=sys.argv[1:]
        assert name in ('icu7-only','icu6-only')
        phase='check-'+name
        codes={i:(7 if ((i==11)==(name=='icu7-only')) else 6) for i in range(1,12)}
        save(D/phase/f'intervention-{seed}.json',dict(ward_overrides=codes,controller='frozen (hybrid) with explicit one-factor counterfactual at the RIS action hook',wrapper_sha256=sha(__file__)))
        ph.selected_ris_code=lambda policy,learned_code,radio,propagation:codes[radio.ward.id]
        run(phase,'frozen',int(seed),60,D/phase)
