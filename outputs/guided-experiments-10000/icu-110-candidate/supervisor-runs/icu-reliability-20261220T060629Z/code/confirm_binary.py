"""Execute the deployable, uninstrumented candidate using the stock project CLI."""
from common import *
from record import run
check_inputs()
B=D/'association'
controls=read(B/'build.json')
exe=Path(controls['production']['path'])
assert sha(exe)==controls['production']['sha256']
verified=[]
for label,phase,args in [('off','check-standard',[]),('on','dev',['env','HOSPITAL_NS3_EXTRA_ARGS=--associationSlotUs=4000'])]:
    source=B/phase/'ris-head-71001.json'
    target=B/'production'/f'profile-{label}-71001.json'
    argv=read(source.with_suffix('.observer')/'command.json')['argv']
    argv[argv.index('--binary')+1]=str(exe)
    argv[argv.index('--output')+1]=str(target)
    rc=run(f'join-production-{label}',[*args,'.venv/bin/python','-m','hospital_ns3.persistent_hospital',*argv])
    if rc:sys.exit(rc)
    a,b=read(source),read(target)
    important=['generated','received','mac_final_failures','energy','final_ris_codes','ap_changes','priority_weighted_aoi_s','per_patient','deadline_validation']
    assert all(a[key]==b[key] for key in important)
    assert [sha(p) for p in a['packet_event_csv']]==[sha(p) for p in b['packet_event_csv']]
    assert sha(source.with_suffix('.patients.jsonl'))==sha(target.with_suffix('.patients.jsonl'))
    verified.append(dict(profile=label,source=str(source),target=str(target),binary_sha256=sha(exe),
       patient_tick_sha256=sha(target.with_suffix('.patients.jsonl')),
       packet_sha256=[sha(p) for p in b['packet_event_csv']],fields_equal=important,mac_final=b['mac_final_failures'],
       generated=b['generated'],received=b['received']))
save(B/'production/equivalence.json',verified)
print('Verified deployable binary for default and staggered initial scan.')
