# BALANCED hospital training through update 100

Resumed update 3 on the 100-bed topology. Results below use CPU PyTorch and six Torch threads.

The 97 additional updates averaged 17.82 training steps/s and peaked at 322.1 MiB RSS. Elapsed training time including evaluation was 219.3 seconds. ETA is zero.

Fixed-seed evaluation AoI averaged 3.914 s over the first ten resumed updates and 3.531 s over the last ten. The minimum was 3.107 s at update 22. Each validation episode spans only eight simulated seconds. A flat curve on this episode cannot establish convergence.

![Training and validation curves](outputs/final-research/historical/hospital-balanced-100/training.png)

## Held-out evaluation

Seed means for 801, 802 and 803, each with 96 intervals (24 simulated seconds), 10 wards and 100 beds. Geometry selects one common code per ward by mean log best-AP gain. The hybrid changes only the learned RIS code at inference. Each baseline uses the same synthetic priority transitions and energy model.

| Controller | Weighted mean AoI (s) | Delivery | Deadline violations | Stored J / patient interval | Net battery J / patient interval |
| --- | ---: | ---: | ---: | ---: |
| aoi | 10.259 | 3.57% | 72.55% | 1.25e-15 | -5.51e-04 |
| edf | 9.378 | 6.89% | 67.54% | 1.25e-15 | -3.94e-04 |
| equal | 10.844 | 3.14% | 73.64% | 1.25e-15 | -5.05e-04 |
| geometry | 2.565 | 65.17% | 15.13% | 8.89e-16 | -6.22e-04 |
| random | 11.038 | 2.82% | 74.22% | 1.25e-15 | -5.13e-04 |
| round_robin | 9.378 | 6.89% | 67.54% | 1.25e-15 | -3.94e-04 |
| static_priority | 10.487 | 3.28% | 72.81% | 1.25e-15 | -5.41e-04 |
| mahdrl · best | 9.518 | 9.98% | 65.70% | 6.03e-16 | -5.90e-04 |
| mahdrl_geometry · best | 4.475 | 47.21% | 28.08% | 2.96e-16 | -5.40e-04 |
| mahdrl · latest | 10.517 | 3.99% | 71.92% | 1.35e-15 | -5.13e-04 |
| mahdrl_geometry · latest | 1.106 | 78.86% | 4.04% | 8.89e-16 | -4.40e-04 |

Historical results and checkpoints are preserved. Updated checkpoints, raw per-seed evaluation rows and the training log are in [the run directory](outputs/final-research/historical/hospital-balanced-100).

## 2026-12-11 output cleanup and targeted ICU tail diagnostic

The selected 110-bed/512-element configuration remains unchanged. Development-only matched seeds 2311–2312 over 120 s found the ICU-only 1 dB hysteresis / 0.25 s residence setting lowers the observed max ICU peak from 550.1 ms to 450.1 ms, with 100% ICU packet delivery, but raises total handovers from 834 to 1,495 per 120 s. In the independent 600 s held-out rerun on seeds 2303–2305, the same candidate measured weighted AoI 110.2 ms, ICU mean AoI 141.0 ms, worst-patient average 149.2 ms, ICU PDR 100%, and maximum ICU peak 500.074 ms. It narrowly missed the strict <500 ms target. It also measured 7,968 mean hospital handovers versus 4,564 for the selected configuration, so the selected 59.3% handover reduction is not preserved. The candidate was not promoted.

An exact selected-configuration SINR reference on the same held-out seeds averaged 5,280 handovers per 600 s; selected balanced 3 dB/2 s averaged 4,564 (13.57% fewer), while the ICU override averaged 7,968 (50.89% more). The selected SINR control measured a 400.077 ms maximum ICU peak and 148.5 ms ICU mean. The previous 59.3% reduction compared to a legacy SINR reference with 1.5 dB / 1 s global constraints; it is a policy-setting bundle comparison, not a single-variable effect.

A fresh RF energy-model repeat used the existing ngspice calibration table, 64-element default energy-analysis geometry, 1 W EIRP, and three seeds. It estimated 4.94 fW DC at the modeled rectenna operating point against 0.345 mW average consumption, with mean net battery change −0.345 mJ/interval and modeled battery lifetime about 1.01 h. This remains simulation evidence, uses the analysis module's default 64-element geometry rather than the selected 512-element deployment, and does not establish hardware performance or neutrality. No MAHDRL training was started: current held-out campaign summaries show joint MAHDRL behind the fair heuristic, while this experiment was a handover-control diagnostic, not a new learned-policy hypothesis.

The old outputs were moved only after a compressed external archive passed per-file SHA-256 checks (2,825 files). `outputs/` fell from 671,324,635 bytes to 77,750,687 bytes before the new final ZIP. Kept scientific plots are PNG only at 300 DPI; all raw CSV/JSON and training histories were retained. The previous 14 warnings are Matplotlib 3.9.2/PyParsing 3.3.3 deprecation warnings, not failing tests; see `docs/TEST_WARNING_REPORT.md`.

Final validation for this refresh: `scripts/run-smoke-tests.sh` passed 209 tests with 14 upstream Matplotlib/PyParsing deprecation warnings in 46.85 s; all 15 isolated live-site checks passed on the selected config. The smoke runner removed its temporary SQLite database after validation. Both editable Word reports were rebuilt, and no missing figure markers were found. Graph-standard verification passed for 81 retained PNG figures. Exact held-out handover rows and the candidate comparison graph are in `icu-handover-tail-heldout/` and `figures/icu-handover-tail-heldout.png`. No controller/config promotion occurred.


## Read-only training issue review follow-up — 2026-12-12

- Added strict persistent ns-3 channel-group barrier validation in `NS-3 Simulation/src/hospital_ns3/ns3_adapter.py`; missing/skewed group ticks fail, while normal completion requires all groups to exit successfully with equal controller tick counts.
- Persistent live telemetry now exports per-ward charging fractions with the explicit label that charging is the Python RF/rectenna/battery model, not ns-3 charger RF transmissions.
- Corrected stale `NS-3 Simulation/docs/VALIDATION_REPORT.md`: persistent channel groups are concurrent; forced reassociation is a watchdog refresh/ARP flush, not target-AP roaming. Explicit target-AP reassociation remains unsupported by the separate SSID/subnet topology.
- Added read-only RIS policy entropy diagnostic. Existing curriculum update 72 and joint s341 update 1 both selected code 7 for all 792 ward decisions each; average entropy was 2.103/2.309 nats and top-action probability 0.386/0.247. The reflected/minimax geometry policy also chooses code 7 in all 11 similar wards. Evidence does not support artificial action diversity or a collapse claim.
- Verification: 206 project tests passed excluding trainer-executing fixtures (14 dependency deprecation warnings); 25 ns-3 integration tests passed; 11 external preparation-package tests passed. Inference hashes unchanged; launcher dry-run only; no research training/checkpoint update.
- Caveat: an earlier broad test run executed two one-update trainer schema fixtures in disposable pytest temp directories. No historical or candidate checkpoint was changed. Final safe regression excluded these tests.
- RF neutrality remains unmet; six-hour evidence is a model roll-forward, not six-hour hardware operation. Exact identities for the named 817 overwritten files remain unavailable, while the verified archive is preserved separately.
- Detailed findings: `/home/ideapad/Documents/MAHDRL Training/CODEX_ISSUES_FIXED_REPORT.docx`; latest test/evidence index is in that package’s `FILE_INDEX.md`.

## Pre-training target-AP reassociation correction — 2026-12-12

## Pre-training target-AP reassociation correction — 2026-12-12

Implemented actual ns-3.44 target-constrained STA reassociation using a single shared hospital ESS and bridged LAN. Association requests are not counted as success: confirmation comes from real DeAssoc/Assoc traces, with stable station IP/socket/application state. Same-interval shared ward RIS control is applied before target reachability checks. The C++ build and focused integration checks pass.

Fresh experiments are in `NS-3 Simulation/results/target-ap-roaming/target-ap-roaming-and-controller-validation.json` and `.csv`: 5/5 two-bed reflected-only seeds each completed two handovers, zero ARP/IP drops, 46/48 total packet delivery (95.833%) and 100% delivery after the final confirmed handover. Three matched 10-bed overload seeds showed heuristic and frozen MAHDRL inference nearly identical; no learned superiority is claimed. One 10-bed ICU AP failure run reassociated all five affected patients and received 24/24 packets per patient. This does not establish 110-bed reliability.

Verification without optimizer updates: 210 project regressions passed; 30 ns-3 tests passed; 11 training-package tests passed; 9/9 headless browser checks passed; persistent ns-3 website smoke confirmed 958/960 packets and actual event/control paths. 10,000-update dry-run generated the expected command and output directory; no training or weights were touched. Python training readiness is GO for manual launch; ns-3 GO only in tested scenarios; local research websites GO. RF energy neutrality and MAHDRL superiority remain unverified/unmet.

## Focused final correction — 2026-12-13

- Matched 30-second persistent ns-3 development experiments showed the historical command conflated a 50 ms simulation quantum with patient packet interval. Added explicit priority-adaptive station maps and persistent event scheduling; fixed historical profile remains default.
- Corrected the legacy minimal test args default. Final project suite: 212 passed, 1 mutating trainer test deselected, 14 external deprecation warnings. NS-3 Simulation suite: 37 passed.
- Fresh matched dev seeds 95602–95604: frozen MAHDRL hospital PDR 99.605%, weighted AoI 66.985 ms, run-wise maximum peak mean 1.394 s; heuristic 99.951%, 65.644 ms. MAHDRL remains inferior on PDR/AoI/energy in this diagnostic. ICU tails fail the 99.99% PDR and 500 ms peak objectives.
- Completed the pre-existing 21,600 s fixed-50-ms charger-off run: 110/110 sensors depleted; mean threshold-crossing time 3.458 h; this is a failed six-hour backup validation and not the selected adaptive workload.
- Checkpoint/configuration/metrics hashes unchanged. No model training, fine-tuning, weight updates or IEEE paper. See new run FINAL_ACCEPTANCE_REPORT.md.

## Final focused correction continuation — 2026-12-13

Fixed persistent ns-3's interval reset on an omitted controller action, seeded initial per-patient adaptive thresholds/cooldowns, and aligned adaptive trigger events to the Python simulator grid while retaining independent traffic intervals. Periodic schedule parity is exact for the deterministic 2-patient matched test (seed 95606, 3 s, 9/9 and 6/6 events). Adaptive closed-loop queue/retry parity remains unresolved. Latest 4 s, 110-bed smoke: PDR 99.309%, peak AoI 1.162 s, residual energy ledger 2.29e-12 J; not acceptance evidence. Tests after build: 37 NS-3 passed; 212 safe project tests passed, 1 synthetic optimizer update test deselected, 14 third-party warnings. One earlier broad invocation ran that isolated synthetic test; trained Hospital checkpoint/config/metric hashes remain unchanged. No Hospital model training, no six-hour repeat, no IEEE document. Details: `outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T144457+0530/FINAL_ACCEPTANCE_REPORT.md`.

## Final focused optimization continuation — 2026-12-19

- Root cause: ns-3.44 AP Disassociation handling removed the station-list entry but leaked its AID reservation, eventually exhausting the association-ID space under repeated roaming. Patched the locally built ns-3.44 source; project integration waits for an actual disassociation ACK and AP-side release before scanning, shared RIS retuning, or AP sleep.
- Tests: 218 repository tests passed (14 dependency deprecation warnings); 54 ns-3 tests passed; 6 focused roaming/failover cases passed. A 2,400 s simulated AID stress probe completed 4,200 confirmed handovers (2,100 visits/AP), 4,200 disassociation ACKs and 4,200 old-AP releases without exhaustion; transition-inclusive PDR was 5,407/9,600 and post-final-association delivery 1,198/1,198. The separate six-roam trace likewise preserves its six transition losses.
- Existing six-hour 50 J selected static heuristic result remains preserved: 110/110 sensors operational, minimum battery 13.9977 J, zero unserved energy, ledger residual −3.44e−8 J. This does not establish RF energy neutrality or a new MAHDRL six-hour result.
- No training or weight updates; no duplicate six-hour run. Hashes of original checkpoints/configuration/metrics unchanged. RF energy neutrality and MAHDRL superiority remain unmet. Websites were not running at verification time. IEEE paper gate remains INCOMPLETE.
- Evidence: outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261219T1935+0530/FINAL_ACCEPTANCE_REPORT.md.

## 2026-12-19 focused frozen-policy integration follow-up

Run evidence is stored under `outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261219T2141+0530/`. Checkpoint/config hashes are unchanged. Fixed two observation feature mismatches in persistent inference (configured AP ID encoding and cumulative packet-loss proxy), added focused unit checks, and ran 218 project tests plus 55 NS-3 Simulation tests successfully. Matched three-seed dynamic diagnostics still fail ICU reliability, maximum AoI, deadline, and overall MAHDRL superiority objectives. The 57.20% lower handover count is development evidence only. A watchdog suppression attempt was reverted after regression. Isolated website smoke observed real live ns-3 packets on both sites; browser rendering was unavailable. No training or additional six-hour MAHDRL experiment was launched: parity remains partial and 60 s per-patient energy scaling projects 31–34 depleted sensors. RF-neutrality upper bound is 0.001008 of modeled demand, so training cannot remedy the link budget. See `FINAL_ACCEPTANCE_REPORT.md` in the run directory for results, tests, and next steps.

## Adaptive sampling / queue / action / reward parity continuation — 2026-12-19

New focused evidence is under `outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261219T222452+0530/`. The canonical Python adaptive sampler is tested against persistent ns-3 timestamps (57 samples matched over two patients), including a controlled delivery-loss/retry trace that preserves sequence and generation timestamp. The persistent runner now records the selected shared PPO reward variant from ns-3 observation mappings. A two-AP action test confirms a real AP switch, applied shared RIS phase, sample interval and transmit power. Targeted regression results: 5 ns-3 parity tests passed, and 75 tests across the two affected Python hospital modules passed. A 2-second persistent reward smoke delivered 17/17 packets with near-zero ledger residual.

Full action parity remains blocked by Python airtime/rate, patient-weight/packet-cap and AP-activation actions having no matching ns-3 DCF scheduler hook; reward inputs also retain protocol-specific attempt/interference estimates. No training or six-hour candidate run was justified or started. Independent smoke/browser work remains deferred to Claude Code. See the new run's `FINAL_ACCEPTANCE_REPORT.md` for exact measurements and reproduction commands.
