"""Apply existing controller-validation scoring, using only new arm labels. Lock selection before held-out."""
from common import *
from record import run
import statistics as st,gzip,datetime,re,difflib
check_inputs()
prot=read(D/'protocol.json')
assert sha(V/'gate.py')==prot['protected_gate_implementation']
assert not (D/'held').exists()
assert not (D/'promotion.json').exists()
def controls(arm,seed):
    with gzip.open(D/f'dev/{arm}-{seed}.observer/control.jsonl.gz','rt') as f:return [json.loads(l) for l in f]
arms=['heuristic','frozen','hybrid7','frozen-reset','geo-stable','geo-balanced','geo-sinr','ris-head']
for arm in arms:
    for seed in DEV:
        ident=read(D/f'dev/{arm}-{seed}.observer/command.json')
        assert ident['runner_sha256']==sha(D/'code/scenario.py') and ident['protocol_sha256']==sha(D/'protocol.json')
        assert ident['config_sha256']==sha(CFG) and ident['seconds']==60 and ident['observer_sha256']==sha(TRACE)
        raw=read(D/f'dev/{arm}-{seed}.json')
        if arm!='heuristic':
            assert raw['mahdrl_rate_allocation']==raw['mahdrl_ap_activation']=='on'
        assert raw['duration_s']==60 and len(raw['per_patient'])==110 and raw['seed']==seed
        assert raw['channel_groups']==3 and raw['sampling_profile']=='priority-adaptive' and raw['server_arp_prefilled']
        assert raw['energy']['battery_initial_total_j']==5500 and abs(raw['energy']['residual_j'])<1e-6
        if arm=='ris-head':assert ident['checkpoint_sha256']==sha(C/'ris-head.pt')==read(C/'training-audit.json')['checkpoint']['sha256']
comparison=D/'dev/comparison.json'
assert not comparison.exists()
assert run('legacy-compare',['.venv/bin/python',V/'compare.py',D/'dev',CFG,','.join(arms),','.join(map(str,DEV))],False)==0
source=(V/'gate.py').read_text()
old='("cand-best", "cand-latest", "frozen-best", "frozen-latest")'
assert source.count(old)==1
new=source.replace(old,repr(tuple(arms[1:])))
(D/'code/gate-new-labels.py').write_text(new)
(D/'audit/gate-labels.patch').write_text(''.join(difflib.unified_diff(source.splitlines(True),new.splitlines(True),'original gate','new labels')))
assert run('legacy-gate',['.venv/bin/python',D/'code/gate-new-labels.py',D],False)==0
gate=read(D/'gate.json')
c=read(comparison)['arms']
for m in ('hospital_pdr','icu_pdr','mac_final_failures','max_icu_peak_aoi_ms','weighted_aoi_ms','energy_spent_j'):
    assert gate['heuristic'][m]==read(V/'gate.json')['heuristic'][m],m
rules={}
for comparator in ('heuristic','geo-balanced','geo-stable','geo-sinr'):
    h=c[comparator]['mean'];results={}
    for arm in ['frozen','hybrid7','frozen-reset','ris-head']:
        m=c[arm]['mean']
        checks=dict(max_icu_aoi_below_500ms=max(v['max_icu_peak_aoi_ms'] for v in c[arm]['runs'])<500.,
             mac_final_failures_within_110pct=m['mac_final_failures']<=1.1*h['mac_final_failures'],
             hospital_pdr_not_below_heuristic=m['hospital_pdr']>=h['hospital_pdr'],
             icu_pdr_not_below_heuristic=m['icu_pdr']>=h['icu_pdr'])
        if comparator=='heuristic':assert checks==gate['candidates'][arm]['checks']
        results[arm]=dict(checks=checks,pass_all=all(checks.values()))
    rules[comparator]=dict(mac_limit=1.1*h['mac_final_failures'],results=results)
assert not gate['candidates']['frozen']['promoted']
assert gate['candidates']['ris-head']['promoted'] and all(ref['results']['ris-head']['pass_all'] for ref in rules.values())
matches=[]
for seed in DEV:
    target=controls('ris-head',seed)
    assert all(x['action']['ris_codes']=={str(i):7 for i in range(1,12)} and all(c['code']==7 for c in x['choices'].values()) for x in target)
    for arm in ['geo-stable','geo-balanced','geo-sinr','hybrid7']:
        other=controls(arm,seed)
        assert len(target)==len(other)==60
        identical=lambda field:all(a[field]==b[field] for a,b in zip(target,other,strict=True))
        assert identical('priorities') and identical('initial')
        m=dict(seed=seed,comparator=arm,same_priorities=identical('priorities'),same_initial=identical('initial'),
           same_executed_actions=identical('action'),same_entering_ap_state=identical('on_entry_ap'),same_decision_fields=identical('choices'))
        left,right=[read(D/f'dev/{label}-{seed}.json') for label in ['ris-head',arm]]
        m['all_packet_csv_identical']=[sha(p) for p in left['packet_event_csv']]==[sha(p) for p in right['packet_event_csv']]
        m['all_patient_outcomes_identical']=left['per_patient']==right['per_patient']
        matches.append(m)
write_csv(D/'dev/action-comparison.csv',matches)
# Audit for historical use of reserved seed numbers. Restrict to experiment metadata and filenames.
test_ids=set(prot['held_out']['seeds'])
pattern=re.compile(r'(?<!\d)('+'|'.join(str(s) for s in test_ids)+r')(?!\d)')
count=0;files=0;hits=[]
for path in O.rglob('*'):
    if D in path.parents or C in path.parents or not path.is_file():continue
    count+=1
    if pattern.search(path.name):hits.append(str(path))
    if path.suffix not in {'.json','.md','.txt'} or path.stat().st_size>1000000:continue
    files+=1
    text=path.read_text(errors='ignore')
    if re.search(r'(?i)\bseed(?:s)?["\s:_=-]*'+pattern.pattern,text):hits.append(str(path))
assert not hits,hits
save(D/'audit/reserved-seed-check.json',dict(prior_run_files=count,metadata_files_under_1MB=files,hits=hits,
    reserved=sorted(test_ids),scope='Original run filenames and explicit seed fields in JSON, Markdown and text metadata, excluding this study. Deterministically drawn before development.'))
held=['ris-head','geo-stable','geo-balanced']
if not all(x['same_executed_actions'] for x in matches if x['comparator']=='geo-sinr'):held.append('geo-sinr')
decision=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),promoted=True,phase='development -> held-out only',cohort_id=D.name,
    decision='Isolated two-row RIS correction selected per recorded ordering. The full-hook heuristics are retained. Ties provide no superiority evidence.',
    controller='ris-head',classification='geometry-prior hybrid with learned RIS head',
    checkpoint=str(C/'ris-head.pt'),controller_sha256=sha(C/'ris-head.pt'),config=str(CFG),config_sha256=sha(CFG),
    protocol_sha256=sha(D/'protocol.json'),runner_sha256=sha(D/'code/scenario.py'),observer_sha256=sha(TRACE),
    original_gate_sha256=sha(V/'gate.py'),gate_sha256=sha(D/'gate.json'),dev_summary_sha256=sha(comparison),
    tested_refs=rules,held_arms=held,held_seed_count=len(test_ids),held_seconds=prot['held_out']['seconds'],
    additional_statistics='Also report historical three-endpoint Holm-adjusted paired signed-rank sensitivity for ties. No change to registered superiority requirements.',
    flags=['--controller','mahdrl','--checkpoint',str(C/'ris-head.pt'),'--mahdrl-rate-allocation','on','--mahdrl-ap-activation','on','--ris-policy','controller'],
    caveat='Static ICU qualification only. Neither MAHDRL superiority nor six-hour validation follows from this gate.')
save(D/'promotion.json',decision)
(D/'promotion.sha256').write_text(f"{sha(D/'promotion.json')}  {D}/promotion.json\n")
print('Selection',decision['controller'],decision['classification'],decision['held_arms'])
print('Gate check',gate['candidates']['ris-head'])
print('Fresh seed check',count,files,hits)
print('Promotion SHA256',sha(D/'promotion.json'))
