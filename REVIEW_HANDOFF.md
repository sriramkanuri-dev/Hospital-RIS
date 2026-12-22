# Independent review handoff

This file is for an independent reviewer (Codex) auditing the hospital
RIS–MAHDRL study in this working tree. Nothing is committed or pushed; the
working tree is the artifact. The purpose of this document is to make every
claim cheap to check and every known weakness explicit.

## 1. What to review

| Area | Primary artifact |
|---|---|
| Narrative report | `docs/FINAL_RESEARCH_REPORT.md` (source), `.docx` (rendered) |
| Machine-checked tables | `outputs/final-research/RESULTS.md`, `results-summary.json` |
| Held-out comparison | `outputs/final-research/evaluation/summary-reuse{1,3}.json` |
| Raw per-run records | `outputs/final-research/evaluation/runs/*.json` |
| Sampling workloads | `outputs/final-research/sampling/sampling-matrix.json` / `.csv` |
| Charger/RIS placement | `outputs/final-research/placement/placement-study.json` / `.csv` |
| Individual-stream tail, modes, energy | `outputs/final-research/tail/tail-study.json` / `.csv` |
| Joint-control campaign | `outputs/final-research/training-joint/summary.json` |
| External validation | `outputs/final-research/ns3/`, `outputs/final-research/rectenna/` |
| Energy feasibility | `outputs/final-research/energy-analysis/` |
| Rectenna calibration | `outputs/final-research/rectenna/` |
| Factor ablations | `outputs/final-research/ablation/` |
| Channel mechanism | `outputs/final-research/channel/channel-evidence.json` |
| Training telemetry | `outputs/final-research/training/*/telemetry.jsonl` |
| Deployment proposal | `outputs/final-research/deployment-config.json` |

## 2. Reproduction

```bash
cd ~/Documents/CNNP/PROJECT
scripts/run-tests.sh                     # expected: 218 passed (2026-12-20; was 197)
scripts/run-final-research.sh --after-training   # fast: regenerate every data-derived artifact
scripts/train-joint.sh                   # 2 arms x 500 updates, detached tmux
.venv/bin/python scripts/evaluate_joint.py
scripts/build-ns3.sh                     # compile the ns-3 3.44 validation binary
scripts/build-final-zip.sh               # staged archive + SHA-256 manifest
```

`--after-training` reuses completed runs and checkpoints. Nothing in the
pipeline silently overwrites preserved results: new outputs live under
`outputs/final-research/`, and historical artifacts (`outputs/guided-experiments-500/`,
`outputs/final-research/historical/hospital-v2-validation/`) are read-only inputs.

## 3. Claims and how to falsify them

Each row states the claim, the file that contains the evidence and the value a
reviewer should see. All values are measured, not asserted.

| # | Claim | Evidence | Expected |
|---|---|---|---|
| 1 | Historical reproduction is exact | re-run `curriculum/best.pt`, scenario C, seeds 911–913, 96 steps | 0.616 / 0.667 / 0.756 s AoI |
| 2 | Channel reuse dominates | `ablation/ablation-C.json` | reuse 1 → 3.67 s, reuse 3 → 0.54 s for `aoi` |
| 3 | Demand cap rescues reuse 1 | same | `aoi_sparse` 0.59 s vs `aoi` 3.67 s |
| 4 | Schedulers tie at reuse 3 | `evaluation/summary-reuse3.json` | all strong controllers 0.534–0.540 s |
| 5 | Codebook objective matters | `ablation/ablation-C.json` | `meanlog` 0.536, `sum` 3.02, `success` 5.83 |
| 6 | Attempt cap is inert | same | caps 1/2/4/8/16 all 0.5896 |
| 7 | Learned v3 arms underperform | `training/*/summary.json`, `evaluation/summary-reuse3.json` | guided-s322 0.836 val, held-out worse than 0.534 |
| 8 | Adaptive timer alone is inert | `sampling/sampling-matrix.json` | `adaptive-timer-only` == `periodic-4x` (0.442) |
| 9 | Backpressure drives PDR, not AoI | same | `backpressure-only` 0.545 s / 99.99 % vs 0.543 s / 98.94 % |
| 10 | Closed-loop sampling reaches the AoI target | same, `heldout.rows` | 0.390 s, PDR 99.98 %, violations 0 |
| 11 | Per-patient 0.5 s target is not met | same | p95 0.50 s, worst 0.58 s |
| 12 | Sampling doubles energy drain | same | net −2.9e-4 → −5.5e-4 J, lifetime 1.19 → 0.63 h |
| 13 | Energy neutrality is impossible | `energy-analysis/`, `placement/` | ratio 2e-16; best placement needs 8.9e5 W EIRP |
| 14 | No fabrication | every JSON has `policy`, `seed`, `steps`, `network` | values recomputable by re-running the same seed |
| 15 | Individual 0.5 s target is met per patient on average | `tail/tail-study.json` → `policy`/`deployment`/`fair` | worst 0.463 s, 100 % of patients < 0.5 s |
| 16 | Instantaneous peaks still break 0.5 s | same | worst peak 1.25 s |
| 17 | Static association fails the tail | `tail/tail-study.json` → `modes` | static 1.007 s, dynamic 0.463 s, static handovers 0 |
| 18 | Predictive scheduling is a null result | same → `policy` | `predictive` 0.3815 s vs `aoi` 0.3814 s |
| 19 | Sampling is a Pareto curve | same → `energy` | 1.25x identical; 1.5x 0.394 s / 0.79 h; 2.0x 0.438 s / 0.93 h |
| 20 | ns-3 reproduces the historical runs | `ns3/ns3-3.44-seed-801-fresh.json` | PDR/AoI/delay identical to `outputs/final-research/historical/hospital-v2-validation/ns3-3.44-seed-801.json` |
| 21 | ngspice re-runs cleanly | `rectenna/rectenna-validation.json` | 22/22 pass, 14.74 % peak at 10 dBm |
| 22 | Joint control is measured, not assumed | `training-joint/summary.json` | joint-best 0.407 s beats control-best 0.567 s but not curriculum 0.392 s; tail 0.727 s; update-500 1.166 s |
| 23 | Efficient radios extend life without changing AoI | `sensor/sensor-study.json` | 0.64 h → 1.53 h at 0.381 s |
| 24 | Sensor architecture cannot close the energy gap | same | required harvest 0.7-3.4 mW vs 2.5 nW |

## 4. Known weaknesses a reviewer should press on

1. **The AoI target is met only by changing the workload.** The headline
   controller comparison uses periodic sampling, where the best mean is
   0.534 s. The 0.390 s result comes from the closed-loop sampling workload and
   is reported separately. Any reviewer who rejects "changing the traffic model
   to meet an AoI target" is right to do so; the report says this explicitly in
   sections 3, 7, 11 and 16.
2. **Three held-out seeds.** Differences below ~0.02 s are not resolved. The
   reuse-3 scheduler ordering is reported as a tie, not a ranking.
3. **Learned controllers are negative results.** The architecture-v3 arms were
   trained for 500 updates only and their validation episodes differ per arm,
   so cross-arm validation is indicative. The matched held-out comparison is
   the one in section 7.
4. **Energy is not neutral anywhere.** The battery is an assumption, not a
   modelled steady state. Do not let any summary imply otherwise.
5. **Model evidence only.** Propagation, packet and rectenna results are model
   or circuit simulation. No hardware measurement exists. The report labels
   every evidence class.
6. **Placement study is a short-horizon measurement.** 16 intervals per
   configuration, one seed, measured means of RF/DC power. Enough to establish
   orders of magnitude, not to resolve small placement optima. The CSV keeps
   every row.
7. **`adaptive-stale-replace` is unreachable.** Under backpressure the queue
   never holds more than one sample, so the branch cannot fire. Do not read the
   identical numbers as "replacement is harmless"; read them as "never
   exercised".
8. **"Worst-patient AoI" is a time average.** The 0.463 s result is each
   patient's mean AoI over the run. Per-interval peaks still reach 1.25 s. If a
   reviewer interprets the 0.5 s target per instant rather than per patient
   average, the target is not met and the report says so.
9. **Joint-control arms are single-seed training runs.** Seed 331 and 332 are
   the training seeds; evaluation is on 1001-1003. A single training seed does
   not characterise training variance, and the conclusion must stay conditional
   on that.
10. **Joint control improves on its control but is not the best controller.**
    The matched-control comparison is favourable (0.407 s vs 0.567 s), but the
    preserved curriculum controller is better (0.392 s), the individual tail is
    missed (0.727 s) and the update-500 checkpoint is unstable (1.166 s). Do not
    report joint control as a success; report it as a measured, mixed result.

## 5. Integrity checklist

- [x] `scripts/run-tests.sh` passes (205 tests in the latest complete run).
- [ ] No numeric claim in `docs/FINAL_RESEARCH_REPORT.md` lacks a generated
      block or a named artifact.
- [ ] Every table in the DOCX matches the Markdown source (no stale markers).
- [ ] `outputs/final-research/manifest.json` SHA-256 matches the ZIP contents.
- [ ] `deployment-config.json` loads through `HospitalSettings` and its
      `provenance.not_energy_neutral` is `true`.
- [ ] Historical checkpoints and `outputs/guided-experiments-500/` are
      unmodified (`git status` shows additions only there).
- [ ] `outbox.sqlite3` / subscription secrets are not included in the archive.
- [ ] No ntfy topic or URL appears in any document or artifact.

## 6. Deliberate design choices not to "fix" without measurement

- `reuse_channels = 1` default preserves historical comparability.
- `adaptive_sampling` and `adaptive_backpressure` default off; the deployment
  proposal turns them on.
- `code_objective = meanlog` on the targeted codebook is the measured best.
- The preserved `curriculum/best.pt` remains the reference learned controller.
- Outputs are never written into historical directories.

## 7. ICU iteration evidence addendum (2026-12-11)

- Current deployment configuration has 11 wards/110 beds, 23 data APs, 11
  shared passive RIS panels and 11 dedicated RF chargers. Ward 11's ten
  patients are immutably Critical; historical 100-bed settings remain.
- Three independent 32 J six-hour simulations (seeds 701–703) passed the
  modeled survival horizon for all 110 sensors. Minimum residual energy ranged
  2.515–4.280 J; net battery change −1.914 to −2.014 kJ per run, so RF energy
  neutrality remains false.
- Corrected outage PDR uses delivered generated packets / offered generated
  packets; per-attempt success is a separate metric. Battery-off intervals are
  separately reported because no packet is generated while a sensor is off.
- Matched 110-bed held-out comparison is in
  `outputs/final-research/icu-research/evaluation-110-final/`; the fair
  heuristic remains better than preserved trained candidates in this protocol.
- The 20 Hz ns-3 propagation/reuse matrix is complete. Reflected-only yields
  about 30% PDR; combined path yields about 99.96–99.97% on one channel across
  seeds 1201–1203. Seed 1301 current replay gives 99.944% combined, so its old
  49.35% result is not reproducible; old binary/config provenance is missing.
- Current final-archive build uses a new ICU-suffixed filename so the previous
  verified ZIP is not overwritten.

## Follow-up independent measurements (2026-12-11)

- New within-interval event timing is an opt-in mathematical simulation feature,
  not an 802.11 MAC implementation. It lowers held-out fair-policy AoI to
  143.9 ms hospital weighted / 145.1 ms ICU mean (n=3, 50 s per run), with
  hospital PDR 99.9796%, ICU PDR 99.9827%, worst-patient average 372.1 ms and
  zero deadline violations. The ICU PDR 99.99% target and 500 ms peak target
  remain unmet (mean maximum ICU peak 1.25 s).
- Balanced association on independent seeds reduces handovers 56.9%, gives
  147.3 ms weighted AoI and 371.3 ms worst-patient average, with 99.9747%
  hospital PDR; ICU PDR is 99.9478%. This validates the ≥50% handover objective
  under this event-model workload. New selectable configuration:
  `configs/hospital_v2_candidate.json`.
- Event-timing evaluation of curriculum, s341, s342 and s343 saved checkpoints
  did not outperform the fair heuristic. No additional training campaign was
  launched; no old checkpoint was promoted or overwritten.
- Fresh 20 Hz, three-channel-group ns-3 geometry-code runs yielded 83.1–86.5%
  reflected-only PDR and 100% direct-only PDR across 100/110-bed cases, two
  seeds. This improves on the prior ~30% result but is not reliable enough for
  reflected-only operation. The experiment changes both code selection and
  channel grouping, so attribution is limited.
- The current full-suite log is `outputs/final-research/icu-research/
  test-suite-event-timing.log`; fresh graphs and raw outputs are adjacent to the
  experiment directories. Battery evidence is unchanged: six-hour backed-up
  operation was modeled, 24-hour operation was not validated, and RF energy
  neutrality remains unmet.

## Final optimization follow-up (2026-12-11)

- A 512-element 1.20 m aperture minimax shared-phase RIS achieved 99.636% mean
  reflected-only PDR on held-out ns-3 seeds (n=3, range 99.341–99.835%); the
  matched fixed-code baseline averaged 41.705%. This is simulation evidence for
  a larger modeled aperture, not hardware validation or a blanket deployment
  claim. Longer-duration and geometry/near-field robustness remain to be done.
- Correct matched Python/ns-3 comparison: Python reflected-only 96.477% versus
  ns-3 reflected-only 86.562%; ns-3 direct and combined were 100%. Same traffic,
  payload, topology, seeds, duration and channel groups. Python is a goodput
  abstraction; ns-3 includes packet MAC/retries. AoI estimators differ. The
  earlier mislabeled attempt was retained and excluded.
- At 50 ms event-control resolution, weighted AoI averaged 121.8 ms in the best
  balanced case; ICU mean 128.5 ms and worst-patient mean 182.0 ms. Hospital PDR
  was 99.970%, ICU PDR 99.973%, peak ICU AoI 1.283 s. ICU PDR and peak targets
  remain unmet.
- Seed 704 freshly survived a full six-hour outage on 32 J capacity for all 110
  modeled sensors (minimum remaining 4.148 J), with −1.815 kJ net cell energy.
  It did not demonstrate RF energy neutrality.
- ngspice 22/22 passed (14.74% maximum simulated efficiency at +10 dBm;
  sensitivity 0.5783 mW); this is not hardware measurement. Dynamic full-scale
  topology add/remove preserved unaffected state and static mode rejected it.
- Isolated live-site checks passed every page, control and telemetry assertion.
  Do not launch another MAHDRL campaign without a new validated hypothesis:
  the stored learned policies remain inferior to fair scheduling.

## 2026-12-11 final optimization addendum (512-element RIS)

The final matched AP-association comparison uses the unchanged 110-bed topology and traffic, 512-element modeled RIS, three independent held-out seeds (2303–2305), and 600 seconds per seed. The selected balanced policy with 3 dB handover hysteresis and 2-second minimum AP residence delivered 89,966/89,966 ICU packets; pooled Wilson 95% interval 99.9957–100%. Hospital delivery was 950,075/950,082 (99.99926%). Mean priority-weighted hospital AoI was 109.1 ms, ICU time-average AoI 134.6 ms, worst-patient average 143.7 ms, and deadline violations 0%. Maximum ICU instantaneous peak across the three seeds was 850.1 ms, so the toward-500 ms peak objective is not met.

On those same held-out seeds, the SINR association reference produced 11,223 mean AP handovers per 600-second run; the selected 3 dB/2-second policy produced 4,564, a 59.3% reduction. Its pooled ICU PDR confidence lower bound remains above 99.99%. A separate 5 dB/2-second candidate reduced handovers 78.1% but had a maximum ICU peak of 800.1 ms and slightly worse AoI means; it is retained as an alternative, not selected. Packet Wilson intervals assume independent packet outcomes and may be overconfident under temporally correlated errors; the independent unit count is three seeds.

The held-out Python event-model reliability results therefore support the ICU PDR, hospital PDR, time-average AoI and handover goals for this tested configuration, but not the maximum instantaneous ICU AoI goal. These are simulator results, not clinical or hardware validation.

A separate paired Python/ns-3 packet timestamp experiment matched generation phases for 3,520 packets per simulator (mean absolute generation-time difference 4.30 ms, maximum 9.38 ms). Python delivered 3,506/3,520 (99.602%); ns-3 received 3,515/3,520 (99.858%). Successful generation-to-server age was 54.1 ms mean / 100.1 ms p99 in Python and 0.65 ms mean / 8.65 ms p99 in ns-3; ns-3 recorded 516 failed MAC attempts and 25 final losses. Generation timing is aligned, but end-to-end protocol models are not equivalent: Python uses effective-goodput service timing while ns-3 includes Wi-Fi contention and retries.

The 512-element 1.20 m RIS remains a modeled aperture. At 2.4 GHz the 0.05 m pitch is about 0.40 wavelengths; a far-field screening distance is approximately 23 m. The simulator does not validate near-field coupling, mutual coupling, measured element amplitude/phase response, or physical phase error. No physical RF hardware measurements were performed. The existing 32 J six-hour test remains the prior battery-supported outage result with approximately −1.815 kJ aggregate net energy; it does not establish energy neutrality or validate six-hour operation under the new 512-element configuration.

No new MAHDRL candidate was trained because held-out comparisons continued to favor the fair heuristic; the best historical checkpoint is preserved. Experiment outputs and exact configs are under `outputs/final-research/optimization-20261211/`; see the per-seed JSON and `icu-handover3-512-heldout/matched-summary.json`.


### Selected-configuration six-hour power outage

A fresh 21,600-second seed-705 simulation used the selected 512-element RIS configuration, 32 J initial battery capacity, 110 sensors and modeled generator-backed infrastructure (974 W assumed load). All 110 sensors remained above cold start; minimum/mean/maximum backup times were all right-censored at six hours. Minimum remaining cell energy was 19.317 J and mean remaining energy 19.460 J. Weighted AoI was 0.250 s and generated-packet PDR 100% in this outage run. Aggregate net battery energy was −1,379.372 J, so continuous RF energy neutrality remains unmet. This outage protocol uses its own 0.25 s sampling and four-channel settings; it is not the 50 ms held-out communication benchmark and does not claim survival without powered infrastructure.

Battery graph: `outputs/final-research/figures/battery-six-hour-ris512-seed705.png`; raw per-minute CSV and final JSON are in `outputs/final-research/optimization-20261211/outage-6h-32j-ris512-seed705/`.

## 2026-12-11 exact-settings handover review addendum

The ICU-only candidate under `outputs/final-research/optimization-20261211/icu-tail-hys1-heldout/summary.json` achieved 100% observed ICU delivery and a 500.074 ms held-out peak, not strictly below 500 ms. Its mean total AP handovers were 7,967.7/run. An exact selected-global-settings SINR control is at `icu-sinr-selected-controls-heldout/summary.json`: mean 5,280.3 handovers and 400.077 ms maximum ICU peak. The selected balanced controller's same-seed held-out batch averaged 4,564 handovers and 850.074 ms max peak. The selected balanced policy therefore reduces handovers only 13.57% relative to this exact-settings control; it does not support a general ≥50% reduction. The older 59.3% number compares a legacy SINR setting with 1.5 dB/1 s global hysteresis/residence against selected balanced 3 dB/2 s; treat it as a bundled configuration comparison.

The comparison CSV/JSON and PNG are `outputs/final-research/optimization-20261211/icu-handover-tail-heldout/` and `outputs/final-research/figures/icu-handover-tail-heldout.png`. This candidate was not promoted. Current outputs cleanup archive and exact SHA-256 are indexed in `FILE_INDEX.md`; prior archives were verified before removal from `outputs/`.

The refresh also reran the selected-config website smoke suite: all 15 checks passed and 209 automated tests passed with 14 upstream dependency deprecations. Reports were regenerated with no missing-image markers. All 81 retained plots pass `scripts/verify_graph_standard.py` as PNG with 300-DPI metadata. `FILE_INDEX.md` is regenerated after the final archive is built.


## Read-only training issue review follow-up — 2026-12-12

- Added strict persistent ns-3 channel-group barrier validation in `NS-3 Simulation/src/hospital_ns3/ns3_adapter.py`; missing/skewed group ticks fail, while normal completion requires all groups to exit successfully with equal controller tick counts.
- Persistent live telemetry now exports per-ward charging fractions with the explicit label that charging is the Python RF/rectenna/battery model, not ns-3 charger RF transmissions.
- Corrected stale `NS-3 Simulation/docs/VALIDATION_REPORT.md`: persistent channel groups are concurrent; forced reassociation is a watchdog refresh/ARP flush, not target-AP roaming. Explicit target-AP reassociation remains unsupported by the separate SSID/subnet topology.
- Added read-only RIS policy entropy diagnostic. Existing curriculum update 72 and joint s341 update 1 both selected code 7 for all 792 ward decisions each; average entropy was 2.103/2.309 nats and top-action probability 0.386/0.247. The reflected/minimax geometry policy also chooses code 7 in all 11 similar wards. Evidence does not support artificial action diversity or a collapse claim.
- Verification: 206 project tests passed excluding trainer-executing fixtures (14 dependency deprecation warnings); 25 ns-3 integration tests passed; 11 external preparation-package tests passed. Inference hashes unchanged; launcher dry-run only; no research training/checkpoint update.
- Caveat: an earlier broad test run executed two one-update trainer schema fixtures in disposable pytest temp directories. No historical or candidate checkpoint was changed. Final safe regression excluded these tests.
- RF neutrality remains unmet; six-hour evidence is a model roll-forward, not six-hour hardware operation. Exact identities for the named 817 overwritten files remain unavailable, while the verified archive is preserved separately.
- Detailed findings: `/home/ideapad/Documents/MAHDRL Training/CODEX_ISSUES_FIXED_REPORT.docx`; latest test/evidence index is in that package’s `FILE_INDEX.md`.

## Latest review addendum — verified ns-3 roaming (2026-12-12)

Supersedes the earlier statement that target-AP reassociation was unsupported. Fresh ns-3.44 evidence verifies actual target-specific association events and packet delivery across a shared ESS and bridged LAN. Five 2-bed reflected-only runs completed two requested handovers; aggregate 46/48 delivery reflects transition-window losses while post-final-handover delivery is 100%. ICU AP failure: all five affected stations confirmed on a surviving AP and delivered 24/24 packets each. Three matched heuristic/frozen-MAHDRL overload seeds are near tied. See report and JSON evidence indexed in `~/Documents/MAHDRL Training/FILE_INDEX.md`. No training/weights changed; tests performed without optimizer updates.

## Focused post-acceptance correction — 2026-12-13

See `outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T144457+0530/FINAL_ACCEPTANCE_REPORT.md` and `root-cause-analysis/ENERGY_AND_WORKLOAD_AUDIT.md`.

The verified sampling mismatch used a 50 ms simulation quantum as an ns-3 packet interval. An opt-in priority/event sampling path is implemented and exercised in persistent ns-3; the historical fixed path remains available. Three matched 30 s development seeds still show heuristic advantages in PDR, weighted AoI and modeled energy. The learned RIS code is stable on this one fixed geometry, which alone does not prove collapse. The 11 confirmed static AP changes occur at startup, one per ward; the zero-handover heuristic comparator makes percent reduction undefined.

The existing 21,600 s fixed-50-ms charger-off run completed but all 110 sensors depleted before six hours; mean time below cold-start was 3.458 h. This is not selected adaptive-workload backup validation. RF neutrality remains far below balance. No model weights changed, no training ran and no IEEE paper was created. The 817 overwritten files remain unresolved.

## Latest focused correction — 2026-12-13

Current run: `outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T144457+0530/`. Fixed persistent ns-3 sampling interval reset on omitted actions; seeded initial patient adaptive thresholds/cooldowns; aligned adaptive events to the configured Python simulator time grid. Periodic timestamp parity is exact in the deterministic two-patient matched test. Adaptive closed-loop parity remains unresolved. Current small full-hospital smoke still fails ICU reliability/instantaneous AoI; energy budget remains infeasible under current measured consumption. No six-hour repeat was justified. Tests after build: NS-3 37 passed; safe project suite 212 passed, one optimizer-update test deselected, 14 dependency warnings. One earlier broad invocation did run that synthetic test once; Hospital checkpoint hashes stayed unchanged. See current `FINAL_ACCEPTANCE_REPORT.md` and `FILE_INDEX.md`. No IEEE paper.


## Local deadline correction and reproduction — 2026-12-20

Report and scorecard: `outputs/final-research/continuation-20261220T-local-audit/FINAL_ACCEPTANCE_REPORT.md`. Fixed future-reception leakage in deadline cutoff accounting; failing/passing regression logs retained. Fresh matched development seed 71001 reproduces MAHDRL failure: ICU peak 1050.370 ms vs heuristic 315 ms; MAC final failures 236 vs 39. No training, configuration or checkpoint changes. Supervisor untouched. Service parity, dynamic handover and learned superiority remain unfinished. This continuation does not complete all actionable research. Raw JSON, patient/tick traces, CSV statistics, 300-DPI PNG, analysis script, commands, tests and protected hashes are retained in that directory.


## Queued service, RIS and dynamic continuation — 2026-12-20

Latest report and exact seed-level scorecard: `outputs/final-research/continuation-20261220T071714Z/FINAL_ACCEPTANCE_REPORT.md`. Prior deadline fix retained. Added opt-in queued fractional service and in-flight eviction accounting; historical admission mode remains. Frozen RIS code-6 failure reproduced; explicitly labeled geometry/live-CSI hybrids evaluated without modifying weights. Dynamic handovers, packet-event deadlines, ICU sequences and calibrated RF bounds measured. Full parity and overall acceptance remain incomplete; no training or IEEE package. Supervisor untouched. See the run report for commands, test counts, negative results, raw paths, source patches and protected hashes.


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

## Task 6 — Isolated website revalidation (2026-12-20)

`outputs/final-research/sequential-completion-20261220T145802Z/task6/TASK6_REPORT.md`: PASS for the declared check set on current code.

- 9/9 isolated API/evidence tests (`isolated-api.xml`).
- 51/51 headless-Chrome checks, 17 per mode, in plain, recorded-replay and live persistent ns-3 modes (`browser/*-browser-results.json`, 60 PNG screenshots).
- Fresh databases and telemetry; ports freed afterwards; no shared state touched.

## Task 7 — Environment lock, archive recovery and documentation (2026-12-20)

`outputs/final-research/sequential-completion-20261220T145802Z/task7/TASK7_REPORT.md`.

- **Lock file:** `requirements.lock.txt` now pins the verified CPU environment (Python 3.11.18, torch 2.7.1+cpu, 56 distributions). The CUDA-era lock is kept as `requirements.lock.historical-cu124.txt`.
- **Archives:** `archive-verification.json` shows all 2,825 archived files hash-verified, and all 2,748 deleted tracked files recoverable with content identical to git HEAD. Both archive checksums are OK.
- **Status blocks:** current-status blocks were added to the root acceptance report and the README.
- **Scorecard:** `outputs/final-research/sequential-completion-20261220T145802Z/SCORECARD.md`.

## Task 8 — Dynamic ICU maximum AoI, revisited last (2026-12-20)

`outputs/final-research/sequential-completion-20261220T145802Z/task8/TASK8_REPORT.md`: **FAIL**, and no change was adopted.

- **Baseline** (current code, unchanged scenario, seeds 97301–97303): 1650.374 / 2607.702 / 1650.367 ms, with all 30 patient-seed peaks above 500 ms.
- **Single factors:**
  - beacon-loss trigger 5: 1500 / 2750 / 1600 ms;
  - 0.25 s control interval: 1752 / 1450 / 1250 ms, 21/30 above 500 ms;
  - Block Ack: 0 hold candidates in 30 peak windows, using an observation-only trace proven identical to the plain binary.
- **Remaining peak time:** degraded link before a handover request, plus the pending acknowledged disassociation.
- **Files:** per-patient CSVs `icu-patients-*.csv`; graph `task8-icu-peaks.png`.

## RF energy-neutrality audit (2026-12-20)

`outputs/final-research/sequential-completion-20261220T145802Z/rf-audit/RF_AUDIT_REPORT.md`: **FAIL / INFEASIBLE**, modeled only.

- 0/110 patients are neutral even with ideal continuous RIS phases (0.45% of demand) or perfect RF→DC conversion, which would need 19× efficiency.
- Each lever alone would need ≈693 W EIRP (the limit is 4 W), ≈6,700 RIS elements, or ≈1,600× lower demand.
- The six-hour battery-only backup is reported separately.
- **Files:** `rf-audit-summary.json`, `rf-audit-patients.csv`, `rf-audit.png`.

## Final verification (2026-12-20)

- **Test suites** (`outputs/final-research/sequential-completion-20261220T145802Z/final/`): project 218 passed; ns-3 113 tests with 0 failures.
- **Protected files:** `protected-check.log` shows 57/57 checkpoint, configuration and protected hashes unchanged since the run started. Only the intended simulator sources/binary changed (Tasks 1, 2, 4 and 5).
- **Scorecard:** `outputs/final-research/sequential-completion-20261220T145802Z/SCORECARD.md`.
- **IEEE DOCX not created:** the blockers are the dynamic ICU maximum AoI, dynamic ICU reliability, handover reduction, MAHDRL superiority/gate, and RF neutrality.
