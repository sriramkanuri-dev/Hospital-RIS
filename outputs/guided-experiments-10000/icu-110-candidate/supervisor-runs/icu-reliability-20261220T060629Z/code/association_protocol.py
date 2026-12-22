"""Independent, bounded startup engineering study. Read only D1 development traces for the rationale."""
from common import *
import datetime,statistics
check_inputs()
B=D/'association'
BA=C/'association'
B.mkdir(exist_ok=False)
BA.mkdir(exist_ok=False)
for sub in ('code','tracing','logs','audit','analysis'):(B/sub).mkdir()
dev=[read(D/f'analysis/dev/ris-head-{s}/audit.json') for s in DEV]
mgmt=sum(x['mac_final_assoc_req'] for x in dev)
allmac=sum(x['mac_final'] for x in dev)
assert mgmt==91 and allmac==92
supplement=list(range(27847100,27847112))
held=sorted({1000000000+int(hashlib.sha256((D.name+'|passive-registration|'+str(i)).encode()).hexdigest()[:8],16)%900000000 for i in range(48)})
existing=read(D/'protocol.json')
assert len(held)==48 and not (set(held)|set(supplement))&(set(DEV)|set(existing['held_out']['seeds']))
profile=dict(name='initial-passive-scan-4ms',mechanism='Passive beacon scan dwell until first association only. Preserve normal scanning upon subsequent losses.',
    attribute='ns3::StaWifiMac::WaitBeaconTimeout',base_us=120000,slot_us=4000,formula='initial dwell_us = 120000 + 4000 * ((17 * station_index + 7) mod channel_station_count)',
    assignment='permutation independent of patient priority, outcomes, seed, geography and learning; groups of 40, 40, 30. No traffic rescheduling.',
    rationale='One deterministic nonoverlapping nominal start every 4 ms per channel. At most 156 ms extra passive scan time within the original one-second initialization. Medium contention, timeouts, beacons and replies remain simulated. These are request opportunities, not scheduled deliveries.',
    cli='--associationSlotUs=4000',configuration_sha256=sha(CFG),checkpoint_sha256=sha(C/'ris-head.pt'))
save(BA/'access-profile.json',profile)
prot=dict(cohort_id=D.name+'-initial-association',utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
  source='Verified development results for original schedule only. No held-out observations used as input or selection criterion. A separate study with disjoint new test seeds, no change to the original locked experiment.',
  motivation=dict(seeds=DEV,mac_final=allmac,association_requests=mgmt,icu_management=sum(x['icu_mac_final_assoc_req'] for x in dev),
       before_associated=sum(x['pre_first_assoc_gen'] for x in dev),worst_hospital_peak_ms=max(x['hospital_peak_ms'] for x in dev),
       rows_sha256=[sha(D/f'analysis/dev/ris-head-{s}/audit.json') for s in DEV]),
  implementation='One fixed startup profile, no sweep, no learning, no waiting for joins before generating traffic. Same standard 1s pre-traffic window, 0.9 phase, constant-rate Wi-Fi settings, beacons, target AP, ARP, retries, charger, sampling controls, no NS-3 global attribute overrides. Only asymmetric initial passive scan dwell changes. No RIS or policy refit. No seed exclusions.',
  assumptions='Initial commissioning has a stable station index per channel. The existing ledger charges TX frames, sensing, sleep, data, and retries. It omits extra passive scan receiver power. Report a separate modeled sensitivity using configured active-minus-sleep power, without modifying the acceptance ledger.',
  access_profile=profile,access_profile_sha256=sha(BA/'access-profile.json'),checkpoint=str(C/'ris-head.pt'),
  config=str(CFG),config_sha256=sha(CFG),original_gate_sha256=sha(V/'gate.py'),fixed=existing['fixed'],
  development=dict(seeds=DEV,seconds=60,comparators=['heuristic','geo-stable','geo-balanced','geo-sinr'],
    rule=existing['development']['promotion'],
    extra_seeds=supplement,extra_seconds=60,extra_arms=['unchanged schedule with ris-head','4 ms schedule with ris-head'],
    extra_gate='Require at least 50% fewer total association-request failures, fewer offers before first association, no extra ICU losses, and max ICU peak < 500 ms on the 12 additional development seeds, on top of the identical promotion checks against both unchanged and profile-matched heuristics.',
    selection='Preselect the new MAC profile for downstream ICU qualification only if both the original and matched development gates pass and the extra safeguards above pass. Otherwise keep it exploratory. No delay retuning. Held-out failures remain failures and never become development data.'),
  held_out=dict(**(existing['held_out']|dict(seeds=held,seconds=300,required='Only after fresh development gate. One frozen hybrid with startup profile vs matched geo-stable and geo-balanced, also geo-sinr if its execution differs on development. No reuse or pooling with the separate original timing cohort.'))),
  tail_analysis='For each ICU patient pool 48 x 300 seconds across independent seeds and add Bonferroni-adjusted exact packet-level lower limits. Report separate cluster dependence limitations. No 6h claim.')
save(B/'protocol.json',prot)
print('Association study',sha(B/'protocol.json'),B/'protocol.json')
print('Association schedule',sha(BA/'access-profile.json'))
print('Opt-in join timing only. Original registered run unchanged.')
