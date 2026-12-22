# Local continuation — 20 December 2026

## Current status — 2026-12-20 (sequential completion, Tasks 1–8 and RF audit)

**INCOMPLETE. No IEEE DOCX or professor package.** Live scorecard: `outputs/final-research/sequential-completion-20261220T145802Z/SCORECARD.md`. Per-task reports: `outputs/final-research/sequential-completion-20261220T145802Z/task1`–`task7/`. Newer evidence supersedes `outputs/final-research/completion-audit-20261220T135311Z/PROJECT_COMPLETION_AUDIT.md` where they differ:
- the starvation case (Task 1);
- the receiver-stall attribution (Task 2);
- queue/service parity scope (Task 3 and `outputs/final-research/queue-service-parity-20261220T135942Z/`);
- the websites (Task 6);
- the lock file and archive recovery (Task 7).

| Item | Status |
|---|---|
| Patient starvation (2 × 600 s cases) | PASS reproduced cases; broad requalification unverified |
| Block Ack stall | confirmed receiver defect fixed; universal stall freedom unverified |
| Python/ns-3 queue/service parity | PARTIAL; verified fields only |
| Dynamic handover ≥50% / ICU reliability | FAIL |
| MAHDRL/RIS superiority and promotion gate | FAIL (no retraining) |
| Websites (isolated) | PASS declared checks: 9/9 API, 51/51 browser |
| Environment lock / archive recovery | PASS: lock regenerated from the verified CPU environment; 2,748/2,748 deleted tracked files recoverable |
| Dynamic ICU maximum AoI < 500 ms | FAIL (Task 8): 1650/2608/1650 ms on 97301–97303, all 30 patient-seed peaks >500 ms; link-failure trigger, 0.25 s control and Block Ack (0/30 windows) each fail |
| RF energy neutrality | FAIL / INFEASIBLE (audit): 0/110 neutral; ideal RIS 0.45% of demand; needs 19× conversion even with a perfect rectenna, ≈693 W EIRP (limit 4 W) or ≈1,600× lower demand; distinct from the six-hour battery backup (heuristic PASS) |

Final suites: project tests 218 passed; ns-3 tests 113 passed, 0 failures (`outputs/final-research/sequential-completion-20261220T145802Z/final/`). Checkpoints and configurations are unchanged (57/57 hashes). **IEEE DOCX not created:** the mandatory criteria above fail, so a paper would imply success.


**INCOMPLETE. One accounting defect fixed; remaining software research is not exhausted. No IEEE paper or professor package created.**

Latest pre-existing valid campaign, selected by report contents and modification times: `outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261220T1130+0530-controller-validation/FINAL_ACCEPTANCE_REPORT.md`. It records the completed 500-update candidate and failed promotion. This continuation does not supersede its three-seed results with a single-seed experiment.

All new evidence is in `outputs/final-research/continuation-20261220T-local-audit/`. MAHDRL Supervisor was neither inspected nor controlled. No commits, pushes, checkpoint changes, configuration changes, topology changes, or training were performed. Existing repository modifications and missing historical tracked artifacts predate this continuation and were not repaired or removed.

## Reproduced and corrected defect

`NS-3 Simulation/src/hospital_ns3/deadline_metrics.py` previously accepted receive events after `observation_end_s` when analyzing a longer trace at an earlier cutoff. A generated packet at t=0 with deadline 1 s and reception at t=3 was incorrectly classified as already received late at cutoff t=2. It must be undelivered at that cutoff. The minimal correction ignores reception timestamps beyond the observation boundary. No threshold, workload, deadline or model weights changed. The violation total for this example stays one; its evidence classification and received-event count are corrected.

Regression: `NS-3 Simulation/tests/test_deadline_cutoff.py`; failing evidence `deadline-before.log`, passing evidence `deadline-after.log`. The test also checks the later cutoff, where the same reception correctly becomes a late reception. This fixes cutoff accounting only; it does not improve packet service or learned-policy performance.

## Matched reproduction

Commands: `matched-commands.txt`. Same recorded development seed 71001, 60 s, 110 beds, 11 wards, one passive RIS and dedicated charger per ward, unchanged 50 J receiver-floor configuration, priority-adaptive sampling, spectrum and control interval. Charger disabled in both arms. MAHDRL uses the original frozen best checkpoint and all learned action flags. Controller-dependent sample counts differ because the same closed-loop sampling rule reacts to their different delivered ages.

| Measure | Heuristic | Frozen MAHDRL |
|---|---:|---:|
| Hospital received / generated | 31,289 / 31,289 | 31,249 / 31,249 |
| ICU received / generated | 3,000 / 3,000 | 2,996 / 2,996 |
| ICU PDR Wilson 95% lower bound | 99.8721% | 99.8719% |
| Maximum ICU AoI | 315 ms | 1,050.370 ms |
| Weighted AoI | 104.231 ms | 104.810 ms |
| Worst patient mean AoI | 127.135 ms | 127.123 ms |
| MAC final failures | 39 | 236 |
| Modeled sensor energy spent | 6.690128 J | 8.303862 J |
| Absolute ledger residual | 1.55e-11 J | 1.79e-11 J |

One development seed is a reproduction diagnostic, not independent validation. Packet Wilson intervals assume independent packet outcomes and omit temporal/seed clustering. These short samples do not support ICU PDR >=99.99%. No packet-event CSVs were requested by the recorded command, so this reproduction cannot establish packet-level deadlines. The previous tick-sampled deadline results must not be described as packet-event verification. Raw JSON and patient/tick traces are retained; `matched-summary.json`, `.csv` and `matched-controller-reproduction.png` are generated by `summarize.py` directly from raw results. Graph is PNG, 300 DPI.

## Scorecard

Prior values below are from the latest campaign except where another evidence path is specified. PASS here always has the stated controller and scope.

| Objective | Prior result | New result | Target | Status | Evidence |
|---|---|---|---|---|---|
| Topology and checkpoints | preserved | protected config/checkpoint hashes equal | preserve 110 beds + historical configs/weights | PASS for hashed subset | protected-before.json, protected-after.json |
| Deadline cutoff classification | future receptions counted | future reception excluded | causal observation boundary | PASS | deadline-before.log, deadline-after.log |
| Weighted AoI | ~104–105 ms | 104.231 / 104.810 ms | <400 ms | PASS, dev reproduction | matched-summary.csv |
| Patient fairness | worst mean 122 / 131 ms | 127.135 / 127.123 ms | <450 ms | PASS, dev reproduction | matched-summary.csv |
| Instantaneous ICU AoI | 315 / 1,050 ms | 315 / 1,050.370 ms | <500 ms | FAIL MAHDRL; PASS heuristic dev | raw arm JSON |
| ICU reliability statistical support | heuristic six-hour 1,079,999/1,080,001 | 3,000/3,000 and 2,996/2,996; insufficient precision | >=99.99% supported | NOT VERIFIED for MAHDRL | matched-summary.csv; prior six-hour VALIDATION.txt |
| Packet deadlines | tick-sampled zero violations | cutoff classifier fixed; no new packet-event run | <1% | NOT VERIFIED end-to-end | deadline logs; raw arm JSON |
| Python/ns-3 service parity | admission shaping vs queued service | source confirms mismatch remains | faithful learned execution | FAIL/full parity unverified | prior execution-parity PARITY_FINDINGS.md; persistent_hospital.py |
| RIS decision / MAHDRL superiority | every learned policy chose code 6, failed promotion | frozen policy failure reproduced | pass unchanged promotion gates | FAIL | matched-summary.csv; prior gate.json |
| Dynamic handover | 23.3% reduction | no new dynamic test | >=50%, genuinely nonzero baseline | FAIL prior; NOT VERIFIED anew | candidates/dynamic-20261215/ |
| Six-hour battery | completed heuristic 110/110; minimum 13.998 J | retained; no repeat needed | 50 J, 21,600 s, no outages | PASS prior heuristic only | candidates/six-hour-50j/VALIDATION.txt |
| Energy ledger | residual <=2e-11 J | residual <=1.79e-11 J | conservation | PASS dev | matched-summary.csv |
| RF neutrality | stored/consumed 1.18e-8 | no new physical evidence | nonnegative balance | FAIL prior | candidates/FINAL_ACCEPTANCE_REPORT.md; dynamic-20261215/rf-feasibility/ |
| Reflected-only radio | earlier evidence only | not rerun | >99% | NOT VERIFIED anew | previous campaign reports |
| Websites | earlier browser validation | nine isolated API/evidence tests pass | functional controls on isolated state | PASS API scope; browser not rerun | isolated-web-and-evidence.xml |
| Regression suites | 218 project / 78 ns-3 | see final validation below | no failures | see logs | project-after.log; ns3-after.xml |
| IEEE DOCX / professor package | withheld | withheld | all acceptance criteria independently pass | BLOCKED | this report |

## Remaining causes and actionable work

The action helper rounds admission budgets up to at least one packet even for zero rate allocation. Its existing spec explicitly requires this floor. Thus zero learned rate does not execute Python zero service. Python also accumulates fractional credits and reallocates among queued patients every 50 ms; ns-3 applies controller-period admission drops. Resolving this requires a queue/service mechanism and binding-budget tests that preserve legacy cap semantics. This correction remains unfinished.

The RIS credit-assignment explanation remains a hypothesis rather than a verified training defect. Repeating full PPO is unjustified. RIS-only sensitivity/gradient experiments, development-only handover ablations, dynamic baseline validation, held-out evaluation after valid development selection, and independent browser checks remain actionable. These software research tasks are not hardware impossibilities.

RF neutrality is a separate architecture limitation. The prior stored/consumed ratio 1.18e-8 implies approximately 8.47e7 times more stored energy at unchanged consumption. This ratio is distinct from the receiver/rectenna sensitivity link margin. No new calibrated rectenna sweep or hardware measurement was performed. The prior six-hour battery result is completed battery-supported simulation, not RF neutrality or a runtime projection. ns-3 counters are packet simulation evidence; the energy ledger applies modeled coefficients to that activity and is not measured radio power.

## Validation and reproduction

Initial project suite: 218 passed, 14 dependency warnings. Initial ns-3 suite: 78 passed. Isolated website API and existing campaign evidence tests: 9 passed. After correction: 79 ns-3 tests passed; see `ns3-after.xml`. Final project rerun is recorded in `project-after.log`.

From project root:

```bash
scripts/run-tests.sh
PYTHONPATH="NS-3 Simulation/src:." .venv/bin/python -m pytest "NS-3 Simulation/tests/test_deadline_cutoff.py"
PYTHONPATH="NS-3 Simulation/src:." .venv/bin/python -m pytest "NS-3 Simulation/tests"
PYTHONPATH="NS-3 Simulation/src:." .venv/bin/python -m pytest tests/test_hospital_api.py acceptance_tests
.venv/bin/python outputs/final-research/continuation-20261220T-local-audit/summarize.py
```

Paired reproduction commands are preserved in `matched-commands.txt`. Substitute a new output directory before reusing them to preserve this evidence. The cutoff fix does not change simulation source or require an ns-3 rebuild. Historical 100-bed and current 110-bed configurations are preserved. No new model was trained.

Final project rerun: 218 passed, 14 warnings in 128.76s (0:02:08)


## Queued service, RIS and dynamic continuation — 2026-12-20

Latest report and exact seed-level scorecard: `outputs/final-research/continuation-20261220T071714Z/FINAL_ACCEPTANCE_REPORT.md`. Prior deadline fix retained. Added opt-in queued fractional service and in-flight eviction accounting; historical admission mode remains. Frozen RIS code-6 failure reproduced; explicitly labeled geometry/live-CSI hybrids evaluated without modifying weights. Dynamic handovers, packet-event deadlines, ICU sequences and calibrated RF bounds measured. Full parity and overall acceptance remain incomplete; no training or IEEE package. Supervisor untouched. See the run report for commands, test counts, negative results, raw paths, source patches and protected hashes.


## Focused dynamic ICU handover-lock correction — 2026-12-20

Report: outputs/final-research/dynamic-icu-20261220T100027Z/DYNAMIC_ICU_REPORT.md. Exact seed-97301 reproduction: patient 107 peak 56.288 s, patient 109 56.279 s. Root: ward handover completion waited indefinitely for all Disassociation ACKs; lost ACKs and exhausted management retry trains stranded retained packets under backpressure. Fix polls AP-side release proof and retries the existing management transaction; ns-3 HT aggregation now conservatively disables aggregation for a missing peer capability during disassociation. No controller/RIS policy, watchdog, workload or threshold change retained.

Matched development ICU peaks before -> after: seed 97301 56.288 -> 5.300374 s; seed 97302 28.150368 -> 2.650367 s; seed 97303 52.310500 -> 3.650369 s. After-fix ICU mean AoI 218.970/164.614/169.908 ms; delivered 2761/2761, 2804/2804, 2805/2805 ICU packets. Hospital non-startup handovers increase to 314/393/321. The 500 ms maximum target still FAILS. No further optimization started. Final tests: 218 project passed (14 upstream warnings), 88 ns-3 passed. Failed attempts, full traces, old/new executables and Wi-Fi libraries, source patches, exact commands, seed-level metrics and PNG plot are retained in the report directory. Original Python controller source byte-identical; protected config/checkpoint hashes unchanged. Supervisor untouched; no commit or push.


## Focused residual dynamic ICU trace and correction — 2026-12-20

Latest report: outputs/final-research/dynamic-icu-residual-20261220T112221Z/DYNAMIC_ICU_RESIDUAL_REPORT.md. Exact pre-change seeds 97301–97303 reproduced all per-patient outcomes. Root: ready STAs remained locally associated with an AP that released them while waiting for other ward peers. The retained fix starts only the ready STA scan; shared RIS retune stays gated, and the original admission/association policy stays unchanged. Before-ready-held states 47/16/41; after 0/0/0.

ICU peaks before -> after: 5.300374 -> 2.200373 s, 2.650367 -> 3.300367 s (worse), 3.650369 -> 2.650373 s. ICU means 137.069/151.361/145.991 ms, packets 2873/2873, 2847/2847, 2858/2858; deadline misses 1/2789, 5/2757, 5/2769. Hospital non-startup handovers 335/432/339 (ICU 25/35/40). Maximum target 500 ms still FAILS; no universal improvement or independent reliability claim. A closed-batch trial was rejected for a 26.100 s seed-97303 peak; its source/test/results remain preserved.

Validation: 218 project tests passed (14 dependency warnings), 89 ns-3 tests passed. New regression fails before/passes after. All 30 patient peak windows, exact commands, raw packet and transaction traces, 300-DPI PNGs, source/executable snapshots and preservation audit are under outputs/final-research/dynamic-icu-residual-20261220T112221Z. No library, Python controller, config or model-weight change; no training, supervisor operations, commit or push. This task stops before another optimization.


## Sequential completion — Task 1 verified (2026-12-20)

Report: `outputs/final-research/sequential-completion-20261220T145802Z/task1/TASK1_REPORT.md`. Both original 600 s starvation cases reproduced exactly, then repaired without changing workload rules, priorities, weights or caps. Patients 23/12 now each deliver 2658/2658 packets; worst-patient mean AoI 118.591/118.032 ms (before 300125 ms). Startup peaks remain 2.150/2.200 s for these normal-priority patients; ICU peak 315 ms. Full tests: 218 project and 100 ns-3 pass. All patient counts, raw traces, source snapshots, commands and PNG are retained under `outputs/final-research/sequential-completion-20261220T145802Z/task1/`. Scope: two diagnostic seeds; full 30-seed requalification is not claimed. Task 2 is next.


## Task 2 — Block Ack attribution correction

`outputs/final-research/sequential-completion-20261220T145802Z/task2/TASK2_REPORT.md`: the two prior BA-hole labels cross APs/association epochs and are false positives. Corrected classifier rejects them on original and fresh traces; no demonstrated MAC defect, so no protocol change. All packet CSVs are byte-identical between matched traced/plain runs. 218 project / 20 focused ns-3 tests pass. General BA receiver-buffer stalls remain unverified. Task 3 follows.


## Task 3 — Remaining service parity

`outputs/final-research/sequential-completion-20261220T145802Z/task3/TASK3_REPORT.md`: opt-in queued service now uses the shared class/age/queue/SINR score plus learned weights, fairness and debt; identical supplied-state rates match. Six remaining-gap tests pass, including genuine MAC failures and sampling reschedule at two controller intervals. Full suite: 218 project / 109 ns-3 tests. Historical admission-mode dynamic seed 97302 remains packet-byte-identical. Full parity is PARTIAL: offline buffer, multiple attempts, capacity/airtime and controller cadence remain different/unverified. No training.


## Task 2 follow-up — actual receiver stall confirmed and corrected

`outputs/final-research/sequential-completion-20261220T145802Z/task2/followup/TASK2_CONFIRMED_BA_REPORT.md` supersedes the earlier narrow Task 2 closure: D1 seed 97412/patient 108 directly shows receiver window 20 blocked with 63 buffered frames while sender BA is unestablished. Real DELBA cleanup on abandoned setup fixes that sample (3200.369 → 122.212 ms delay; patient peak 3400.369 → 322.212 ms). The two baseline cross-AP labels remain false positives. Matched ICU maxima worsen on 97302 and 97303; hospital max delay on 97303 worsens to 6.005 s. All raw failures/trade-offs retained; no performance promotion. 218 project / 110 ns-3 tests pass. Task 3 tests revalidated; Task 4 has not run yet.


## Task 4 — Dynamic qualification and private Wi-Fi recovery

`outputs/final-research/sequential-completion-20261220T145802Z/task4/TASK4_REPORT.md`: 20 matched cases before and 20 after a demonstrated missing-agreement BAR/orphaned-in-flight correction. Private library/source/commands under `outputs/final-research/sequential-completion-20261220T145802Z/task4/private-wifi-v2/`; installed vendor library untouched. 218 project / 111 ns-3 tests pass. After correction: native heuristic/hybrid weighted AoI 111.951/143.839 ms; ICU maxima 3150.368/9056 ms; discretionary handovers 1401/4025. Hybrid handover reduction -187.295%, ICU CP95 lower 99.9695%; targets still FAIL. All seeds/patients, exogenous identity, L2 interruptions, dynamic deadline bounds and failed trials retained. No promotion/training/paper.


## Task 5 — Applied-phase observation correction and frozen-policy gate

`outputs/final-research/sequential-completion-20261220T145802Z/task5/TASK5_REPORT.md`: corrected requested-versus-applied RIS observation (22/330 mismatches → 0); packet results unchanged in matched diagnostic. No weights/training change. All four preserved checkpoints still fail the original gate (ICU max 1050.373 ms; MAC failures 229 vs 33.733 limit). Independent static heuristic seeds 97801–97803, 600 s each: ICU 90000/90000, peak 319.624 ms; no learned qualification. 218 project / 113 ns-3 tests pass. Reward objective and full execution parity remain blockers; no IEEE DOCX.
