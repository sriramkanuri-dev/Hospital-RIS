from common import *
check_inputs()
# Deterministic, high-numbered independent test set. Never use it in selection.
held=sorted({50000000+int(hashlib.sha256((D.name+'|icu|'+str(i)).encode()).hexdigest()[:8],16)%900000000 for i in range(30)})
assert len(held)==30 and not set(DEV)&set(held)
protocol=dict(registered_utc=__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat(),
  task='icu-reliability',cohort_id=D.name,config=str(CFG),config_sha256=sha(CFG),warm_start=str(ORIG),warm_start_sha256=sha(ORIG),
  protected_gate_implementation=sha(V/'gate.py'),criteria_sha256=sha(D/'audit/criteria.json'),
  fixed=dict(beds=110,wards=11,icu_ward=11,icu_patients=list(range(101,111)),mode='reflected',channels=3,charger='off',
    battery_j=50,server_arp_prefill=True,interval_s=.25,control_interval_s=1,sampling='priority-adaptive',
    sampling_scale=1,control='receiver-aware TPC, -82 dBm floor +3 dB margin, 0.9 stagger, no ns-3 attribute changes',
    load='identical configured timers, exogenous initial priorities, adaptive trigger/cooldown/backpressure, original timestamps, including startup and transitions; explicitly check per-patient generation differences. Never reward fewer samples.',
    time='first generation t=1+phase, last allowed before 1+duration, stop at 1+duration+0.25, extrema include drain; separately report peak at duration'),
  development=dict(seeds=DEV,seconds=60,legacy_reference='heuristic',primary_matched_reference='geo-stable',other_matched=['geo-balanced','geo-sinr'],
    promotion='Exact prior development rule against the historical heuristic. Worst-seed ICU instantaneous peak < 500 ms. Seed-mean MAC final failures <= 1.1x heuristic. Both seed-mean PDRs >= heuristic. Also show same tests vs matched full-action heuristics.',
    selection='Use the unmodified historical gate. Prefer a passing isolated RIS correction, then a measured transition safeguard if needed, then hybrid minimax. Break ties by worst ICU peak, mean final failures, sensor joules. Retain exact equality as a tie. No held-out evaluation for a candidate that misses a gate. Compare eligible policy with matched geometry/stability choices.',
    training_signal='On development seeds, compare 6 and 7 interventions varying only RIS at a fixed decision. Require positive paired reward on at least two of three seeds and consistent mechanistic ns-3 benefit (lower peak and fewer MAC final failures on all three). Train only after measurement. Only 6 and 7 final output rows of ward_actor. Up to 32 full-batch optimizer steps, fixed lr 0.01, finite loss and non-RIS tensor equality mandatory, stop as soon as all training examples prefer the better action with margin 0.20 or after 4 stagnant steps. No PPO. No tuning on test.',
    guard='If a stale-power burst is measured, test nominal TX for a single post-change control interval with the same hook available for every arm. No change for unchanged code.',
    comparisons='Frozen curriculum (includes geometry prior), its one-factor code 7 hybrid, a power-reset ablation, original heuristic, full-hook geometry-minimax with balanced, SINR and stability association choices. All matched arms use both rate allocation and AP activation and the same ledger.'),
  held_out=dict(seeds=held,seconds=600,required='Only after signed development selection. One selected controller, full-hook geo-stable and geo-balanced comparators; include geo-sinr when it yields a different development execution. No reselection or refit.',
   reliability='Aggregate all generated ICU packets incl transitions. Report 95% exact lower limit, one-sided and two-sided, as a binomial working model, per-seed and per-patient counts and dependence limitations. Also seed-cluster intervals for continuous measures and trial-level failure risk.',
   superiority='Primary metric hospital priority-weighted mean AoI. Lower is better. Paired by independent ns-3 seed. Exact two-sided paired sign test with ties excluded, p=1 on all ties. Need p<0.05 and >=1% relative mean reduction vs strongest matched heuristic. No superiority attribution to learned policy for hybrid or unequal offered load. Report paired 95% bootstrap by seed. All other measures secondary.',
   boundaries='No six-hour battery run, independent smoke, paper, packaging or changes to any shared simulator or historical artifacts in this task.'))
save(D/'protocol.json',protocol)
print(sha(D/'protocol.json'),D/'protocol.json')
print('Reserved',len(held),'unseen seeds. Development only:',DEV)
