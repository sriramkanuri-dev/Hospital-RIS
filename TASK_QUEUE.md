# Research task queue

Updated: 2026-12-11. Historical outputs and checkpoints are preserved.

## Completed

- [x] Integrate Ward 11 ICU with immutable Critical priority; keep historical 100-bed configuration.
- [x] Implement ICU AP primary/redundant failover and emergency infrastructure power controls.
- [x] Add finite offline timestamp buffer and separate eventual-buffer transmission accounting.
- [x] Run 16.67 J and 32 J full six-hour, 110-sensor seed-701 outage experiments.
- [x] Run matched 100/110-bed ns-3 packet matrix and fresh ngspice 22-point sweep.
- [x] Run three-seed held-out heuristic/legacy checkpoint comparison and handover sweep.
- [x] Verify two live websites and control transitions against shared simulation telemetry.
- [x] Pass full 205-test suite.

## Running



## Completed this iteration

- [x] Completed corrected-label 110-bed held-out evaluation of fair/EDF/AoI/geometry and historical/stabilized/ICU-aware checkpoints on seeds 1001–1003. The 500-update s343 best and latest checkpoints both underperform fair; neither was promoted.
- [x] Completed independent 32 J six-hour seeds 702 and 703: both 110/110 survived; minimum residual energies 4.280 J and 3.862 J; net energy changes −2.014 kJ and −1.917 kJ.
- [x] Completed exact-path 20 Hz ns-3 matrix: combined and reflected propagation for 100/110 beds, single/3/4 channel reuse, three seeds each; reflected-only reproduces approximately 30% PDR.
- [x] Replayed seed 1301: current helper yields 99.944% combined and 30.004% reflected; historical combined 49.35% is not reproduced and remains a provenance limitation.
- [x] Regenerated measured ICU graphs as 300-DPI PNG; underlying CSV/JSON retained.
- [x] Regenerated the objective scorecard and editable Word report; copied the Word report to `~/Documents/Hospital_RIS_ICU_Final_Report.docx`.
- [x] Ran `scripts/run-tests.sh`: 206 passed after event-timing work; live website verification passed all page/control/telemetry checks.

## Finalization complete

- [x] Built and verified `outputs/hospital-final-research-icu-20261211.zip`; 1,567 manifest entries matched, and ZIP integrity passed. The prior archive was preserved.
- [x] Sent completion notification with measured metrics and archive checksum through the existing private notification worker.

## Unmet / limitation

- [ ] Physical RF energy neutrality remains unsupported: six-hour seed-701 battery change at 32 J was −1.914 kJ.
- [x] Opt-in within-interval event model meets hospital weighted and ICU mean AoI goals on held-out seeds; instantaneous peak and 99.99% ICU PDR goals remain unmet.
- [x] Balanced AP association achieves 56.9% fewer handovers while meeting weighted AoI, worst-patient mean AoI and hospital PDR criteria on held-out event-model seeds; ICU PDR remains below 99.99%.
- [ ] No 24-hour battery validation; preserve measured six-hour battery-backed results and negative RF energy balance.
- [ ] Reflected-only ns-3 PDR improved to 83–87% in the new matched 20 Hz 3-channel-group runs but remains below 99%.
- [ ] Adjacent-channel leakage, spectral-mask compliance, generator fuel curves, battery aging, and physical rectenna/sensor measurements require hardware evidence.

## Latest incremental results

- [x] Added opt-in event timing without changing historical slot-end defaults; held-out fair means: weighted AoI 143.9 ms, ICU 145.1 ms, worst-patient mean 372.1 ms, hospital PDR 99.9796%, ICU PDR 99.9827%, deadlines 0%.
- [x] Matched saved-controller comparison found fair scheduling still beats the available MAHDRL checkpoints on AoI; no unjustified retraining or checkpoint promotion.
- [x] Added deployment candidate configuration `configs/hospital_v2_candidate.json`; both sites default to the validated balanced-association/event-timing scenario. Historical config and checkpoints remain intact.
- [x] Generated 300-DPI PNG comparison figures and added measured results/limitations to report, handover and review documents.

## Current final-optimization pass (2026-12-11)

- [x] Fresh ngspice rerun: 22/22 calibration rows pass; simulated peak 14.74% at +10 dBm; fitted sensitivity 0.578 mW.
- [x] Fresh dynamic/static topology lifecycle run: live add ward/add bed/remove bed/remove ward preserves unaffected patient state and restores counts; static mode rejects all mutations.
- [x] Full 110-bed live lifecycle replay: added a seven-bed ward, crossed its automatic AP threshold at eight beds (1→2 APs), removed the bed and ward, verified original 110 patients' battery/AoI/priority history stayed unchanged, and ICU stayed Critical; static mode rejects the same operations.
- [x] Fresh 32 J, six-hour outage seed 704: 110/110 sensors survived 21,600 s; weighted AoI 0.287 s; hospital generated-packet PDR 99.99997%; attempt success 90.0807%; net battery change −1,814.535 J (energy neutrality not met).
- [x] Fresh full-topology lifecycle experiment: seven-bed ward addition and 7→8-bed AP threshold (1→2 APs), removal, state preservation, static rejection and ICU priority verified.
- [x] Corrected matched 8-second Python/ns-3 experiment and reflected RIS objective sweep completed; see `optimization-20261211/matched-event-ns3-v2/` and `ns3-reflected-codebook-*`.
- [x] Control-resolution test with unchanged adaptive sampling workload, independent seeds 1701–1703.
- [x] Full tests (207 passed), isolated live website controls, parameter/results DOCX regenerated; final verified ZIP is the remaining task.
- [!] First matched-run attempt was retained but is invalid for model/path attribution: the Python radio direct/reflected flag was not set to match its row label. Corrected separate run is required and is recorded in `resume.log`.
- [!] First RIS-objective invocation stopped before writing a summary because `run_channel_plan` omitted selected-code metadata. The helper now returns that metadata; the corrected sweep uses a separate output directory.
- [~] A 256-element sensitivity follow-up was superseded by testing a larger 512-element, 1.20 m single-panel aperture; 256-element case not run.

## Final optimization closeout (2026-12-11)

- [x] Held-out 512-element, 1.20 m minimax shared passive RIS ns-3 comparison: seeds 1603–1605, mean reflected PDR 99.636%, range 99.341–99.835%; matched code-1 reference 41.705%. All passive power bounds pass.
- [x] Corrected matched event-model/ns-3 experiment: Python reflected 96.477%; ns-3 reflected 86.562%; direct and combined ns-3 100%; same topology, payload, cadence, duration, seeds and channel grouping. Earlier mislabeled attempt retained and excluded.
- [x] Event timer comparison: 50 ms improved AoI; balanced case 121.8 ms weighted, 128.5 ms ICU mean, 182.0 ms worst patient; hospital PDR 99.970%, ICU 99.973%, peak 1.283 s.
- [x] Fresh 32 J six-hour test seed 704: all 110 survived 21,600 s; net battery −1,814.535 J. Energy neutrality remains unmet.
- [x] Fresh ngspice sweep 22/22; dynamic/static full topology lifecycle; both websites passed isolated control/telemetry checks.
- [x] Rebuilt measured 300-DPI PNG figures and updated final research report, model parameter Word report, handover and review notes.
- [x] Final full suite passed 207 tests; Word files generated at project docs/ and Documents/; isolated website functional test passed.
- [x] Final ZIP built with a unique name; verify its checksum and manifest after packaging (historical archives remain untouched).
- [x] Completion notice dispatched through the existing private notification worker after final archive verification.
- [!] Retained but excluded the first matched event/ns-3 output because it tagged a reflected-only Python path as combined. Use `matched-event-ns3-v2/` only.

## 2026-12-11 final validation delta

- [x] Held-out 512-RIS association comparison on seeds 2303–2305, 600 s per seed. Selected 3 dB hysteresis / 2 s residence: ICU PDR 89,966/89,966 (pooled Wilson 95% lower bound 99.9957%), hospital PDR 99.99926%, weighted AoI 109.1 ms, ICU mean 134.6 ms, worst-patient average 143.7 ms, deadline violations 0%, and 59.3% fewer handovers than matched SINR association.
- [x] Documented the remaining maximum instantaneous ICU peak of 850.1 ms. Peak goal <500 ms remains unmet; do not state the mean metrics imply a peak guarantee.
- [x] Captured paired Python/ns-3 packet timestamp data (3,520 generation events per simulator) and documented effective-goodput versus Wi-Fi MAC model mismatch.
- [x] Selected `configs/hospital_v2_selected.json` for both websites; isolated website functional checks passed 15/15 and complete test suite passed 208 tests (14 warnings).
- [x] Regenerated scientific figures, parameter/results Word reports in `docs/` and `~/Documents/`, plus final research report.
- [ ] RF energy neutrality remains unmet; the 32 J six-hour run is a prior-configuration battery-backed simulation and must not be transferred as a 512-RIS validation.
- [ ] No new MAHDRL training was justified; learned policies remain below the fair heuristic on available held-out evidence.
- [ ] 512-element RIS hardware behavior, near-field coupling and physical exposure/rectenna measurements remain unverified.

## 2026-12-11 cleanup and refresh

- [x] Rebuilt the retained scientific graphs as 300-DPI PNG only and verified PNG metadata; removed redundant vector and duplicate graph copies after confirming PNG counterparts.
- [x] Archived superseded output directories and prior ZIPs outside the project at `~/Documents/Hospital_RIS_archives/historical-outputs-20261211.tar.zst`; embedded manifest verified 2,825 source files before deletion.
- [x] Investigated 14 test warnings; all are Matplotlib/PyParsing deprecations (report: `docs/TEST_WARNING_REPORT.md`).
- [x] Ran development and 600-second held-out ICU-only handover diagnostic. It approached 500 ms but missed by 0.074 ms and did not preserve the selected handover reduction, so it was not promoted.
- [x] Re-ran a modeled RF link/battery sensitivity using the existing ngspice calibration table; energy neutrality remains physically unsupported by this modeled link budget.
- [x] Finished exact-selected-settings SINR held-out reference and generated matched CSV/JSON/PNG; candidate not selected because peak and handover objectives were not jointly met.
- [x] Refreshed suite: 209 passed; all 15 live-site controls passed. Both editable Word reports rebuilt with no missing images.
- [x] Refreshed final scorecard and 300-DPI PNG graph manifest; retained 81 PNG figures and underlying data.
- [x] Build the final r5 archive with an updated in-archive FILE_INDEX; verify its manifest/checksum and indexed paths; send completion notice.

## 2026-12-13 root-cause continuation

- [x] Preserve and hash trained checkpoints, selected config, training metrics and prior final report before/after focused correction.
- [x] Wire opt-in priority-adaptive per-patient thresholds/cooldowns through the persistent ns-3 station adapter and C++ packet scheduler; preserve fixed historical mode.
- [x] Run matched 30 s development-seed comparisons (95602–95604), patient sequence-gap diagnostics, action trace comparison, energy ledger checks and 300-DPI figures.
- [x] Complete the pre-existing fixed-50-ms six-hour ns-3 outage run and report its actual sensor depletion failure.
- [x] Run project regression (212 pass, one model-mutating trainer test deselected) and NS-3 Simulation suite (37 pass).
- [ ] Establish Python/ns-3 workload and queue semantics parity; current event-mode generation count differs.
- [ ] Improve ICU tail PDR and instantaneous AoI; remaining losses are MAC retry failures, concentrated on patients 102/109.
- [ ] Validate six-hour backup with selected priority-adaptive workload; do not infer success from the completed fixed-interval failure.
- [ ] Demonstrate realistic RF neutrality; current model deficit remains orders of magnitude.
- [ ] Run fresh long-duration held-out evaluation and legitimate nonzero-baseline handover scenario.
- [ ] MAHDRL fine-tuning may be considered after environment parity; no training authorized or run.
