# Morning engineering summary (updated 2026-12-23)

This summary reports the latest verified work in the CachyOS session. It is not a claim that all research targets passed.

## Environment and simulator

Worktree branch: `scalable-hospital-v2` (created from the current commit because it was absent locally; no commit or push performed).

- CachyOS x86_64, kernel 7.3.9-1-cachyos, Ryzen 7 7735HS, 16 logical CPUs, 14 GiB RAM, about 107 GiB free at initial inspection; integrated AMD Radeon, no CUDA device.
- System Python 3.14.10 remains untouched. Project CPython 3.11.18 works. Exact Python lock packages import, including pytest 8.3.3, CPU PyTorch 2.7.1+cpu, PyArrow 18.1.0, SciPy 1.14.1, PettingZoo 1.24.3, python-docx/lxml and support libraries. Editable `wardrl==0.1.0` is installed.
- `scripts/verify_environment.py` still flags three absent legacy inputs: the historical 100-bed config, 10,000-update training config and recovery-library builder file. Search of project files and the preserved project zip found no copies; these were not recreated.
- The exact Python lock imports successfully. Project-local CMake 3.31.6, Ninja 1.11.1.4 and uv 0.14.0 work. System GSL/Eigen install was blocked by sudo authentication; the clean ns-3 build configured with optional Eigen support off and passed. No system packages/settings were changed.
- Preserved ns-3.44 source and libraries were used. Adapter rebuilt with GCC 16.2.1 into `outputs/environment-restoration/ns3-smoke-20261222T2038Z/hospital-ns3-cachyos` using a copied generated-header tree with stale prefixes adjusted. A second build with a 5 s failback dwell is `outputs/environment-restoration/task10-matched-20261222T/hospital-ns3-failback5`. Clean CMake/Ninja build of the required ns-3.44 modules succeeded in an isolated copied source tree; details below.
- Actual 110-patient persistent Python/ns-3 interaction works for short smoke and 60 s experiments. Do not confuse that with full suite or scientific acceptance.

## Regression evidence

- Task10 pytest: 12 passed. Standalone C++ Task10 fixture after delivery-liveness addition: 8 passed. Queue/service parity: 5 passed. Action application parity: 1 passed. Combined affected suite: 18 passed.
- Final full project suite: 218/218 passed in 50.33 s. The full ns-3 suite passed 127/127 in 149.84 s. A final Task10 and queue/action parity run passed 18 tests, and standalone C++ fixture passed 8/8.
- Full project suite includes policy tests. `scripts/verify_environment.py` still flags three unavailable historical inputs; they were searched and not fabricated.
- Clean ns-3 adapter smoke with rebuilt libs matched 36 generated / 35 received / PDR 0.972222; 18 Task10 and queue/action parity tests passed against that clean binary. `git diff --check`, touched Python compilation and report CSV shape checks passed.

## Task10 matched measurements

The initial B0-style baseline/duplication/failover matrix used 0.5 s control interval. An additional exact Task9 E_all-setting Task10 matrix completed on all seeds 97301–97303 with 0.25 s control, MBB, residence guard and RIS-aware association enabled. All runs were 60 s, 110 patients, preserved dynamic 50 J config and 10k checkpoint, priority-adaptive sampling, three channels, reflected propagation, TPC on, charger off and ARP prefill.

| Arm | Overall PDR | Broad priority-critical patient-seed peaks over 500 ms (not ICU-only) | Weighted AoI by seed (s) | Maximum critical peak (s) | Copies / failover sends | Handovers |
|---|---:|---:|---|---:|---:|---:|
| Baseline | 0.999845 | 88/90 | 0.1284 / 0.1372 / 0.1321 | 2.851 | 0 / 0 | 1160 |
| Duplication | 0.999788 | 46/90 | 0.7466 / 0.6987 / 0.7347 | 59.879 | 24,834 / 0 | 1178 |
| Failover, 5 s recovery dwell | 0.999821 | 44/90 | 1.0769 / 0.6960 / 0.7839 | 59.879 | 0 / 2,668 | 1180 |

These 88/90, 46/90 and 44/90 counts cover the broader priority-critical population, not just ICU. ICU-only results are 30/30 baseline, 24/30 duplication and 23/30 failover for the initial B0-style matrix. The broader metric does not establish ICU acceptance. Failover switches totaled 157; the 5 s dwell reduced switches from 81 to 53 on seed 97301 versus the prior 1 s dwell but did not improve worst AoI.

### ICU-only and E_all-setting results

ICU patients are 101–110, giving 30 patient-seed pairs. Preserved Task9 B0 had 30/30 peaks over 500 ms; preserved E_all had 8/30. The new Task10 bridge runs under E_all settings measured 14/30 duplication violations and 17/30 failover violations. Per-seed counts were duplication 7/10, 3/10, 4/10 and failover 6/10, 6/10, 5/10. Maximum ICU peak was 60.079 s in both arms; mean ICU patient AoI averaged across seeds was 2.8280 s duplication and 2.9698 s failover, versus 0.1059 s in preserved E_all. These runs are measured packet simulation; the preserved Task9 result is from its historical binary, so implementation differences remain. They do not meet 500 ms acceptance.

A same-adapter, E_all-setting 60-second comparison now includes baseline/duplication/liveness-failover on all seeds. ICU violations were 8/30, 14/30 and 17/30; mean ICU AoI was 0.1059, 2.8280 and 2.9698 s. Both redundancy modes worsened the measured ICU outcome.

Patient 109, seed 97301: baseline delivered 289/289 samples, peak 1.109 s. Duplication and failover each generated only 3 and delivered 2, peak 59.879 s; its trace still reports association present while latest generation remains at 1.371 s. No-delivery failover was evaluated at 0.5 s and then 0.25 s on all three E_all-setting seeds. The current 0.25 s default sent 12,296 backup packets and switched 150 times but left ICU outcome unchanged at 17/30 violations. Patient 109 remained 8/9 received with 55.129 s peak in seed97301 and 1/2 with 60.079 s peaks in seeds97302/97303. Detection improved; delivery recovery did not. Duplication submitted 1,173–1,189 copies per patient across E_all-setting seeds without eliminating starvation. The precise dynamic link/queue cause remains unresolved; seed97301 failover recorded 36 submitted secondary packets and 36 MAC final failures for patient109, with 1.4264 J radio overhead. Event tracing locates the one undelivered logical sample at sequence8 generated 6.321s; no receive occurs through 60s. The CSV has 1,167 retries for that station/sequence, but retry events have no timestamps, so the precise RF/RIS cause remains open.

Patient 41’s stored Task 9 trace replay shows legacy repair decisions at 53.25/58.25 s and escalating decisions at 53.25/54.25/56.25 s. This is helper replay, not measured repair success. In the new baseline seed 97303, patient 41 peaked at 1.70 s; no acceptance claim.

Patient 101 historical stored CSI evidence remains infeasible at 17 dBm in seeds 97301/97303 for the Task 9 diagnosis. In the newer E_all-setting dynamic runs patient101 delivered every generated sample, but peak AoI still ranged 1.35–5.80 s in failover. These conditions differ from the historical infeasibility scenario; no physical or hardware coverage claim is made.

## Other findings and status

- C09 failed: 50% handover reduction not reached. The original B0-style metric was baseline 1160, duplication 1178, failover 1180. In the exact same-adapter E_all-setting matrix, summed handover confirmations were 1476 baseline, 1490 duplication and 1499 failover; redundancy again increased transitions.
- Python/ns-3 parity: queue service 5/5 and action mapping 1/1 passed. These are narrow deterministic fixtures, not complete parity proof.
- Energy ledger residuals in persistent runs were around 1e-11 J. A 2 s charger-on 110-patient smoke stored 10.96 µJ total, had zero unserved energy and residual 1.20e-12 J. Stored RF energy remained negligible and energy neutrality is not established. Total simulated energy spent across three runs: 62.922 J baseline, 89.360 J duplication, 73.317 J failover.
- Controller audit found MAPPO/MAHDRL only. DQN, DDPG and QMIX are absent; no Gymnasium reset/step adapter found. Claude owns major AI architecture and full training. Project is not ready for full training until these interfaces and persistent ICU starvation are addressed.
- No original checkpoints were overwritten. No full training, system upgrade, push or automation work was done.

## Exact evidence and reproduction

- Detailed experiment metrics, seed tables, risks and patient109 investigation: `TASK10_VALIDATION_REPORT.md`.
- Initial B0-style per-run traces: `outputs/environment-restoration/task10-matched-20261222T/`. E_all-setting Task10 bridge results: `outputs/environment-restoration/task10-eall-matched-bridge-20261223T/`; liveness candidate/result: `outputs/environment-restoration/task10-liveness-20261223T/`; isolated MBB build: `outputs/environment-restoration/task10-mbb-bridge-20261223T/`.
- Focused parity/test logs: `outputs/environment-restoration/parity-20261222T/` and `outputs/environment-restoration/task10-pytest-20261222T/`.
- Environment, commands and remaining tasks: `ENVIRONMENT_REPORT.md`, `EXECUTION_LOG.md`, `MASTER_TASK_STATUS.csv`, `BLOCKERS.md`, `REGRESSION_TEST_RESULTS.md`, and `CLAUDE_HANDOVER.md`.
- Reproduce B0-style runs with the per-run metadata in `task10-matched-20261222T/`; reproduce the E_all-setting bridge matrix from `task10-eall-matched-bridge-20261223T/reproduce.md`. The same-adapter baseline/duplication/failover, three-seed liveness campaign and patient109 packet-event traces are preserved under `task10-liveness-20261223T/`.

## Source changes, remaining AI work and reproduction

- Modified engineering sources: `NS-3 Simulation/src/cpp/hospital-ns3.cc` (dual STA, duplication/dedup, failover liveness/repair dwell); `NS-3 Simulation/src/hospital_ns3/ns3_adapter.py` (runtime paths and timeout argument); `NS-3 Simulation/src/hospital_ns3/persistent_hospital.py` (runner option); and `NS-3 Simulation/scripts/test_task10_dual_sta.py` (blackhole regression). No model checkpoints or original vendor source were overwritten.
- The final `NS-3 Simulation/scripts/test.sh` invocation regenerated the plotted images in `NS-3 Simulation/graphs`; the prior simulator binary was separately restored/hash-verified.
- Full project regression: `scripts/run-tests.sh -p no:cacheprovider -v`. Full ns-3 regression: `NS-3 Simulation/scripts/test.sh` with the adapter selected at the test harness's hard-coded build path; exact preserved-binary copy/hash and restore procedure is documented in `EXECUTION_LOG.md` and `outputs/environment-restoration/task10-liveness-20261223T/`.
- Clean ns-3.44 build and packet smoke steps: `outputs/environment-restoration/ns3-clean-copied-source-20261223T/REPRODUCE.md`. E_all campaign arguments: `outputs/environment-restoration/task10-eall-matched-bridge-20261223T/reproduce.md`. Same-adapter 60 s baseline/duplication/failover and patient109 traces are under `outputs/environment-restoration/task10-liveness-20261223T/`.
- Claude assignments: implement/audit DQN, DDPG and QMIX; provide a stable Gymnasium reset/step interface; improve MAHDRL/RIS/energy-aware training; run full GPU/CPU-compatible training only after interface work; then compare controllers across independent seeds. Existing 10k checkpoint and 500-update candidate remain intact. Full training readiness is **NO** while algorithm interfaces and ICU starvation remain unresolved.
- Current local branch: `scalable-hospital-v2`, created at the current commit because it was absent locally. No commit or push was made. The laptop's power settings were left unchanged.
