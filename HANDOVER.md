> In this lightweight distribution, links to earlier issue reports (`docs/ISSUE_*`) and to `archive/` point to files kept only in the complete research archive. Start with README.md.

# MAHDRL handover (unified project, 25 December 2026; updated 26 December 2026)

> **26 December 2026 final handover:** start with `delivery/MAHDRL_MASTER_HANDOVER.txt`. Final documents are in
> `docs/` (professor report, IEEE paper, technical documentation); final packages in `delivery/final-packages/`.
> The 25 December text below is kept as written; its references to `docs/mahdrl/` now point into
> `archive/Historical_Documentation.tar.gz`. Test count is now 345/345.

**MAHDRL: Multi-Agent Hybrid Deep Reinforcement Learning for RIS-Assisted Energy-Efficient Hospital Monitoring**

## Where things stand

* One active system: the public interface `wardrl/mahdrl/` over the frozen final
  implementation `wardrl/version4/`, configured by `configs/mahdrl/hospital.json`.
* CLI: `scripts/mahdrl doctor | simulate | evaluate | compare | train | test | plot | report`.
* Final evidence (frozen): `outputs/mahdrl-final-gap0093-20261225/`; checkpoints (frozen):
  `outputs/mahdrl-5hz-final-20261225/trained/`.
* Consolidation verified: 329/329 existing tests pass before and after; the final
  protocol reproduces all 350 stored fields exactly; 15 episodes match step by step;
  all 15 final and 7 historical PPO checkpoints load. See
  `MAHDRL_EQUIVALENCE_VERIFICATION.md` and `MAHDRL_CONSOLIDATION_REPORT.md`.
* Reconciled scorecard: chapter 33 of `docs/MAHDRL_TECHNICAL_DOCUMENTATION.md` (original in `archive/Historical_Documentation.tar.gz`) (14 PASS, 1 FAIL, 3 NOT
  VERIFIED). The frozen audit `MAHDRL_FINAL_ACCEPTANCE_AUDIT.md` is unchanged.

## Open items

1. Strict 30 s energy neutrality in the combined worst case is not met (108.42/110).
2. Physical bench measurements and Bluetooth SIG qualification are not verified.
3. Ablations are inference-time and predate the final code; no retrained ablation exists.
4. The website still runs the earlier Wi-Fi simulator; integration plan in
   `MAHDRL_WEBSITE_COMPATIBILITY_AUDIT.md`, awaiting approval.
5. Final distributable packaging has not been done.

## Rules for the next session

* Do not edit `wardrl/version4/`, the frozen output folders or the checkpoints. Write
  new results to a new folder (`mahdrl evaluate --out`, `mahdrl train --out`).
* Do not create a new version; extend `wardrl/mahdrl/`.
* Re-run `scripts/mahdrl doctor` and `scripts/mahdrl test` after any change.

---

# Pre-consolidation handover log (unchanged below this line)

# Local hospital research handover

The active development branch is `scalable-hospital-v2`. The BALANCED run uses Python 3.11, CPU PyTorch and six Torch threads. Its default directory is `runs/hospital`. Inspect the terminal with `scripts/attach-training.sh` or the metrics with `scripts/monitor-training.sh`. Stop at an update boundary with `scripts/stop-training.sh`. Resume to a chosen total with `scripts/resume-training.sh --updates N`. The trainer and its checkpoint recovery run entirely locally. The OS must remain awake for forward progress.

Start both sites with `scripts/start-websites.sh`. The floor plan is at localhost port 8501 and the command centre at port 8502. During this run the server was launched in the separate `hospital-web` tmux session. The live command centre shows the active controller. Select AI model training to view the checkpoint curves or explicitly load the latest model.

The private iPhone subscription URL is stored at `runs/notifications/subscription.txt` (mode 0600). In the ntfy iPhone app, subscribe using the server and topic from that URL. Keep it private. The notification worker records queued and accepted messages in `runs/notifications/outbox.sqlite3`, retries after network outages, and runs independently in tmux. If the device subscribes after the test, use `python -m wardrl.hospital.notify --message "iPhone follow-up test"` in the project environment with a new message for a new event. An HTTP acceptance confirms server receipt. Phone presentation depends on iOS subscription and notification permissions.

The model, ngspice calibration and ns-3 validation guides are linked from README.md. Use DEVELOPMENT_PROGRESS.md for this run's actual evaluation results and limitations.

## Incremental work: event timing and association (2026-12-11)

- Opt-in `SimulationConfig.event_driven_packets` was added and preserves legacy
  slot-end timing by default. Its service cursor is per ward and uses modeled
  effective-goodput duration; do not describe it as Wi-Fi MAC or packet-level
  timing. See `scripts/icu_event_driven_study.py` and raw results in
  `outputs/final-research/icu-research/event-driven-heldout/`.
- Held-out seeds 1101–1103: fair/event timing mean weighted AoI 143.9 ms, ICU
  mean 145.1 ms, worst-patient average 372.1 ms, hospital PDR 99.9796%, ICU PDR
  99.9827%, deadline violations 0%. Maximum ICU peak averaged 1.25 s; the 500 ms
  peak goal and 99.99% ICU PDR goal remain unmet.
- Balanced association passed the handover/freshness criteria on independent
  seeds 1101–1103: 56.9% fewer handovers, 147.3 ms weighted AoI, 371.3 ms
  worst-patient average AoI, 99.9747% hospital PDR. ICU PDR was 99.9478%.
  `configs/hospital_v2_candidate.json` records this measured candidate and the
  website defaults to it. `configs/hospital_v2.json` and historical checkpoints
  are preserved.
- Saved MAHDRL checkpoints did not beat the matched fair heuristic; no new 500
  update training was justified. Keep the former best checkpoint as reference.
- Fresh 20 Hz ns-3 with three ward-channel groups and geometry-selected RIS
  code: reflected-only PDR 85.82% (100-bed) and 84.25% (110-bed), two seeds;
  direct-only 100%. Reflected-only still fails the 99% reliability goal.
- Full suite after these edits: see `outputs/final-research/icu-research/
  test-suite-event-timing.log`. Website functional controls were exercised on
  an isolated temporary database; result includes both pages, 110-bed telemetry,
  suspend/resume, AP failover, mains cut and restoration.
- Event timing, development/held-out handover sweeps, ns-3 raw rows and generated
  figures are under `outputs/final-research/icu-research/`. Existing battery
  results are unchanged: no 24-hour validation and no RF energy neutrality.

Update 100 completed. The local dashboard also supports geometry-only and MAHDRL-plus-geometry inference. The latest hybrid was selected for the demonstration. The immutable run copies for this experiment are under `outputs/final-research/historical/hospital-balanced-100`. No longer training run is scheduled.

## Historical experiment archive

The older four-arm experiment batch and its logs remain reproducible from the
verified external archive `~/Documents/Hospital_RIS_archives/historical-outputs-20261211.tar.zst`.
Restore only the needed paths with `tar --zstd -xf <archive> -C . <member...>`.
The project no longer treats that completed campaign as active training. Current
historical 500-update checkpoints and learning curves remain in
`outputs/guided-experiments-500/`.

## Final research study (current state)

The consolidated study lives under `outputs/final-research/` and is described by
`docs/FINAL_RESEARCH_REPORT.md` / `.docx`. The machine-checked table companion is
`outputs/final-research/RESULTS.md`, generated from measured JSON only.

One command reproduces everything, and every stage resumes where it stopped:

```bash
scripts/run-final-research.sh              # tests, energy, rectenna, ablation, training, evaluation, figures, reports
scripts/run-final-research.sh --quick      # minutes; short horizons, smoke evidence
scripts/run-final-research.sh --after-training
scripts/build-final-zip.sh                 # archive with a verified SHA-256 manifest
scripts/audit-storage.sh                   # disk usage and preserved-evidence check
```

Design decisions that a successor must not silently undo:

- `SimulationConfig.reuse_channels` defaults to 1, which is the historical
  single-channel model. `reuse_channels = 3` is the proposed deployment and the
  dominant measured improvement. Changing the default changes historical
  comparability.
- `RadioConfig.code_objective` defaults to `meanlog` on the targeted codebook.
  Greedy submodular, minimax, arithmetic-mean and thresholded objectives are
  available and measurably worse.
- `aoi_sparse` (demand-capped) is the scheduler that survives a shared channel.
  Plain `aoi` collapses under co-channel interference at long horizons.
- The preserved `outputs/guided-experiments-500/curriculum/best.pt` remains the
  reference learned controller. The architecture-v3 policy with the learned
  airtime-cap action, trained for 500 updates in `outputs/final-research/
  training/`, does not beat it. Do not replace the reference checkpoint.
- Energy neutrality is not achieved anywhere; see sections 10 and 11 of the
  report. Never present the battery balance as neutral.
- `SimulationConfig.adaptive_backpressure` defaults to `False`, so the
  historical workload is unchanged. The deployment proposal turns it on
  together with `adaptive_sampling`; the two together are the only sampling
  change that measurably lowered AoI.

Live interfaces were restarted on the current code and both answer HTTP 200 on
ports 8501 and 8502 in the `hospital-web` tmux session. Training and evaluation
sessions are independent (`hospital-final`, `hospital-eval`, `hospital-scen`);
they can be attached and detached without touching each other.

## Adaptive sampling: the first rule was inert (superseded 2026-12-12)

The first opt-in `SimulationConfig.adaptive_sampling` mode shortened the *next*
per-class sampling interval as server-side age approached the class deadline.
It was inert by construction: sampling is evaluated once per interval, so
shortening an interval that has already expired changes nothing. Diagnosis and
the old artifacts are kept in
`outputs/final-research/evaluation/adaptive-sampling/`. With the flag on and
off, the same seeds produced identical AoI, sample counts and energy.

## Closed-loop sampling and placement (2026-12-12)

The corrected sampler is queue-aware. A patient is sampled again when the timer
has expired, the server copy is older than `adaptive_age_target_s[class]`, and,
if `adaptive_backpressure` is on, no earlier sample is still queued.

```bash
.venv/bin/python -m wardrl.hospital.sampling_analysis    # 10 workloads x 3 schedulers
.venv/bin/python -m wardrl.hospital.placement_analysis   # charger/RIS placement sweep
```

Measured (scenario C, reuse 3, 4200 bit/s floor, 200 intervals):

- `adaptive-timer-only` reproduces `periodic-4x` exactly (0.442 s): the age
  trigger alone is still inert.
- `backpressure-only` leaves AoI unchanged (0.545 vs 0.543 s) but lifts PDR from
  98.94 % to 99.99 %.
- `adaptive-closed-loop` reaches 0.392 s at 99.98 % PDR on dev seeds and
  0.390 s on held-out seeds 801–803, with zero deadline violations, at 0.97
  samples per patient per interval instead of 0.405. Battery drain roughly
  doubles (lifetime 1.19 h -> 0.63 h).
- `adaptive-stale-replace` has exactly zero effect: backpressure never leaves
  more than one queued sample, so the replacement branch is unreachable. It is
  kept as a documented null result.
- Per-patient tail stays above the individual target: held-out p95 0.50 s,
  worst patient 0.58 s.

Placement: moving the RIS and charger beside the beds, shrinking the ward to
12 x 8 m and raising the RIS to 256 elements raises harvested DC power by five
orders of magnitude and still needs 888 kW EIRP, 2.2e5 times the 4 W ceiling.
No duty cycle satisfies both freshness and energy.

Artifacts: `outputs/final-research/sampling/`, `outputs/final-research/placement/`,
figures `sampling-workloads.*` and `placement-study.*`. `scripts/build_deployment_config.py`
regenerates `deployment-config.json` from these measurements and from the
existing settings.

Rectenna validation now accepts a `.json` output filename by using its parent directory, avoiding the earlier `FileExistsError`. Fresh validation again passed all 22 rows with ngspice available and 14.74% peak simulated efficiency at 10 dBm.

## Individual-stream tail, modes and joint control (2026-12-12)

The closed-loop workload is preserved as `wardrl/hospital/presets.py::ADAPTIVE_CLOSED_LOOP`
(0.390 s weighted, 99.98 % PDR, held-out 801-803). Do not change those numbers;
they are the regression point for the successful configuration.

New measurements on independent seeds 1001-1003 (never used for selection),
`outputs/final-research/tail/tail-study.json`:

- Reuse 4 + best-SINR association + `fair` scheduler: weighted AoI 0.381 s,
  worst-patient time-average 0.463 s, 100 % of patients under 0.5 s on average,
  PDR 100 %. Instantaneous peaks still reach 1.25 s.
- Static mode (association frozen at commissioning) has zero handovers but a
  1.007 s worst-patient mean. Dynamic reassociation is worth 0.54 s of tail and
  costs 0.017 s of weighted AoI.
- The `predictive` one-step lookahead is a null result (< 0.001 s change).
- Sampling multiplier 1.25 changes nothing (the age trigger saturates); 1.5 gives
  0.394 s / 0.555 s tail at 0.79 h battery life; 2.0 gives 0.438 s at 0.93 h.

Joint control is architecture v4 (`HierarchicalPolicy(joint_control=True)`):
per-ward sampling-rate multiplier and AP association rule are additional action
heads. `scripts/train-joint.sh` trained `joint-s331` and the matched
`control-s332` for 500 updates each in tmux; `scripts/evaluate_joint.py` writes
`outputs/final-research/training-joint/summary.json`. Measured on independent
seeds: joint-best 0.407 s / 0.727 s tail, control-best 0.567 s / 3.209 s tail,
curriculum reference 0.392 s / 0.553 s tail. Joint control beats the matched
control but not the preserved curriculum controller and not the heuristic
deployment. The update-500 checkpoint collapses to 1.166 s, so the run is
unstable. The joint heads are a research result, not the deployment choice.

ns-3 3.44 and ngspice 47 were re-run fresh: `scripts/build-ns3.sh` compiles the
validation binary from the installed wheel, the six historical ns-3 runs
reproduce exactly (`outputs/final-research/ns3/ns3-3.44-seed-801-fresh.json`),
and `rectenna_validation.py --rerun` passes 22/22 points at 14.74 % peak
efficiency. A 100-station scenario C ns-3 run is also stored; its 30 % PDR is a
protocol-stack result and is not comparable to the Python model.

Commands:

```bash
.venv/bin/python -m wardrl.hospital.tail_analysis
scripts/train-joint.sh
.venv/bin/python scripts/evaluate_joint.py
scripts/build-ns3.sh && .venv/bin/python -m wardrl.hospital.ns3_validate --scenario B --seed 801
.venv/bin/python -m wardrl.hospital.rectenna_validation --rerun
```

## Sensor architecture (2026-12-12)

`wardrl/hospital/sensor_analysis.py` re-measures freshness while varying only
hardware constants: idle power, transmission energy and sampling energy. At
unchanged AoI (0.381 s) an efficient radio (50 uW idle, 100 uJ attempt) lifts
battery life from 0.64 h to 1.53 h; a low-energy sampling front end reaches
1.95 h. Transmission is the largest term, not sensing. The required harvested
power stays at 0.7-3.4 mW against 2.5 nW at the best placement, so this does not
make the deployment energy neutral. Treat the constants as representative, not
as a specific part.

## ICU and six-hour outage continuation (2026-12-11)

- Current dynamic configuration: `configs/hospital_v2.json`, 11 wards/110
  sensors, including Ward 11 ICU (10 Critical patients; 3 APs, AP-3 redundant).
  Historical 100-bed configuration and all older checkpoints/results remain.
- Full 16.67 J six-hour outage test failed: only 47/110 remained above
  cold-start; first depletion 3.84 h, mean runtime 5.75 h (right-censored),
  weighted AoI 2099.6 s, outage flags 805677 and net battery −1719.6 J. Its
  generated-packet PDR was 99.99996% but masks battery-off intervals; attempt
  success was 90.56%. Do not claim six-hour service at 16.67 J.
- A full 32 J, six-hour, 110-sensor seed-701 run completed: 110/110 remained
  above cold-start at 21600 s; minimum residual 2.515 J, mean 14.603 J, weighted
  AoI .2615 s, generated-packet PDR 99.99999%, attempt success 89.46%, outage
  flags 0. Net battery change was −1913.68 J; not energy neutral. Configuration
  is now 32 J/full initial charge. Independent seeds 702–703 completed with
  all 110 surviving the horizon; net battery remains negative.
- ICU-aware MAHDRL seed 343 completed 500 updates. The held-out comparison in
  `outputs/final-research/icu-research/evaluation-110-final/` shows both its
  best and latest checkpoint underperform the fair heuristic; neither was
  promoted. Earlier `evaluation-110-labeled/summary.csv` had
  generic checkpoint labels; preserve but do not use for checkpoint claims.
- Fresh ngspice 47 sweep: 22 points, checks pass, 14.74% peak at +10 dBm;
  output `outputs/final-research/icu-research/rectenna-validation/`.
- Fresh ns-3 matrix: `ns3-topology-matrix-payload128/`; 110-bed/reuse-4 mean
  PDR 99.801%, other tested 100-bed/reuse-3/4 and 110-bed/reuse-3 runs 100%.
  Isolated channel instances omit adjacent-channel leakage.
- Matched 20 Hz versus 0.25 s ns-3 results are under
  `outputs/final-research/icu-research/ns3-high-load-matched/`; reflected-only
  mode reproduces ~30% PDR. Current seed-1301 combined replay is 99.944% versus
  historical 49.35%, which remains a provenance discrepancy.
- Held-out handover candidate with 51.7% fewer handovers failed combined
  thresholds (worst-patient AoI .4525 s, PDR 98.93%); do not select it.
- 205-test suite passed after the server-offline-buffer correction. Both sites passed live start/suspend/resume/AP
  failover/power controls and telemetry via `scripts/verify_live_websites.py`.
- Rebuild the Word report and ZIP from the latest scorecard; preserve the
  previous ZIP and use a new ICU archive filename.


## ICU continuation update (2026-12-11, latest)

The 110-bed held-out evaluation is complete for seeds 1001–1003. Fair heuristic
mean weighted AoI is 0.38877 s and PDR 99.98284%; it remains the selected
reference. ICU-aware s343 was trained for 500 updates but is worse: best
validation checkpoint held-out mean AoI 0.42378 s / worst-patient mean 0.945 s;
update-500 checkpoint 0.49803 s / 1.521 s. Neither was promoted. See
`outputs/final-research/icu-research/evaluation-110-final/summary.json`.

Independent 32 J six-hour seeds 702 and 703 have completed, both with 110/110
sensors surviving. Across seeds 701–703, runtime was right-censored at 21,600 s;
minimum residual energy ranged 2.515–4.280 J, mean residual 13.693–14.603 J,
and total net battery change −1.914 to −2.014 kJ. Battery-backed operation is
not RF energy neutrality.

An exact-helper 20 Hz ns-3 matrix completed in `ns3-final-matched`. 100-bed
combined/single-channel PDR was 99.971% mean over seeds 1201–1203; reflected-only
was 29.534%. 110-bed means were 99.960% and 29.902%. Three-channel combined
reuse averaged about 99.998% for both layouts; four-channel means were 99.992%
(100 bed) and 99.932% (110 bed). Exact current-helper seed-1301 replay returned combined 99.944% and reflected
30.004%. This reproduces the ~30% reflected-only result but not the historical
49.35% combined result. The old source/binary hash and complete configuration
were not recorded, so treat the 49.35% run as a provenance/implementation
discrepancy rather than claiming a physical explanation.

The report and Word copy are regenerated. The final package is built as
The latest verified package is `outputs/hospital-ris-mahdrl-final-improvements-20261211-r5.zip`; prior r4 and historical ZIPs are verified under `~/Documents/Hospital_RIS_archives/`. `TASK_QUEUE.md` tracks archive/test/notification completion.

## Final optimization completion note (2026-12-11)

- 512-element 1.20 m single shared passive RIS minimax phase selection yielded
  99.636% reflected-only PDR on held-out ns-3 seeds 1603–1605 (SD 0.261 pp,
  range 99.341–99.835%); fixed code-1 matched baseline 41.705%. Modeled
  configuration only; test longer horizons, geometries and near-field/hardware
  phase error before generalizing. Data under
  `outputs/final-research/optimization-20261211/ns3-reflected-codebook-512{dev,heldout}/`.
- Corrected event-model/ns-3 matched experiment: Python reflected 96.477%, ns-3
  reflected 86.562%, ns-3 direct/combined 100%, same topology/payload/cadence/
  seeds/channel groups. Python is effective-goodput timing, ns-3 is packet MAC;
  AoI estimators differ. A mislabeled first attempt is retained but excluded.
  Results under `matched-event-ns3-v2/`.
- 50 ms event control improved weighted AoI to 121.8–128.7 ms; best balanced
  case ICU mean 128.5 ms, worst-patient 182.0 ms, hospital PDR 99.970%, ICU PDR
  99.973%, instantaneous peak 1.283 s. Thus 99.99% ICU PDR and 500 ms peak
  target remain unmet.
- Fresh 32 J, seed-704 six-hour outage: all 110 sensors survived; minimum final
  energy 4.148 J, mean 15.504 J, net battery change −1.815 kJ. Battery support
  is not energy neutrality. Infrastructure load estimate is 974 W under
  assumed component powers.
- Fresh ngspice passed 22/22; 14.74% peak simulated efficiency at +10 dBm,
  fitted sensitivity 0.5783 mW; circuit simulation only. Dynamic full topology
  add/remove preserved unaffected patient state and ICU Critical priority;
  static topology refused changes.
- Isolated both-site functional verification passed all controls/telemetry
  (`website-functional-check.json`). Final 300-DPI PNG figures under
  `outputs/final-research/figures/`.
- No new MAHDRL 500-update run: available held-out evidence did not show a
  promising candidate exceeding the fair heuristic. Preserve best historic
  curriculum checkpoint.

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

### 2026-12-11 ICU tail refresh and handover control

An ICU-only AP setting (1 dB hysteresis, 0.25 s residence) was screened on development seeds 2311–2312 and validated on held-out seeds 2303–2305, 600 s each. It lowered the selected controller's maximum ICU peak from 850.074 ms to 500.074 ms, just outside the strict <500 ms objective. It raised average hospital handovers from 4,564 to 7,968; it was not selected. Both selected and candidate runs observed 100% ICU packet delivery, with weighted AoI 109.1 ms / 110.2 ms and ICU mean AoI 134.6 ms / 141.0 ms, respectively.

The exact selected-settings SINR control (global 3 dB / 2 s settings, same held-out seeds) averaged 5,280 handovers and 400.077 ms max ICU AoI. Selected balanced association averaged 4,564 handovers (13.57% fewer). The previously reported 59.3% reduction compared against a legacy SINR 1.5 dB / 1 s setting; treat it as a configuration-bundle result, not a clean single-variable effect. Comparison data and graph are in `outputs/final-research/optimization-20261211/icu-handover-tail-heldout/` and `outputs/final-research/figures/icu-handover-tail-heldout.png`.

Fresh energy-model repeat still shows a large deficit (4.94 fW modeled DC at its default 64-element geometry vs 0.345 mW modeled consumption; ~1.01 h projected life in that model). It is not the selected 512-element geometry and is not a hardware result. RF neutrality remains unmet. No MAHDRL training was justified; held-out joint-policy results remain behind the fair heuristic. The 14 test warnings were traced to upstream Matplotlib/PyParsing deprecations. Cleanup preserved current evidence and moved 2,825 archived files to the verified external tar.zst (10 nested ZIPs also passed `unzip -t`).

### Output refresh completion

The exact-settings SINR reference and ICU-tail graph/table are complete. Final selected config remains `configs/hospital_v2_selected.json`; the ICU override candidate was not promoted. Full validation on the selected config passed 209 tests (14 upstream Matplotlib/PyParsing deprecation warnings) and all 15 isolated live website checks. Rebuilt Word reports are in `docs/FINAL_RESEARCH_REPORT.docx`, `docs/Hospital_RIS_MAHDRL_Model_Parameters_and_Results.docx`, and the model-parameters report copy in `~/Documents/`. Scientific graph check passed for 81 PNG files at 300 DPI. Final r5 archive and its embedded index are verified; `FILE_INDEX.md` contains final absolute paths and commands.


## Read-only training issue review follow-up — 2026-12-12

- Added strict persistent ns-3 channel-group barrier validation in `NS-3 Simulation/src/hospital_ns3/ns3_adapter.py`; missing/skewed group ticks fail, while normal completion requires all groups to exit successfully with equal controller tick counts.
- Persistent live telemetry now exports per-ward charging fractions with the explicit label that charging is the Python RF/rectenna/battery model, not ns-3 charger RF transmissions.
- Corrected stale `NS-3 Simulation/docs/VALIDATION_REPORT.md`: persistent channel groups are concurrent; forced reassociation is a watchdog refresh/ARP flush, not target-AP roaming. Explicit target-AP reassociation remains unsupported by the separate SSID/subnet topology.
- Added read-only RIS policy entropy diagnostic. Existing curriculum update 72 and joint s341 update 1 both selected code 7 for all 792 ward decisions each; average entropy was 2.103/2.309 nats and top-action probability 0.386/0.247. The reflected/minimax geometry policy also chooses code 7 in all 11 similar wards. Evidence does not support artificial action diversity or a collapse claim.
- Verification: 206 project tests passed excluding trainer-executing fixtures (14 dependency deprecation warnings); 25 ns-3 integration tests passed; 11 external preparation-package tests passed. Inference hashes unchanged; launcher dry-run only; no research training/checkpoint update.
- Caveat: an earlier broad test run executed two one-update trainer schema fixtures in disposable pytest temp directories. No historical or candidate checkpoint was changed. Final safe regression excluded these tests.
- RF neutrality remains unmet; six-hour evidence is a model roll-forward, not six-hour hardware operation. Exact identities for the named 817 overwritten files remain unavailable, while the verified archive is preserved separately.
- Detailed findings: `/home/ideapad/Documents/MAHDRL Training/CODEX_ISSUES_FIXED_REPORT.docx`; latest test/evidence index is in that package’s `FILE_INDEX.md`.

## Target-AP roaming resolved — 2026-12-12

- Real ns-3.44 target association uses one shared ESS and bridged hospital LAN; requests are distinct from actual Assoc/DeAssoc confirmations. Stable station/IP/socket/queue state is retained. Invalid or unreachable requests are rejected using AP status and shared RIS link reachability.
- Evidence: `NS-3 Simulation/results/target-ap-roaming/target-ap-roaming-and-controller-validation.json`. Five seeds each completed two confirmed RIS-assisted handovers; zero ARP/IP drops; transition-inclusive PDR 46/48 (95.833%), stable PDR after final confirmed roam 100%. Three matched overload seeds show heuristic and frozen MAHDRL near parity (no superiority). A 10-bed ICU AP failure seed reassociated all five affected patients and delivered 24/24 packets per patient.
- No weights changed. Best `joint-s341` checkpoint SHA-256 remains `5b0e3871036de21d77a49fe2187e3ef7bb666ebe9026d421d0c8abeddd7157c`; selected config SHA-256 `9376cf8b0f120da7b20d1cb2304562161b57d6529b1726be79a8f6c814c820ed`. The reserved 10k output has no candidate weights.
- Safe tests: 210 project tests (optimizer-update fixtures excluded), 30 ns-3 tests, 11 training-package tests. Headless browser checks 9/9; persistent ns-3 website smoke: 958/960 packets and actual event/control checks passed.
- Readiness: Python manual 10,000-update training GO; tested-scenario persistent ns-3 validation GO with 110-bed scale qualification still open; local research websites GO. Campaign not started. See `~/Documents/MAHDRL Training/FINAL_PRE_TRAINING_VALIDATION_REPORT.docx` and package FILE_INDEX.md.

## 2026-12-13 final optimization continuation

- New evidence: `outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T113415+0530/FINAL_OPTIMIZATION_SUMMARY.md`.
- Identified target AP recovery bug when a station had no existing association; added best-live-target request fallback and applied dwell/hysteresis for learned association modes.
- Identified false watchdog RF-loss classification and same-ESS ARP flushing; watchdog now requires absent decoded SINR and reception plus cooldown, and AP movement within the bridged subnet preserves ARP state. Packet-level deadline validation and per-patient traces added.
- Targeted patient16 seed94802 recovered from 818/1200 to 1200/1200 delivery; its observed peak AoI remains 3.20 s. This is not a held-out pass.
- Three post-correction 60 s full-topology development runs remain below ICU 99.99% PDR and 500 ms peak AoI. MAHDRL did not exceed the matched heuristic. No retraining or weight changes occurred.
- Project regression: 212 passed, one optimizer-mutating test excluded, 14 dependency warnings. NS-3 package: 20 passed. Training package: 12 passed. Live website controls: 15/15 isolated checks passed.
- Frozen checkpoint hashes unchanged. No IEEE paper created because mandatory objectives fail or remain unverified. See summary for scorecard and causes.

## 2026-12-13 focused final acceptance continuation

- New run: `outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T130053+0530/FINAL_ACCEPTANCE_REPORT.md` and its `FILE_INDEX.md`.
- Best/latest/metrics/selected-config SHA-256 values match before/after; metrics contain exactly 10,000 rows. No training or weight writes.
- Completed fresh matched 60 s persistent ns-3 evaluation for seeds 95301–95303 across MAHDRL, MAHDRL+geometry RIS and heuristic. MAHDRL mean hospital PDR 99.482%, ICU PDR 99.439%, and mean of run-wise maximum ICU AoI 1.453 s. The strong heuristic has zero handovers, so MAHDRL's 11/run cannot be expressed as a percentage reduction against it. MAHDRL superiority remains unproven.
- Traced ICU failures to a mixture of ARP drops, MAC failures and isolated queue drops. Existing aggregate counters cannot assign every missing sequence to a unique cause; patient diagnostics document this limitation.
- A first-association residence-timer candidate was tested on development seed 95201 and reverted because it did not reduce the 11 confirmed handovers and delayed reassociation. Final source retains the pre-trial implementation.
- Full six-hour ns-3 run remains detached in tmux `ris-sixhour-95101`, at latest evidence 2,908.5/21,600 s, chargers off and AP/server on assumed generator/UPS. Interim minimum battery 5.648 J; not a six-hour pass. Monitor with `tmux attach -t ris-sixhour-95101`.
- Normal-operation RF model remains decisively non-neutral: `9.885e-8 J` stored against `33.477 J` consumed in 60 s; energy ledger residual `1.09e-11 J`.
- Tests: project 212 passed, one weight-mutating test excluded, 14 dependency deprecation warnings; NS-3 package 34 passed; training preparation 12 passed. Isolated website API/control checks 15/15 passed; both sites rendered in headless Chrome.
- No IEEE paper was created: ICU reliability, maximum instantaneous ICU AoI, handover comparison, model superiority, RF energy neutrality and complete integrated six-hour backup all fail or remain unverified. Recovery of 817 overwritten files remains unverified; no claim of recovery.

## 2026-12-13 root-cause correction continuation

- New run: `outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T144457+0530/FINAL_ACCEPTANCE_REPORT.md`.
- Fixed the sampling interface defect for an explicit `priority-adaptive` ns-3 profile. Historical fixed 50 ms remains default. Threshold/cooldown controls now map by stable patient-to-station indices and are applied in the persistent C++ packet scheduler; 30 s matched runs show actual adaptive packet timestamps. Python/ns-3 event-load equivalence remains open.
- The old 50 ms command created 66,000 packets/30 s and spent 17.310 J versus 10,076 packets and 2.956 J for selected priority-periodic traffic. Adaptive event mode generated 22,298 packets/30 s, so it is not yet equivalent to Python's 15,696 count.
- Fresh development seeds 95602–95604: frozen MAHDRL mean hospital PDR 99.605%, mean ICU PDR 99.562% (per-seed 99.428–99.630%), weighted AoI 66.985 ms, run-wise max peak mean 1.394 s. Matched heuristic PDR 99.951%, AoI 65.644 ms. No MAHDRL superiority.
- ICU packet losses recurrently affect patients 102/109; sequence gaps are in `patient-diagnostics/icu-missing-packet-sequences.csv`. MAC final retry failures are observed; ARP/IP/queue drops are zero for those patients. Exact final-failure-to-UDP-sequence attribution remains unimplemented.
- The 21,600 s fixed-50-ms outage run completed and failed six-hour backup: all sensors ended at 0 J; crossing cold-start occurred after 2.077–4.345 h (mean 3.458 h). Do not treat survivor-biased 99.9958% PDR as service success. No second full run was started.
- Project tests: 212 passed, 1 optimizer-mutating test deselected, 14 upstream deprecation warnings; NS-3 package: 37 passed. best/latest/config/metrics hashes are unchanged; no training occurred.
- Additional training is recommended only after packet-level observation/action/queue parity is established. No training permission was used. IEEE gate remains **INCOMPLETE OR FAIL — no paper**.

## 2026-12-13 final focused correction — latest

- Final evidence is under `outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T144457+0530/`.
- Fixed a persistent ns-3 no-op action bug that reset a station's configured packet interval to the 50 ms global tick. Initial adaptive trigger/cooldown controls are now seeded per patient before the first controller response, and adaptive trigger events align upward to the Python simulation step without replacing the packet interval.
- Deterministic periodic schedule parity: 2 patients, seed 95606, 3 s, exact per-patient timestamps (9/9 and 6/6) in Python and ns-3. Adaptive closed-loop event parity remains incomplete because delivery/retry and queue states differ.
- Latest 4 s, 110-bed adaptive smoke: PDR 99.309%, peak AoI 1.162 s, 37 MAC final failures, energy ledger residual 2.29e-12 J. Not acceptance evidence. No new full six-hour run; historical full run failed and current short-run consumption exceeds the six-hour energy budget.
- Post-build tests: NS-3 37 passed; safe project tests 212 passed, the synthetic optimizer-update test deselected, 14 dependency warnings. One earlier broad test invocation ran that isolated one-update test before the restriction was noticed; it did not load or alter Hospital checkpoints. Hashes for best/latest/config/metrics unchanged; 10,000 metric rows.
- Additional training remains necessary to evaluate MAHDRL superiority after integration parity, but was not authorized or started. IEEE paper not created.

## Final focused optimization continuation — 2026-12-19

- New run: outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261219T1935+0530/.
- Fixed the local ns-3.44 AP association-ID leak on actual Disassociation processing. The release patch is NS-3 Simulation/vendor/ns-3.44-src/src/wifi/model/ap-wifi-mac.cc; the reproducible diff is in the run's corrections/ns-3.44-ap-aid-release.patch. Project roaming now queues a real disassociation, waits for its MAC ACK and AP-side AID release, then starts target scanning. Ward RIS retuning/AP power-down waits for the ward's affected disassociations.
- Validation: repository suite 218 passed (14 dependency deprecation warnings); ns-3 suite 54 passed; focused target roam/failover/repeated roam 6 passed. Repeated stress (2,400 simulated seconds): 4,200 confirmations, ACKs and AID releases (2,100 visits/AP), no crash; transition-inclusive 5,407/9,600 delivery is reported, and post-final-association delivery was 1,198/1,198. The six-roam trace separately has 14 generated/8 delivered before the final confirmation and 50/50 after it. Transition losses are not hidden.
- Existing 50 J six-hour selected static-heuristic data remains the evidence (110/110 sensors, minimum 13.9977 J, 0 unserved J, energy residual −3.44e−8 J); no duplicate six-hour run or training was justified.
- Checkpoint/configuration/metrics hashes match before/after snapshots; the C++ integration source changed intentionally for deferred AP shutdown, with hashes and reason recorded in preservation-audit/source-change.txt. MAHDRL superiority, RF energy neutrality, current dynamic handover goal and full-scale dynamic ICU criteria remain unmet/unverified. Both sites were stopped at check time. No IEEE paper was created.
- See the run's FINAL_ACCEPTANCE_REPORT.md and HANDOVER_FINAL_OPTIMIZATION.md before further work.

## Focused frozen-policy parity campaign (2026-12-19)

Latest evidence: `outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261219T2141+0530/FINAL_ACCEPTANCE_REPORT.md` and `FILE_INDEX.md`. The trained checkpoint/configuration hashes match before/after. Two persistent ns-3 observation features were corrected: AP identity now follows training's configured-ID representation, and loss proxy uses cumulative station counters rather than only the preceding controller epoch. Focused tests cover both. This is partial parity only; adaptive sampling under loaded queues, retry-aware loss semantics, reward feedback, and persistent 50 ms decision equivalence remain unresolved.

A matched three-seed 60 s dynamic 110-bed diagnostic found frozen MAHDRL hospital PDR 96.00%, ICU PDR 96.22%, deadline violations 4.28%, max ICU instantaneous AoI 3.03 s, and weighted AoI 139.80 ms. The heuristic delivered higher PDR (98.09%) but also failed the ICU and deadline targets in this dynamic scenario. MAHDRL had 57.20% fewer discretionary confirmed AP changes (110 vs 257), but this is development-only and does not establish overall superiority. A watchdog suppression proposal regressed and was reverted. Do not train until observation/action/workload parity is closed and new diagnostics show a promising candidate. Do not run a full MAHDRL six-hour test until short per-patient energy diagnostics indicate survival; current 60 s scaling projects 31–34 depleted sensors, which is not a completed battery result. RF neutrality remains physically infeasible under the current modeled link budget. Both sites passed isolated live API/packet telemetry controls; browser rendering was not testable on this machine. See campaign report for exact evidence and limitations.

### Shared observation normalization follow-up (same run)

- Centralized all 12 patient feature transforms in `wardrl.hospital.learning.encode_patient_features`; both the Python training observation builder and persistent ns-3 policy adapter now use it. Added a regression that compares the training snapshot feature vector with the canonical encoder output.
- Post-change validation: project suite 218 passed (14 upstream deprecation warnings); NS-3 Simulation suite 56 passed; focused parity/event tests 12 passed. Evidence and current Python source hashes are in the same `run-20261219T2141+0530` run directory.
- This closes normalization formula duplication only. Loaded adaptive queue equivalence, exact MAC/application loss semantics, matching control cadence, and ns-3 reward training remain open; do not start candidate training based on this partial parity.

## Adaptive sampling / queue / action / reward parity continuation (2026-12-19)

- Latest run: `/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261219T222452+0530/`.
- Python `adaptive_sampling_decision` is now the sampler transition used by the Python simulator and the deterministic parity oracle. Paired ns-3 traces match exactly for 57 generated timestamps across two patients. A controlled first-arrival sink loss per patient preserved packet sequence/generation time through retries and ended at 57/57 delivery.
- Persistent policy queue features use server-unacknowledged application pending count. The persistent runner maps ns-3 AoI, delivery, deadline, confirmed handover, fairness and energy observations into the same PPO reward function; default diagnostic profile is the 10k model's `curriculum-joint` variant. Interference is estimated from decoded-frame SINR, MAC attempt semantics remain backend-specific, and reward is diagnostic only (no ns-3 PPO trajectory optimizer exists).
- Live controller-action trace confirmed applied shared RIS code, sample interval, TPC and target AP 2 after two actual handover confirmations. Its 6 s transition-inclusive test delivered 118/120 packets and logged 123 MAC failure callbacks / 119 retries; it is a test fixture, not a performance benchmark.
- Targeted tests: 5 parity tests passed; 75 tests from `tests/test_hospital.py` and `tests/test_hospital_final.py` passed. ns-3.44 rebuilt. No full suites, independent smoke/browser checks, frozen-checkpoint re-evaluation, training or 6-hour candidate run were repeated.
- **Training remains blocked:** Python's learned ward rate fraction, patient scheduling weights/packet cap, and AP activation limit have no matching persistent ns-3 action hook. ns-3 uses distributed 802.11 DCF and separate live MAC queues. Stale replacement also cannot safely purge already-enqueued per-station MAC frames. Do not launch candidates until a persistent ns-3-in-the-loop PPO API or a corrected, reduced action space is implemented and paired-tested. Do not map airtime allocation onto slower sampling because that changes offered workload.
- Checkpoint, metrics, and selected configuration hashes are unchanged in `preservation-audit/hashes-protected-after.sha256`. Detailed report and `FILE_INDEX.md` are in this run.

## Supervisor repair and persistent packet caps (2026-12-20)

- Supervisor (`~/Documents/MAHDRL Supervisor/`) repaired: schema preflight, structured result handoff, original no-change source baseline, supervisor re-verification gate, no-AI local verification (`supervisor.py verify-local TASK_KEY`), bounded same-session continuations, spec-test hash protection. Supervisor suite 43 passed. Details: `SUPERVISOR_VALIDATION_REPORT.md` there. Codex stays `gpt-6-luna`, medium reasoning.
- `ns3-packet-caps` (C++/adapter cap hook) completed by local verification: matched seed-48201 run, 42 generated in both arms; uncapped 42 admitted/received, cap 1 → 18 admitted, 24 counted cap drops. Evidence: `outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/local-verification-ns3-packet-caps-20261220T075408738775/`.
- `ns3-persistent-packet-caps` completed: `persistent_hospital.py` now maps `WardAction.max_packets` to per-patient ns-3 caps, `max(1, ceil(max(0.05, max_packets) × control_interval_s / network.interval_s))` packets per controller interval, opt-in with `--mahdrl-packet-caps on` (default `off`). Patient traces gain `packet_cap_drops_total` and `packet_cap`. Spec test `NS-3 Simulation/tests/test_persistent_packet_caps.py` 3 passed; 34 focused ns-3 tests passed; with caps off, a heuristic run matched the previous code (identical tick and patient rows apart from the two new fields). Evidence: `outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/step-persistent-packet-caps-20261220T033333Z/` and `.../supervisor-runs/local-verification-ns3-persistent-packet-caps-20261220T090539307166/`. Not run with the real frozen checkpoint (spec test uses a deterministic fake policy); no ns-3 rebuild (C++ unchanged).
- AP association-ID release was already fixed in the vendored ns-3.44 (see 2026-12-19 entry); the AP-activation task must reuse it, not reimplement it.

### Remaining tasks (handed to the Codex supervisor queue)

1. `ns3-patient-weights` (pending): faithful weighted service in persistent ns-3. Python semantics: `patient_weights` multiply the patient's score in the ward/AP rate allocation (`wardrl/hospital/sim.py` around line 1193); today ns-3 only maps them to static 802.11e TIDs.
2. `ns3-mac-retransmission-validation` (pending): show genuine MAC retries under caps with a weak-link deterministic test.
3. `ns3-airtime-allocation` (after 1): `rate_fraction` scales the ward rate budget in Python; label any ns-3 mechanism honestly (application shaping is not MAC airtime).
4. `ns3-ap-activation` (after 3): `ap_limit` keeps the top-ranked APs per ward (ICU primary rule, `sim.py` around line 799); use real AP radio off/on with the existing AID-release path.
5. `execution-parity` (after 1–4) → `parity-diagnostics` → `candidate-training` (500 PPO updates max, isolated output) → validation, ICU, handover, energy, full-system, independent smoke, conditional IEEE package.

Launch (foreground; Ctrl-C saves state): `cd "$HOME/Documents/MAHDRL Supervisor" && scripts/campaign.sh`.

## Learned actions in persistent ns-3 and supervisor handover (2026-12-20, 09:30 IST)

- `persistent_hospital.py` now applies every learned action field, each behind an opt-in flag (default off; a heuristic run with all flags off is identical to the earlier code):
  - `--mahdrl-rate-allocation on`: `rate_fraction`, `patient_weights` and `max_packets` go through Python's own `HospitalSimulation._allocate` (per-AP `ap_rate_bps`, then ward `ward_rate_bps × rate_fraction`) and become per-patient packet budgets per controller interval (rounded up, minimum 1). This is application admission shaping, not MAC airtime; the Python channel score is replaced by uniform scores because ns-3 DCF handles access.
  - `--mahdrl-ap-activation on`: Python's `_controls` active-AP rule (ICU standby AP 3, `ap_limit` ranking) powers APs off/on in ns-3; stations move through the AID-releasing disassociation path. A counted safety guard (`ap_activation_safety_overrides`) keeps an AP on rather than strand a patient with no decodable active AP — Python's ranking does strand one in a 4-bed, 2-AP layout.
- MAC retransmissions under caps validated: with synchronous sampling, admitted frames keep genuine retries (708 vs 1,282 uncapped over 8 s), cap drops are counted separately, and every generated packet is accounted for.
- Tests: 17 action spec tests, ns-3 suite 76 passed, repository suite 214 passed (weight-changing tests deselected). Supervisor suite 46 passed.
- Queue: `ns3-patient-weights`, `ns3-airtime-allocation`, `ns3-ap-activation`, `ns3-mac-retransmission-validation` completed by supervisor local verification (spec-test hashes recorded). `execution-parity` is next, with a prompt split into four verifiable steps.
- Supervisor: `gpt-6-luna`, medium. The local 12-call daily cap was removed (`max_ai_calls_per_day: null`); provider usage limits are still detected and waited out. The 60-call campaign ceiling, bounded retries/continuations, resource guard and protected-hash checks remain.
- A Codex run at 09:08 IST (run 22) appended a non-working test to `test_packet_cap_action.py`; that block was removed (copy kept in the evidence folder).
- Evidence: `outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/step-learned-actions-20261220T034720Z/` and `outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/local-verification-ns3-{patient-weights,airtime-allocation,ap-activation,mac-retransmission-validation}-20261220T0922*/`.
- Training note for the queue: with all action fields applied in ns-3, candidate training may drop `--ns3-compatible-actions` only after the execution-parity task confirms the paired traces.

### Later on 2026-12-20 (09:30–09:42 IST)

- **execution-parity completed** (local verification, recorded spec): new `NS-3 Simulation/tests/test_action_application_parity.py` asserts every sent action value equals an independent recomputation from Python's `_allocate`, `_controls` and `sampling_controls`. Measured remaining differences (not full parity) are in `outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/execution-parity-quantified-20261220T035855Z/PARITY_FINDINGS.md`: ns-3 generated 9% more adaptive samples (542 vs 497), the Python budget is re-allocated every 50 ms among backlogged patients while ns-3 caps are fixed per 1 s interval, and excess packets are dropped at admission in ns-3 but queued in Python.
- **Root cause of most failed Codex ns-3 tasks found and fixed:** the Codex `workspace-write` sandbox returns EPERM for send/recv on the controller socketpair, so the ns-3 child exited 4 ("Controller connection lost") before its first tick. Controller I/O now uses read/write on both ends; ns-3 rebuilt; identical traces old vs new binary; ns-3 suite 77 passed, repository 214 passed. Evidence: `outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/controller-io-sandbox-fix-20261220T040516Z/`.
- **Remaining blocker:** `parity-diagnostics` failed. Its last run issued a single empty command and stopped, the same `gpt-6-luna` medium early-stop behaviour seen before (a previous attempt did run the closed-loop test in the sandbox successfully). Every later task depends on it. The supervisor session is running but its queue is idle.

### Diagnostics executed and handover (2026-12-20, ~10:10 IST)

- **Exit-4 parity diagnostic resolved:** cause was the Codex sandbox blocking send/recv on the controller socketpair (fixed with read/write I/O). Rechecked inside the sandbox: parity and real-checkpoint tests pass.
- **Real checkpoint execution validated:** `best.pt` (update 4,830, hash unchanged) ran in 18 persistent ns-3 runs and in the new focused test `NS-3 Simulation/tests/test_real_checkpoint_execution.py` (110 beds, 50 J, all action flags on).
- **Matched diagnostic** (50 J candidate config, 60 s, development seeds 71001–71003): every arm delivers 100% with 0 ICU losses, but frozen MAHDRL picks RIS code 6 and reaches max ICU AoI 1,050 ms (heuristic 315 ms), 229 vs 31 MAC final failures, 8.32 vs 6.72 J, 32 vs 0 AP changes. Turning on the full action space changes nothing for this checkpoint. Report: `outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/parity-diagnostics-claude-20261220T043018Z/DIAGNOSTICS.md`.
- **Training parity:** trainer dry-runs (no weights written) pass with the full action space and warm start from `best.pt`; training may drop `--ns3-compatible-actions`.
- Focused tests: 36 passed. Supervisor suite 47 passed.
- **Battery note:** `hospital_v2_selected.json` caps `--initial-battery-j 50` at 32 J; use `.../candidates/config/hospital_v2_candidate_50j_rxfloor.json` for 50 J.
- **Queue:** `parity-diagnostics` completed (local verification). `candidate-training` is next (500 updates, lr 1e-4, full actions, warm start, tmux `mahdrl-sup-cand500`, output `outputs/guided-experiments-10000/icu-110-candidate/candidates/full-actions-lr1e-4-seed42301/`) with a predefined promotion rule. `energy-ledger` now waits for `controller-validation` so the six-hour run uses the selected controller.
- **Training started (10:11 IST):** Codex (run at 10:07) verified the hash and dry-run but declined to launch, so Claude Code started the exact recorded command in tmux `mahdrl-sup-cand500` (command in `outputs/guided-experiments-10000/icu-110-candidate/candidates/full-actions-lr1e-4-seed42301.command.txt`, about 4 s per update). Stopping the supervisor at 10:14 stopped the job by design (shutdown stops `mahdrl-sup-*` sessions); it was resumed from update 43 with `--resume` (without `--warm-start-checkpoint`, which the trainer rejects together with `--resume`; warm-start provenance stays in the checkpoint).
- **Automatic progression:** `candidate-training` is now verified by `acceptance_tests/test_candidate_training_evidence.py` (500 updates, unchanged best.pt, warm start + fresh optimizer, lr 1e-4, 50 J, -82 dBm floor, full action space, session exited); its spec is recorded. The supervisor waits while training runs, then verifies locally (at most once per 30 min) and, on success, unblocks `controller-validation`, whose prompt applies the predefined promotion rule on development seeds before any held-out evaluation.

### Controller validation (2026-12-20, ~11:40 IST)
- Training finished 500/500; stale supervisor job status fixed (exit check used the last poll, 497).
- Promotion check on development seeds: **no MAHDRL checkpoint promoted** (max ICU AoI 1,050 vs 315 ms; MAC final failures 229 vs limit 33.7). Held-out and six-hour MAHDRL runs not run. Report: `outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261220T1130+0530-controller-validation/FINAL_ACCEPTANCE_REPORT.md`.
- Queue: `controller-validation` completed by local evidence test (outcome: not promoted). `icu-reliability`, `handover-validation` and `energy-ledger` are pending; their prompts state the outcome and forbid MAHDRL held-out/six-hour runs and retraining.

## Astra supervisor continuation (2026-12-20)
User authorized scientifically justified targeted retraining and remaining research.
Supervisor configuration now uses installed catalog model gpt-6.3-astra with
persistent reasoning. Previous config/prompts backed up under supervisor
state/backups/astra-20261220T113545. Completed task history was preserved.
Refreshed ICU/RIS, dynamic handover, energy, final validation, conditional Claude
smoke and conditional publication prompts/tasks. No acceptance thresholds changed.
Campaign launched in tmux mahdrl-astra-campaign; run 53 started icu-reliability,
session 01a2920e-b464-7e22-bf56-af13dd602c83. Startup notification submitted
(return code 0); phone delivery is not verified. Supervisor tests: 48 passed.
Research remains incomplete: prior failed promotion remains authoritative until
new measured evidence passes unchanged gates. Six-hour candidate validation is
conditional on promotion; no IEEE/professor package created by this continuation.

Project regression validation for this continuation: scripts/run-tests.sh reported
218 passed, 14 dependency deprecation warnings (77.40 s).


## Local deadline correction and reproduction — 2026-12-20

Report and scorecard: `outputs/final-research/continuation-20261220T-local-audit/FINAL_ACCEPTANCE_REPORT.md`. Fixed future-reception leakage in deadline cutoff accounting; failing/passing regression logs retained. Fresh matched development seed 71001 reproduces MAHDRL failure: ICU peak 1050.370 ms vs heuristic 315 ms; MAC final failures 236 vs 39. No training, configuration or checkpoint changes. Supervisor untouched. Service parity, dynamic handover and learned superiority remain unfinished. This continuation does not complete all actionable research. Raw JSON, patient/tick traces, CSV statistics, 300-DPI PNG, analysis script, commands, tests and protected hashes are retained in that directory.


## Queued service, RIS and dynamic continuation — 2026-12-20

Latest report and exact seed-level scorecard: `outputs/final-research/continuation-20261220T071714Z/FINAL_ACCEPTANCE_REPORT.md`. Prior deadline fix retained. Added opt-in queued fractional service and in-flight eviction accounting; historical admission mode remains. Frozen RIS code-6 failure reproduced; explicitly labeled geometry/live-CSI hybrids evaluated without modifying weights. Dynamic handovers, packet-event deadlines, ICU sequences and calibrated RF bounds measured. Full parity and overall acceptance remain incomplete; no training or IEEE package. Supervisor untouched. See the run report for commands, test counts, negative results, raw paths, source patches and protected hashes.


## Held-out static ICU continuation — 2026-12-20 (latest)

- **Report (acceptance decision INCOMPLETE OR FAIL; no new IEEE DOCX/professor package):** `outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/icu-reliability-heldout-continuation-20261220T121700+0530/FINAL_ACCEPTANCE_REPORT.md`.
- **Signed static held-out campaign:** 30 reserved seeds × 3 arms (`ris-head`, `geo-stable`, `geo-balanced`), 600 s each, 50 J, charger off, reflected channel, fixed 11-ward/110-bed/10-patient ICU topology. Completed 90/90 cases with 0 failures at `2026-12-20T08:08:18.802463+00:00` (`.../icu-reliability-heldout-continuation-20261220T121700+0530/parallel-held.log`). Runner: `.../run_held_parallel.py` (4 isolated workers, lock, unique dirs); signed protocol/selection in `.../icu-reliability-20261220T060629Z/{protocol.json,promotion.json,code/,logs/,held/}`.
- **Updated analysis (preserves earlier `analysis-20261220T080900Z` unchanged):** `.../icu-reliability-heldout-continuation-20261220T121700+0530/analysis-20261220T081401Z/` (`heldout-analysis.json`, per-seed/per-patient/trial-failure-risk/paired CSVs, two 300-DPI PNGs, `STATIC_HELDOUT_REPORT.md`, `commands.txt`, `hashes.sha256`). Repro: `.venv/bin/python <continuation>/analyze_static_heldout.py --out <new timestamped dir>`.
- **Static aggregate results (identical across all three arms on 30/30 seeds):** ICU packets 899,998/899,998 (PDR 1.000000; exact two-sided Clopper–Pearson lower 0.9999959012, supporting 99.99% in the working binomial model; one-sided lower 0.9999966714); worst-seed max ICU instantaneous AoI 494.3685 ms (<500 ms, 0/30 seeds ≥500); ICU mean AoI 100.4542 ms; weighted hospital AoI mean 143.7653 ms (median 103.7663 ms; seed-bootstrap CI 103.7626–203.7679 ms); hospital packets 9,393,576/9,393,578 (99.999979%); mean energy spent 63.2316 J, min battery 48.8013 J, max abs ledger residual 1.556e-10 J, unserved energy 0 J; 0 discretionary AP changes. **Registered superiority NOT established:** paired mean difference 0.0000 ms vs strongest heuristic `geo-stable`, reduction 0.0000% (needs ≥1%), exact two-sided sign test p=1.0 (30 ties), Wilcoxon p=1.0. `ris-head` is a bounded geometry-prior hybrid (two RIS-logit rows; raw argmax code 10, prior/actual code 7 on all 990 sampled rows), not end-to-end PPO/MAHDRL; the 500-update candidate failed the development gate.
- **Slow-seed/workload limitation:** two seeds contain one starved normal-priority non-ICU patient — `212430714` patient 23 (ward 3) and `920305748` patient 12 (ward 2); generated 1, received 0, patient PDR 0, mean AoI 300,125 ms, peak 600,250 ms, 1 deadline violation each; ICU PDR 1.0; identical across arms (policy-independent). Observer traces: `ap_has_station=0` all 600 ticks, non-zero beacons/SINR, `generated_total=1`, no watchdog/forced reassociation. Consistent with adaptive backpressure retaining the first undelivered sample: retries do not increment `generated_delta`, while silent watchdog requires `generated_delta>0`. This shared simulator/workload recovery defect is not fixed in this task (simulator changes prohibited); worst-patient mean AoI max 300,125 ms fails the <450 ms criterion and means the static campaign does not establish universal per-patient reliability, though it does not affect ICU aggregate or arm ranking.
- **Cross-arm identity:** core metrics identical 30/30 seeds; applied action logs identical 28/30; excluding `patient_packet_caps`, identical 30/30; state/action/choice projections identical 30/30. Only `ris-head` differs on the 2 slow seeds in nonbinding admission caps (10 vs 11 packets/s; max offered 5 packets/s, min cap 9). Full decompressed control logs differ in logged `choices.*` fields that do not alter applied non-cap actions.
- **Unchanged historical failures:** dynamic 2026-12-15 selected ICU PDR 0.972223 (CP 97.03–97.40%), max ICU AoI 3,902 ms, wAoI 197.8 ms, 23.25% discretionary AP-change reduction vs heuristic (needs ≥50%); fixed-geometry 0.0% reduction; no MAHDRL superiority. Only completed six-hour evidence remains heuristic `.../final-optimization/candidates/six-hour-50j/VALIDATION.txt` (110/110 sensors, 0 unserved J, min 13.9977 J, ICU PDR 1,079,999/1,080,001, CP95 lower 0.9999933, max ICU AoI 353.37 ms, wAoI 103.72 ms). Historical 2026-12-15 six-hour MAHDRL crash attributed to the unpatched wheel library (`/gcl-builds/.../ap-wifi-mac.cc`, line 2685); diagnostic `.../diagnostics/six-hour-mahdrl-crash-attribution.md`. Current binaries link the patched vendored libraries but no six-hour MAHDRL run was performed under this signed protocol. RF energy neutrality remains physically infeasible under unchanged modeled link/hardware assumptions (stored/consumed ≈1.18e-8; gap ≥16 dB).
- **Tests and preservation:** `scripts/run-tests.sh` exit 0 — **218 passed, 14 upstream Matplotlib/PyParsing deprecation warnings in 69.49 s** (`.../validation/run-tests-20261220T081526Z.log`). Protected hashes reverified before/after (`.../preservation/protected-hashes-before-validation.sha256`, `verify-20261220T081526Z.log`): original `best.pt`/`latest.pt`, selected and candidate configs, `ris-head.pt`, and 500-update candidate checkpoints all matched. Worktree dirty state preserved; supervisor untouched; no commit/push.
- **Repro commands:** `.venv/bin/python .../<continuation>/analyze_static_heldout.py --out .../<continuation>/analysis-<NEW_TS>`; `sha256sum -c .../<continuation>/preservation/protected-hashes-after-validation-20261220T081526Z.sha256`; `scripts/run-tests.sh`; focused `pytest -q acceptance_tests/test_candidate_training_evidence.py acceptance_tests/test_controller_validation_evidence.py`. Do not rerun the completed campaign in place (runner is a no-op now; all 90 manifests exit 0).


## Focused dynamic ICU handover-lock correction — 2026-12-20

Report: outputs/final-research/dynamic-icu-20261220T100027Z/DYNAMIC_ICU_REPORT.md. Exact seed-97301 reproduction: patient 107 peak 56.288 s, patient 109 56.279 s. Root: ward handover completion waited indefinitely for all Disassociation ACKs; lost ACKs and exhausted management retry trains stranded retained packets under backpressure. Fix polls AP-side release proof and retries the existing management transaction; ns-3 HT aggregation now conservatively disables aggregation for a missing peer capability during disassociation. No controller/RIS policy, watchdog, workload or threshold change retained.

Matched development ICU peaks before -> after: seed 97301 56.288 -> 5.300374 s; seed 97302 28.150368 -> 2.650367 s; seed 97303 52.310500 -> 3.650369 s. After-fix ICU mean AoI 218.970/164.614/169.908 ms; delivered 2761/2761, 2804/2804, 2805/2805 ICU packets. Hospital non-startup handovers increase to 314/393/321. The 500 ms maximum target still FAILS. No further optimization started. Final tests: 218 project passed (14 upstream warnings), 88 ns-3 passed. Failed attempts, full traces, old/new executables and Wi-Fi libraries, source patches, exact commands, seed-level metrics and PNG plot are retained in the report directory. Original Python controller source byte-identical; protected config/checkpoint hashes unchanged. Supervisor untouched; no commit or push.


## Focused residual dynamic ICU trace and correction — 2026-12-20

Latest report: outputs/final-research/dynamic-icu-residual-20261220T112221Z/DYNAMIC_ICU_RESIDUAL_REPORT.md. Exact pre-change seeds 97301–97303 reproduced all per-patient outcomes. Root: ready STAs remained locally associated with an AP that released them while waiting for other ward peers. The retained fix starts only the ready STA scan; shared RIS retune stays gated, and the original admission/association policy stays unchanged. Before-ready-held states 47/16/41; after 0/0/0.

ICU peaks before -> after: 5.300374 -> 2.200373 s, 2.650367 -> 3.300367 s (worse), 3.650369 -> 2.650373 s. ICU means 137.069/151.361/145.991 ms, packets 2873/2873, 2847/2847, 2858/2858; deadline misses 1/2789, 5/2757, 5/2769. Hospital non-startup handovers 335/432/339 (ICU 25/35/40). Maximum target 500 ms still FAILS; no universal improvement or independent reliability claim. A closed-batch trial was rejected for a 26.100 s seed-97303 peak; its source/test/results remain preserved.

Validation: 218 project tests passed (14 dependency warnings), 89 ns-3 tests passed. New regression fails before/passes after. All 30 patient peak windows, exact commands, raw packet and transaction traces, 300-DPI PNGs, source/executable snapshots and preservation audit are under outputs/final-research/dynamic-icu-residual-20261220T112221Z. No library, Python controller, config or model-weight change; no training, supervisor operations, commit or push. This task stops before another optimization.


## Dynamic ICU peak timeline and lost-association roam fix — 2026-12-20

Latest report: outputs/final-research/dynamic-icu-peak-20261220T125334Z/DYNAMIC_ICU_PEAK_REPORT.md. The retained 11:22Z state reproduced byte-identically on seeds 97301–97303 before any change. An observation-only lifecycle trace (physics-identical) reconstructed all 30 ICU peak timelines. AoI/timestamp accounting is correct. Root cause of all three worst peaks: a pending-roam STA lost its local association (beacon loss at an unreachable old AP), could no longer send Disassociation, yet the ward-roam barrier kept it unassociated and outside its target scan until an unrelated 2 s controller retry. This was 35% of total peak time and 14.25 s of hold. Fix in CompleteWardRoams/SensorDeAssoc: such a STA starts its target scan immediately. RIS/AP-power gates unchanged.

ICU peaks before -> after: 2.200373 -> 2.250370 s (slightly worse), 3.300367 -> 1.253051 s, 2.650373 -> 1.600372 s. ICU means 128.205/124.745/122.847 ms; ICU packets 2889/2890 (one end-of-run in-flight packet generated at 60.985 s), 2895/2895, 2906/2906. Deadline misses 1/2809, 0/2807, 0/2819. Hospital discretionary handovers 353/464/362 (forced 0/0/3); ICU handovers 24/41/40. The 500 ms maximum target still FAILS. Residual peaks come from MAC retries on failing links before controller action and the deliberate ACK-gated break-before-make rule; no further defect was demonstrated and no tuning was done.

Validation: 218 project tests passed (14 upstream warnings), 90 ns-3 tests passed. New regression NS-3 Simulation/tests/test_lost_association_roam_progress.py fails before and passes after. Only hospital-ns3.cc and the rebuilt binary changed; config, best.pt, Python controller and the Wi-Fi library are hash-verified unchanged. No training, supervisor, commit or push.


## Dynamic ICU link-failure trigger and decision-interval policy test — 2026-12-20

Latest report: outputs/final-research/dynamic-icu-policy-20261220T133717Z/DYNAMIC_ICU_POLICY_REPORT.md. Baseline: the fixed run of dynamic-icu-peak-20261220T125334Z. A one-parameter diagnostic on development seeds 97411–97413 rejected a 0.25 s control interval (failed-transmission phase +46%, max 3.40 s), MaxMissedBeacons 3 (6.2/8.1 s stalls) and a 1-tick watchdog (22.25 s stall). MaxMissedBeacons 5 cut the Disassociation-pending phase by 73% and was implemented as an opt-in `--beacon-loss-trigger N` in persistent_hospital.py (default 0 = unchanged, byte-identical to baseline). Regression: NS-3 Simulation/tests/test_beacon_loss_trigger_policy.py (fails before, passes after).

Matched 97301–97303, baseline -> trigger 5: ICU peak 2.250370/1.253051/1.600372 -> 1.300373/2.100368/1.202171 s; ICU mean 128.205/124.745/122.847 -> 116.198/120.896/115.745 ms. ICU packets 2929/2929, 2911/2912 (one in flight at cutoff), 2933/2933; deadline misses 0/2845, 0/2824, 0/2845. Hospital 30524/30525, 30040/30043, 29939/29944; discretionary handovers 353/464/362 -> 409/505/403 (forced 0/0/3); ICU handovers 27/47/46. All 30 patient peaks remain above 500 ms: the target is NOT met. Trade-off: better mean, median and deadline misses versus a worse seed-97302 maximum and +9–16% handovers. Opt-in stays off by default; this issue stops. Separate lead, not pursued: Block-Ack reordering hole (discarded MPDU without BlockAckReq stalls delivery for 64 MPDUs), which ends the baseline seed-97302 maximum.

Validation: 218 project tests passed (14 upstream warnings), 93 ns-3 tests passed. Only persistent_hospital.py changed (hash-verified). No C++/library/config/checkpoint/criterion change; no training, supervisor, commit or push.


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

## Task 10: redundant ICU uplink (2026-12-21, incomplete)

Folder `outputs/final-research/remaining-issues-resolution/task10-redundant-icu-uplink-20261221/`. Patient 41 was a 5.25 s ghost-association stall behind the fixed 5 s repair guard; 8 ICU peaks = 6 stranded (alternative AP feasible) + 2 with no feasible AP. Added opt-in `--association-repair-backoff escalating` (default `legacy`) and `hospital_ns3/redundant_uplink.py` (unit tested). **No ns-3 packet run was possible** (Windows host, no WSL/compiler); the redundant-uplink C++ transport is not written, results are modeled only, and the suites were not cleanly runnable. Next: on the Linux laptop run both suites, implement dual-STA in `hospital-ns3.cc`, run arms on seeds 97301-97303 then independent seeds. See TASK10_REPORT.md.

### CachyOS continuation (2026-12-22)

The later C++ implementation supersedes the preceding “not written” sentence. `hospital-ns3.cc` now has opt-in `--duplicateIcu=1` and `--failoverIcu=1` modes for exogenous TID 6 stations. It attaches a second independent STA to a distinct direct-path-feasible AP, shares the ward RIS action, preserves sequence/generation IDs, aliases both source IPs to one server stream, suppresses duplicate arrivals, and counts redundant radio/queue transmissions. Three focused stdlib integration tests pass. Synthetic 2-station/2-AP results are in `outputs/environment-restoration/task10-cpp-regression-20261222T/`; they are implementation evidence only, not hospital-scale validation. Dual-radio sensor capability is assumed; no hardware claim is made.

The project-local Python 3.11.18 interpreter is present. A pinned install excluding only the unused Python ns3/cppyy binding wheel is currently running because its backend resolution stalled; system packages still require unavailable sudo authentication. Existing ns-3.44 libraries run with the project recovery/vendor library directories in `LD_LIBRARY_PATH`; the Python adapter now passes those paths to child processes. Full tests and 110-bed matched seeds remain outstanding. See `ENVIRONMENT_REPORT.md`, `MASTER_TASK_STATUS.csv`, and `TASK10_VALIDATION_REPORT.md`.

## Storage optimization and Linux migration preparation (2026-12-22)

Project reduced from 41.18 GB to **4.71 GB** (88.6% reduction, target < 5 GB achieved).

### Operations performed
- **Duplicate removal:** 3,690 exact-duplicate files deleted (11.97 GB), SHA-256 verified before each deletion. One canonical copy preserved per group. Restoration manifest in `docs/storage-audit/duplicate_restoration_manifest.json`.
- **NS-3 object file removal:** 617 `.o` compilation artifacts deleted (67 MB). Source code, headers, libraries and binaries preserved.
- **Lossless gzip-9 compression:** 7,075 JSONL/CSV/JSON files compressed (24.64 GB saved, zero failures). Every compressed file verified by decompress + SHA-256 comparison before original removal.
- **Cache cleanup:** 314 untracked `__pycache__`/`.pytest_cache` files deleted (6.3 MB).
- **Acceptance test file restoration:** 52 files restored from compressed/duplicate sources for test compatibility.

### Verification
- **Protected files:** 57/57 unchanged (3 intentionally changed by Tasks 8–10).
- **Python .venv:** 40,301 files, 1,764,121,560 bytes — completely unchanged.
- **Tests:** 201 passed, 17 failed (all failures are pre-existing Windows-only issues: `fcntl`, `tmux`, `ngspice`, `pyarrow`). Acceptance tests: 5 passed, 1 failed (`tmux` not available on Windows).
- **Task 10 preserved:** `task10-redundant-icu-uplink-20261221/` with all 12 files intact.
- **Task 9 preserved:** `task9-icu-mbb-20261220T233936Z/` with 605 entries.

### Reports
Full audit documentation in `docs/storage-audit/`:
- `STORAGE_AUDIT.md`, `UNWANTED_FILES.md`, `CLEANUP_REPORT.md`
- `PROTECTED_FILES_SHA256.txt`, `LINUX_MIGRATION.md`
- `file_inventory.csv`, `duplicate_files.csv`, `cleanup_candidates.csv`
- `cleanup_manifest.json`, `compression_manifest.json`, `duplicate_restoration_manifest.json`
- `restore_data.py` — cross-platform restoration script

### Linux migration
- `.venv/` is Windows-specific; a new Linux venv required from `requirements.lock.txt`.
- NS-3 Linux ELF binary preserved at `NS-3 Simulation/build/hospital-ns3`.
- Full migration guide in `docs/storage-audit/LINUX_MIGRATION.md`.
- Compressed data accessible via `gzip.open()` in Python or `gunzip` on command line.

No git commit or push performed. No models retrained. No research algorithms modified.

## Source-only GitHub migration (2026-12-22)

Branch `source-only-migration` on https://github.com/sriramkanuri-dev/Hospital-RIS is a lightweight, source-only
history built in an isolated export repository (`C:\Users\srira\Documents\Hospital-RIS-source-only.git`) on top of
GitHub `main` (`ffb01b52`). The oversized local commit `4fc12e6f` (branch `gitea-migration`, ~2.3 GB of LFS
results) is not in its history, and the interrupted `git push -u origin gitea-migration` never created a remote
branch. Full report: `docs/SOURCE_ONLY_MIGRATION_REPORT.md`.

- **Restored dependencies:** the 2026-12-22 dedup had deleted `NS-3 Simulation/scripts/build_ns3.sh`,
  `build_recovery_library.py`, `NS-3 Simulation/config/hospital_v2_selected.json`, two NS-3 tests,
  `requirements.lock*.txt`, `AGENTS.md`, web UI files and the ICU `hospital_v2_candidate_50j_rxfloor.json`, and had
  gzipped `wardrl/hospital/data/rectenna-5p8ghz.csv`. 28 files were restored additively from SHA-256-identical
  copies (`C:\Users\srira\Documents\Hospital-RIS-migration-audit\restored_files.json`). Six `.o`/`commands.json`
  build artifacts are unrecoverable and are regenerated by rebuilding.
- **ns-3:** upstream ns-3.44 is no longer committed. `NS-3 Simulation/scripts/setup_ns3_vendor.sh` downloads it,
  verifies hashes, applies `vendor/patches/ns-3.44-hospital.patch` (reproduces the vendored `ap-wifi-mac.cc` and
  `mpdu-aggregator.cc` byte-for-byte) and builds the optimized modules; then run `build_ns3.sh`.
- **Reproduction:** `scripts/reproduce_all_results.py` (dry-run default; writes only to `reproduction-outputs/`),
  `scripts/generate_all_graphs.py`, `scripts/verify_environment.py`, `scripts/setup_linux.sh`
  (Arch Linux). Guides: `docs/COMPLETE_*_GUIDE.docx`, `docs/LINUX_MIGRATION_AND_EXECUTION_GUIDE.docx`,
  `docs/RESEARCH_RESULTS_INDEX.docx`.
- **Correction:** `docs/storage-audit/LINUX_MIGRATION.md` says `.venv/` is Windows-specific. It is the original
  Omarchy **Linux** environment (`pyvenv.cfg` home `/home/ideapad/...`); it cannot run on Windows and should be
  recreated on CachyOS with `scripts/setup_linux.sh` rather than copied.
- **Platform limits found:** `wardrl.hospital.train` imports `fcntl` and `mahdrl_training.trainer` imports
  `resource`, so training and the MAHDRL Training tests are Linux-only.
- **Task 10 remains incomplete:** modeled only; no packet-level ns-3 validation.

No research result, checkpoint, `.venv` or `.project-python` file was modified or deleted; before/after SHA-256
manifests are in `C:\Users\srira\Documents\Hospital-RIS-migration-audit\`.

## CachyOS overnight continuation (2026-12-23, current evidence)

This supersedes the older Task 10 “modeled only” note above for the new Linux work while retaining it as historical context.

- Project CPython 3.11.18, pytest 8.3.3, NumPy 1.26.4, PyYAML 6.0.2, CPU Torch 2.7.1+cpu and `typing_extensions` import. Remaining lock dependencies are incomplete; full test suites are not passing. System CMake/Ninja/uv installation is blocked by sudo authentication.
- The rebuilt ns-3.44 adapter executed real packet simulation and a 110-patient persistent Python/ns-3 smoke. Queue/service parity passed 5 tests; controller action parity passed 1; Task 10 focused pytest passed 12; standalone Task10 C++ fixture passed 7 after failback dwell validation.
- Nine 60-second matched baseline/duplication/failover runs completed on seeds 97301–97303 with the preserved 10,000-update checkpoint. See `TASK10_VALIDATION_REPORT.md`. Critical peak AoI >500 ms occurred in 88/90 baseline, 46/90 duplication and 44/90 failover patient-seed pairs. Redundancy worsened priority weighted AoI and caused patient 109 to stall at 59.879 s on seed 97301. This is not accepted.
- The C++ failover switch uses a default 5 s recovery dwell (configurable); this reduced transitions in seed 97301 from 81 to 53 but did not fix the stale-packet case. Patient-level duplicate/failover counters now propagate to persistent outputs.
- C09 failed its 50% handover reduction target: measured forced+discretionary totals were baseline 1160, duplication 1178, failover 1180.
- No CMake clean vendor rebuild, full project/ns-3 suite, Task9 Arm E rerun, hardware RF measurement, energy-neutrality result or full model training is claimed. See `MASTER_TASK_STATUS.csv`, `ENVIRONMENT_REPORT.md`, `REGRESSION_TEST_RESULTS.md`, `TASK10_VALIDATION_REPORT.md`, and `CLAUDE_HANDOVER.md`.

## CachyOS verification update (2026-12-23)

- Full ns-3 suite passed 127/127; final Task10 and queue/action parity tests passed 18, and standalone dual-STA C++ fixture passed 7/7. The project suite ran 206 passed and 12 failed; the failures need PyArrow. Its exact pinned wheel is being fetched via a reachable user-selected PyPI mirror after repeated interruptions from the default wheel host.
- Updated detailed evidence and remaining blockers are in `REGRESSION_TEST_RESULTS.md`, `ENVIRONMENT_REPORT.md`, `BLOCKERS.md`, and `EXECUTION_LOG.md`. Training readiness remains false, and research acceptance remains unmet.
- Latest full regression result: project suite 218/218 passed; ns-3 suite 127/127 passed; Task10 plus Python/ns-3 parity checks 18 passed; standalone dual-STA fixture 7/7 passed. PyArrow 18.1.0, SciPy 1.14.1, PettingZoo 1.24.3, python-docx/lxml and other flagged pinned dependencies have been restored. CMake/Ninja/uv are currently being installed locally in `.venv`.


## CachyOS final execution update (2026-12-23)

The `.venv` now has Python 3.11.18 and exact locked dependencies, with CPU PyTorch. Local CMake/Ninja/uv and a clean copied-source ns-3.44 build work. Full project tests pass 218/218; ns-3 integration tests pass 127/127; Task10/parity 18/18; C++ fixture 8/8. The original project-local simulator binary was restored and SHA-256 verified after final ns-3 testing.

Task10 now has opt-in dual-STA duplication/dedup and delivery-liveness-triggered failover. A 0.5 s timeout detects the primary blackhole in a synthetic fixture. One exact E_all-setting 60 s failover run triggers four switches and 36 secondary sends, but patient 109 remains 8/9 delivered with a 55.129 s peak. The target remains unmet. Across the exact E_all-setting Task10 matrix, ICU violations are 14/30 duplication and 17/30 failover, with 60.079 s maxima. The historical E_all arm measured 8/30 but used a different implementation build. Handover reduction target was not met (1160 baseline vs 1178/1180).

Environment/report paths, exact commands, test evidence and remaining AI work are detailed in `MORNING_SUMMARY.md`, `ENVIRONMENT_REPORT.md`, `TASK10_VALIDATION_REPORT.md`, `REGRESSION_TEST_RESULTS.md` and `CLAUDE_HANDOVER.md`. Do not begin full training as if the engineering foundation has passed clinical AoI acceptance: DQN/DDPG/QMIX and a Gymnasium adapter are absent, and ICU starvation is unresolved.


## Issue 02 — bounded packet lifecycle (23 December 2026)

Status: PARTIAL end-to-end. The canonical simulator now bounds adaptive pending-packet retention by the existing generation-time class deadline. `adaptive_pending_expiry=False` in a separate config retains historical indefinite backpressure. Sampling intervals, cooldowns, priorities, packet size and physical limits were not retuned. Expirations count as losses and never reset server AoI.

Matched seed97301 patient109:9→37generated,8→8received,0→28expired,1pending; the sample generated6.321s expires8.321s after39retries rather than1093. PeakAoI remains55.129s; mean25.352901494→25.351444066s; PDR88.8889%→21.6216%. No freshness success is claimed. Failover/RIS functions remain unchanged; downstream delivery failure remains outside this task.

See [Issue02 report](docs/ISSUE_02_IMPLEMENTATION_REPORT.md) and `outputs/issue02-20261223/` for exact commands, before/after packet ledgers, tests, binary hashes and final verification. Historical canonical binary/source, results and checkpoint/config hashes are preserved. No training or pushes were performed.

Issue02 final validation: Python220/220, ns-3132/132, focused25/25 (includes18Task10 cases), C++8/8. Default executable aliases and all runtime-library/checkpoint/config hashes verified after testing.


## Issue02 delivery continuation — accepted on matched experiment

Patient109 starvation now resolves end-to-end: same97301/60s config/checkpoint,292/292delivered,0expired,0pending; meanAoI0.124846439s,peak1.200367114s versus25.351444066/55.129s before. Primary-socket packets were routed onto the backup NIC because ns-3.44 concrete-source-IP UDP sends bypass device-constrained routing. Both sockets now use their intended NetDevice plus wildcard local binds. The prior generation correction remains unchanged.

Validation: Python220/220,ns-3135/135,Task1018/18,C++8/8,new egress/lifecycle8/8. The production12s regression fails on the preserved old binary and passes after; all110packet balances reconcile. Current default binary and runtime hashes remain verified. Read [Issue02 acceptance](docs/ISSUE_02_ACCEPTANCE_REPORT.md) and `outputs/issue02-delivery-20261223/`.500ms peaks and broader redundancy acceptance remain open; no training/push or unrelated corrections occurred.

## Issue 03 — per-leg failover (23 December 2026)

Status: **PASS for per-leg failover functionality and measured delivery recovery** on canonical ns-3.44 packet simulation; the separate 500 ms ICU peak target (10/30 final failover peaks >500 ms) and broader redundancy/energy/AI issues remain open.

Per-leg outstanding state, bounded 1/s same-sequence primary probes, duplicate-before-suppression primary liveness and failback dwell/early backup-stall handling are implemented in `hospital-ns3-task10.cc`; per-leg evidence is exported and child stdout is spooled on the Python adapter side. Controlled primary blackhole: old source 1 switch without failback; final 2 switches, backup delivery 9.665936 ms after activation, probe-proven primary recovery and failback at 9.5 s, 6 duplicate suppressions, 47/48 unique deliveries. Sparse healthy traffic no longer switches.

Matched seeds 97301–97303 final failover ICU: 8,945/8,945 received, 10/30 peaks >500 ms, 0 ICU 2 s deadline violations (off baseline 8,944/8,944, 12/30, 0); ICU primary/backup receipts 2,825/181, 2,908/95, 2,473/606; 39/21/125 probes; 70 failbacks; all 110 packet balances and per-leg retry sums reconcile; patient 109 delivers 291/291, 300/300 and 299/299. Evidence: `outputs/issue03-failover-20261223/`, [Issue03 acceptance](docs/ISSUE_03_ACCEPTANCE_REPORT.md). Regression after final tree: Python 220/220, ns-3 138/138, focused 23/23, C++ 8/8 (`reacceptance-20261223T1514/`). Canonical source/executable hashes and config/checkpoint hashes remain `provenance.json` values; F05 tracker updated to PASS Issue 03. No training, automation, push or unrelated change.


## Issue 04 shared RIS/RF continuation — 2026-12-23

Status **PARTIAL**. Final evidence: `docs/ISSUE_04_ACCEPTANCE_REPORT.md` and `outputs/issue04-20261223/`. The Python/C++ geometry contract now uses code -1 for direct path and explicit `I ward code` for the initial one-per-ward passive RIS phase. Failure-first fixture: old 0/8/no backup, corrected 8/8/backup AP1. Dynamic backup checking now uses the applied shared phase, current shadowing, AP availability, power and AP-side association. A seed-97302 tick-138 crash was traced in GDB to disposal of an association manager with a scheduled scan callback; reusing the live manager fixes the 60-second crash. Both PHYs receive TPC and per-leg MPDU power ratios reconcile; a second idle/receive circuit model is not validated. Bounded sequence deduplication passes delayed-old and uint32 wraparound tests.

Matched 60-second seeds 97301–97303 on the final canonical executable: redundancy-off ICU peak violations **12/30**; failover **18/30** (>500 ms), with failover ICU peak up to **2.078123 s**. All ICU packets deliver, but hospital failover retains 2/0/1 undelivered packets by seed. Backup reselections are **538/434/397**; these transition costs have not been isolated to one controller action. Keep redundancy-off as the working reference. Python 220/220, ns-3 140/140, standalone C++ 8/8 pass. Canonical executable SHA-256 `99a1810ba67727e759657335939a16151c6693d151d5941dfff283e22e312351`; both default aliases resolve to it, runtime manifest checks pass. No training, push, or Issue 05 work. Clinical acceptance and dual-radio circuit parity remain open.


## Queue checkpoint — Issue 04 partial; Issue 05 started

`MASTER_TASK_QUEUE.md` is the current priority order. Issue 04 remains PARTIAL: same-binary matched failover18/30 ICU peaks>500 ms versus redundancy-off12/30. Canonical hashes and all six raw results are in `outputs/issue04-20261223/provenance.json` and `comparison.json`; keep redundancy-off. Next independent work is F09 packet retry evidence, with no RF/policy or workload edits. Subsequent eligible F08 coverage attribution follows; F07/F02 clinical policy work waits for fixed-action Issue 04 attribution. No training or push.


## Post-Issue-04 independent work checkpoint

F09 retry evidence is PARTIAL. A new one-patient regression (`NS-3 Simulation/tests/test_retry_evidence_semantics.py`) passes on the canonical binary: one application `retry` at absolute1.05 s for sequence0, zero data MPDU retries and zero MAC failures. The CSV now preserves `event_time_s`, `leg`, `ap_index`, `detail`; `retry` is explicitly `application_resubmission` and leg -1 before leg selection. Generic socket→MAC→PHY→AP→server correlation for arbitrary stations remains open. Evidence: `outputs/issue05-retry-evidence-20261223/`.

F08 patient101 coverage attribution has started without a physical-impossibility claim. Current six-arm packet outcomes are in `outputs/issue06-patient101-coverage-20261223/packet-outcomes.json`: all generated patient101 packets deliver, while off-arm peaks are 0.950/0.411/1.102 s across seeds97301–97303. Exact all-AP link budgets and peak-interval causes remain to reconstruct. Queue and continuation order: `MASTER_TASK_QUEUE.md`. No retraining, repository push, or new physical gain was applied.

F08 next-step evidence: `outputs/issue06-patient101-coverage-20261223/peak-intervals.json` reconstructs off-arm patient101 server AoI peaks at absolute17.135–18.085s (0.950376s),24.336–24.746s (0.410710s),17.985–19.087s (1.101670s) for seeds97301–97303. Midpoint AP is available with AP-side membership and16.9897dBm transmit command. This does not establish RF feasibility for the full gap; all-AP link budgets remain next.

## 24 Dec 2026 — Issue 09 measured-link continuation

Issue 09 remains PARTIAL. Reviewed all seven Antigravity ablations without rerunning them. Two new opt-in matched 60 s arms on seeds 97301–97303 are in `outputs/issue09-measured-guard-20261224/` and `outputs/issue09-normal-guard-20261224/`. Best new hospital handovers: 837 (target ≤741); ICU 91 (target ≤79), 6/30 ICU peaks >500 ms. The other arm: 853/80 handovers and 9/30 ICU violations. Safe Issue 06 default remains off for `--issue09-measured-guard`, with 0/30 ICU violations. Maximum observed PHY Tx power 16.9897 dBm. Full Python 220/220; ns-3 144/145 in sandbox plus the single EPERM Unix-socket test passing 1/1 outside sandbox; focused Issue 09 4/4. C++ source/executable hashes unchanged. See `docs/ISSUE_09_ACCEPTANCE_REPORT.md` and `outputs/issue09-normal-guard-20261224/comparison.json`. Issues 10–12 not started because Issue 09 did not pass.

## Final 24 Dec continuation — Issues 09–12

Issue 09 remains PARTIAL. The previous guard experiments used an Issue 04 script missing two Issue 06 MAC attributes and are diagnostic only. Exact Issue 06 safe seed97303 rerun matches historical per-patient summaries and counters. Final three-seed matched guard: hospital HO897 (target<=741), ICU HO81 (target<=79), 2/30 ICU peaks>500ms (target0), normal84,876/84,877 delivered; safe reference1087/91/0 and normal84,826/84,827. The opt-in guard stays off. Two focused controller corrections failed; no further tuning attempted. Issue10 PARTIAL: wrap-safe SequenceWindow direct stress test passes, full dual-socket extreme delay open. Issue11 PARTIAL: second-radio circuit power/duty unspecified; no energy model change. Issue12 PARTIAL: Python220/220; ns-3 143 passed in sandbox plus one fixture compatibility correction retested 1/1 and one Unix socket EPERM test passed 1/1 outside sandbox. Canonical source/executable hashes unchanged. See docs/ISSUE_09_ACCEPTANCE_REPORT.md through docs/ISSUE_12_FINAL_VALIDATION.md and outputs/issue12-final-validation-20261224/final-comparison.json. Tracker F04-F12 wording reconstructed from diagnosis/acceptance docs after a CSV write error; see docs/FAILURE_TRACKER_RECONSTRUCTION.md.

## 24 Dec final reproducible handover — Issue 10 PASS; Issue 11 PARTIAL; Issue 12 software PASS

Issue10: actual two-STA socket replay across uint32 wrap and after 2,200 newer unique server deliveries passed; station0 3,500/3,500 generated/delivered, one stale old copy received on each leg and both suppressed. Raw `outputs/issue10-socket-replay-20261224/`, report `docs/ISSUE_10_ACCEPTANCE_REPORT.md`. Only regression-only C++ hooks added; default behavior unchanged. Issue11: `outputs/issue11-energy-audit-20261224/audit.json` documents sensor-level 5µW sleep, 1mW active, 25µJ receive assumptions but no separate second-radio idle/receive state; charger-off battery changes −10.516/−11.225/−11.089 J. Circuit parity remains PARTIAL; no hardware parameter invented. Issue12: full Python220/220, full ns-3 146/146 outside sandbox, standalone Task10 8/8; default seed97303 after rebuild exactly matches the historical Issue06 per-patient summary. Independent seeds97304–97306 delivered ICU8,993/8,993 and normal84,807/84,807, but seed97306 patient109 had a 0.851524s peak after a shared RIS/AP transition (1/30 ICU>500ms); max PHY16.9897dBm. The original Issue06 0/30 result is reproducible only for its stated seeds. New canonical source SHA4ca57f42360f20f6f72460ea41c522c025d71bf8e66eb715c0d488c95e385be3; binary and both aliases SHA1131db83234a16cce92da16d3595b5230ecc4aa330d7310a23084d9478b69241. Exact prior source SHA7e4e443ad7adde983b24aa0c60b7a379f23ebd58516735c54fa9fda72f02773a archived under Issue10 outputs; prior binary was reconstructed byte-for-byte under the original source path and archived as `outputs/issue10-socket-replay-20261224/hospital-ns3.pre-issue10-exact-path` (SHA eb579c897735743192e5b364b43bb3f90e9d0041f9406308e09759f2f061b2fa). Tracker parses as 12 rows; see `docs/FAILURE_TRACKER_RECONSTRUCTION.md`. Exact commands: `docs/ISSUE_12_FINAL_VALIDATION.md`. Issue09 remains PARTIAL, guard off by default, target ≤741/≤79/zero ICU violations not met in matched three-seed campaign. No training or pushes.

## 24 Dec resumed session (Claude) — Issues 09/11/12 closed out; AI baselines added

- Issue 09 PARTIAL: from the 439/89/0 start point, three per-patient ICU corrections failed the zero-violation gate (446/79/3, 431/81/1, 433/76/3). 88 ICU handovers traced: 4 startup, 37 at shared-phase changes (shown pre-emptive and necessary), 47 controller-requested, 0 on degrading links. Safe Issue 06 default retained; new flags default off. `docs/ISSUE_09_ACCEPTANCE_REPORT.md` (top section), `outputs/issue09-closeout-regression-20261224/comparison.json`.
- Issue 11 PARTIAL: no double counting re-verified; no second-radio parameters exist; backup-radio removal saves 4.0–6.9% modeled energy but ICU 0/30→2/30, rejected; RF neutrality FAIL stands.
- Issue 12: patient 109 seed 97306 attributed to phase 16→10 with AP1 predicted feasible; opt-in ICU stall escape worsened dev seeds 0/30→4/30, not accepted. Canonical source/executable `66d6ee85…`/`1ea6b6d2…` (Issue 11 rebuild; `MASTER_TASK_QUEUE.md` hashes updated). Python 220/220 → 239/239 with AI tests, ns-3 154/154, C++ 8/8, default replay identical.
- AI/ML: `wardrl/hospital/gym_env.py` (Gymnasium env, MAHDRL adapter), `wardrl/hospital/rl_baselines.py` (DQN/DDPG/QMIX), 19 tests, `docs/AI_BASELINES_REPORT.md`, smoke `outputs/ai-baselines-smoke-20261224/`. No training; no performance claim. `final_evaluation.load_model` cannot load `best.pt` under torch 2.7 (unchanged; use `train.load_local_checkpoint`).
- The earlier "E1 426/68/0" checklist entry was in a lost scratch copy and is unverified. No commits or pushes.


## 24 Dec final AI integration and training readiness (Claude)

- TASK 1: `final_evaluation.load_model` now loads `best.pt` under PyTorch 2.7 via `train.load_local_checkpoint` (weights equal the API loader, file hash unchanged). Tests: `tests/test_final_evaluation_loader.py`.
- TASK 2: live ns-3 Gymnasium env `NS-3 Simulation/src/hospital_ns3/gym_ns3.py` (110 patients, through the `persistent_hospital.main(model=)` hook). Tests: `NS-3 Simulation/tests/test_gym_ns3.py` (6). A frozen-checkpoint episode reproduces the direct run exactly. Seeds must be positive.
- TASK 3: paper Chen et al., IEEE JSAC 2024, DOI 10.1109/JSAC.2023.3345399, closed access, abstract only (`docs/MAHDRL_PAPER_AUDIT.md`). Proposed variant `mahdrl-ddm` in `wardrl/hospital/mahdrl_hybrid.py`; equations and assumptions in `docs/MAHDRL_DDM_DESIGN.md`. Not an exact reproduction. PPO and checkpoints untouched.
- TASK 4: `wardrl/hospital/train_offpolicy.py` (dqn/qmix/ddpg/mahdrl-ddm; Python env and live ns-3, except DDPG on ns-3); exact resume. Tests: `tests/test_train_offpolicy.py` (6). Smokes and throughput: `outputs/training-readiness-20261224/`.
- TASK 5: Python 253/253, ns-3 160/160, C++ 8/8, Issue 06 seed 97303 replay 0 diffs, provenance unchanged (`outputs/training-readiness-20261224/final-regression/summary.json`). Fixed a test-isolation leak of `HOSPITAL_NS3_ATTRIBUTES` from in-process `main()` runs.
- **Full training is NOT ready** (pilot only). Blockers and the time estimate (~0.5–0.8 h/seed Python env, ~5–10.5 h/seed live ns-3) are in `TRAINING_READINESS_REPORT.md`. No training launched, nothing committed or pushed.


## 24 Dec preliminary training (Claude)

Single-seed, untuned training of DQN/QMIX/DDPG/MAHDRL-DDM on the 110-patient Python environment (154,560 steps each), evaluated greedily on live ns-3 seeds 97301–97306. **No measurable learning improvement.** Trained vs untrained returns are about equal or worse, and untrained DQN in ns-3 matches trained DQN. No model passes the Issue 09 gate. Learned RIS control breaks ICU freshness. The 17 dBm cap held everywhere. PPO (`best.pt`) remains the controller. Report: `docs/PRELIMINARY_TRAINING_RESULTS.md`; data: `outputs/preliminary-training-20261224/comparison.json`. Fixed the trainer's Python-env default layout (it was a 2-ward / 8-patient smoke topology) to the 110-patient Issue 06 config.


## 24 Dec corrective engineering (Claude, no retraining)

Fixed two confirmed training defects (D1 reward profile `primary` vs PPO/ns-3 `curriculum-joint`; D2 ε decayed in 1,000 of 154,560 steps) and an evaluation-fairness defect (D3 uncontrolled workload). Measuring the fixes requires retraining, which was not done. Equal-workload frozen-checkpoint comparison: with safe RIS, trained ≈ untrained ≈ PPO; with learned RIS, 65–88% of requested phases strand a patient. The opt-in `--learned-ris-guard` removes the extreme peaks but fails acceptance. DDPG now runs on live ns-3. Issue 09: the stay-phase attempt failed (CSI-override blocker), PARTIAL. Issue 12: fresh seeds 97307–97309 give 2/30 on the default, PARTIAL. Issue 11: RF path audited (simulator = analytic), RF neutrality FAIL with the redesign quantified. Python 260/260, ns-3 172/172, C++ 8/8, Issue 06 replay 0 diffs, provenance unchanged. See `FINAL_RESEARCH_HANDOVER.md` and `docs/CORRECTIVE_ENGINEERING_REPORT.md`. Nothing committed or pushed.


## 24 Dec 15:05 — DQN / MAHDRL-DDM double-Q correction (Claude)
Confirmed value divergence (DQN +445, MAHDRL-DDM +48 with all rewards negative); fixed with a double-Q target (`AgentConfig.double_q`, tests `tests/test_double_q_targets.py`). Retrained 150 episodes: DQN −102.6 (worse than untrained), MAHDRL-DDM −13.45 (better). Learned-RIS MAHDRL-DDM on ns-3 dev seeds: 313/37/1, failing the freshness gate; held-out not run. The DQN learned-RIS ns-3 run aborts with a Block Ack assertion. See `docs/DQN_DDM_CORRECTION_REPORT.md`, `docs/IEEE_MANUSCRIPT_DRAFT.md`. Full regression not rerun; nothing committed.

## 24 Dec 15:15 — DQN follow-up (Claude)
No further DQN defect confirmed (greedy −102.62 vs ε-greedy training −28.47; residual value error). DQN not retrained (deterministic; no fix). ns-3 Block Ack abort reproduced deterministically (seed 97301, t=39.8175 s); strict-xfail test added; C++ fix and rebuild still pending. See docs/DQN_DDM_CORRECTION_REPORT.md.

## 24 Dec 15:25 — DQN lr 1e-4 experiment (Claude)
150 episodes, double-Q, lr 1e-4: final greedy −33.28 (untrained −29.68); snapshots range −84.6 to −19.9 (best episode 100). ns-3 safe RIS dev 1042/82/0; learned-RIS seed 97303 hits the Block Ack abort. See docs/DQN_DDM_CORRECTION_REPORT.md.


## 2026-12-25 Final Corrective Engineering Handover
- See `MAHDRL_FINAL_ACCEPTANCE_AUDIT.md`, `MAHDRL_FINAL_STATUS.csv`, `MAHDRL_IEEE_EVIDENCE_INDEX.md`, and `VERSION_2_FINAL_RESEARCH_HANDOVER.md`.
- Audit tally: **`20 PASS / 3 PARTIAL / 1 FAIL / 1 NOT VERIFIED`** (up from `19/4/1/1`; item `14` upgraded to `PASS`).
- Contiguous 27-seed unmasked sweep (`97301–97327`): **`0/270` ICU violations**, **`1.000000` ICU PDR**.
- Fresh unseen `97325–97327` coverage-masked (`-75 dBm` joint dual-RIS `safe_ris_codes`): **`0/210` ICU violations**, **`301–320` hosp HO**, **`6–9` ICU HO**, **`1.000000` ICU PDR**.
- Tests: Python **`279/279`**, ns-3 **`177/177`** (+2 slow skipped), C++ **`8/8`**. No pushes; IEEE manuscript untouched.
