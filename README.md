# ward-rl

## Source-only repository (2026-12-22)

This GitHub branch (`source-only-migration`) contains code, configurations, input
data, experiment command records, curated reference checkpoints and documentation.
Generated results (`outputs/` data, `NS-3 Simulation/results/`, graphs, raw traces,
`runs/`) and the upstream ns-3.44 source are **not** committed; they stay on the
original laptop. Start here:

| Need | Read / run |
|---|---|
| Install (Arch Linux / CachyOS) | `docs/COMPLETE_PROJECT_SETUP_GUIDE.docx`, `scripts/setup_linux.sh` |
| Reproduce results | `docs/COMPLETE_RESULTS_REPRODUCTION_GUIDE.docx`, `scripts/reproduce_all_results.py` |
| Linux laptop workflow | `docs/LINUX_MIGRATION_AND_EXECUTION_GUIDE.docx` |
| Where existing results live | `docs/RESEARCH_RESULTS_INDEX.docx` |
| What the migration did | `docs/SOURCE_ONLY_MIGRATION_REPORT.md` |

```bash
scripts/setup_linux.sh --with-ns3                     # Python 3.11 .venv, patched ns-3.44, hospital-ns3
.venv/bin/python scripts/verify_environment.py
.venv/bin/python scripts/reproduce_all_results.py --list
.venv/bin/python scripts/reproduce_all_results.py --mode smoke --output-dir reproduction-outputs/smoke
```

`reproduce_all_results.py` dry-runs by default and writes only to
`reproduction-outputs/`; it refuses `outputs/`, `NS-3 Simulation/results/`,
`NS-3 Simulation/graphs/` and `runs/`. Several older wrappers (for example
`scripts/run-final-research.sh`) write into `outputs/` directly. The persistent ns-3
build is `NS-3 Simulation/scripts/setup_ns3_vendor.sh` followed by `build_ns3.sh`.

## Project status — 2026-12-20 (sequential completion, Tasks 1–8 and RF audit)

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


Wireless-powered patient-monitoring ward: research simulator and constrained MAPPO repository.

## Hospital-scale RIS–MAHDRL implementation

The preserved 100-bed benchmark config is `configs/hospital_100_historical.json`.
The detailed 110-bed topology is `configs/hospital_v2.json`. The independently
evaluated website candidate is `configs/hospital_v2_candidate.json`: ten
general wards plus Ward 11 ICU, 110 beds, 23 data APs, one passive RIS and one
dedicated RF charger per ward, and one sensor/rectenna/battery chain per bed.
ICU patients are permanently Critical. The original 100-bed setup and historical
controller artifacts remain available for matched reproduction. Six-hour
backup is the current sensor design target; the 16.67 J six-hour experiment
failed, and its measured results are documented rather than masked. See
This candidate uses balanced AP association and opt-in modeled intra-interval
packet timing. The latter is an effective-goodput timing abstraction, not a
Wi-Fi MAC or packet-level validation. See `docs/FINAL_RESEARCH_REPORT.md` and `HANDOVER.md` for live status and
reproducibility commands.

- **Stage 1** — topology, geometry fixtures, plots.
- **Stage 2** — per-band physics, RIS codebook, rectenna, battery.
- **Stage 3** — events, MAC, backhaul, intake, heuristic baseline.
- **Stage 4** — 3-agent env, MAPPO, GPU smoke gate.
- **Stage 5** — splits, profiles, readiness gate.
- **Stage 6** — atomic checkpoints, logging, per-episode seeds.
- **Stage 6.5** — stress benchmark, pre-registered discriminative test.
- **Stage 6.6** — reward weighting fix + Lyapunov activation. Result: null on the study's primary claim.
- **Stage 7.0** — evaluation harness: hand baselines, checkpoint loader, held-out comparison.
- **Stage 7.2** — frozen evaluation report. Option 1 closes.

## Null result — held-out confirmation

Empirically, on `synthetic_v0_stress`, evaluated on held-out test patients
25–30 with held-out seeds 200–202 (6 episodes per policy):

| Policy | Miss rate | Staleness (μs) | Energy (J) |
|---|---|---|---|
| `heuristic` (deadline-aware) | **20.22 %** | 200 556 | 0.000614 |
| `max_grant` (constant ceiling) | **20.22 %** | 125 278 | 0.001270 |
| `random` (uniform legal) | **20.35 %** | 193 333 | 0.000739 |
| learned `runs_stress_v2` seed 10 | **20.22 %** | **120 833** | **0.001181** |
| learned `runs_stress_v2` seed 11 | **20.22 %** | **120 833** | **0.001181** |
| learned `runs_stress_v2` seed 12 | **20.22 %** | 125 278 | 0.001270 |
| learned `runs_stress_v2` seed 13 | **20.22 %** | 125 278 | 0.001270 |
| learned `runs_stress_v2` seed 14 | **20.22 %** | 125 278 | 0.001270 |

**Every policy's miss rate is identical to 15 significant decimal places.**
The miss rate is `env_blocked_event_fraction × 100 % = 20 %` — the physics
floor set by the config, not a scheduling outcome.

The primary claim — that coordinated learned control increases the fraction
of true events reaching the server by deadline — is **refuted on this
benchmark**. Not because the learned policy is bad, but because the benchmark
is saturated: 20 % of events are pre-marked blocked and unservable, and
every unblocked event is served by every policy tested.

The training run was **not wasted**. Two of five learned checkpoints (seeds
10 and 11) are **Pareto-improving** on energy and freshness:

- **3.55 % fresher** streams (120 833 μs vs 125 278 μs staleness)
- **7.0 % cheaper** (0.001181 J vs 0.001270 J energy)
- **zero cost** on the primary metric

This is the only evidence in the project that CTDE produces a policy a
hand-coded rule would not.

## Benchmark status

`synthetic_v0` (hash `ca0747…03e407`) — trivial benchmark, non-discriminative.
Archived as control.

`synthetic_v0_stress` (revision 3, hash `e3c84fb3…22c80f`) — study benchmark,
hand-policy-discriminative (`test_stress_benchmark_discriminative`: min
0.508, max 0.217, gap 0.292). Saturated at the blockage floor for all policies
on the primary metric.

Older synthetic benchmark histories remain intact in the verified external
archive `~/Documents/Hospital_RIS_archives/historical-outputs-20261211.tar.zst`.
The preserved research results used for this hospital configuration remain in
`outputs/final-research/` and `outputs/guided-experiments-500/`.

## Install

    cd ~/Documents/CNNP/PROJECT
    source .venv/bin/activate
    # Use the existing Python 3.11 CPU environment; no CUDA or ROCm install.
    pip install -e ".[dev,hospital]"

## Commands

    wardrl validate    --config configs/synthetic_v0.yaml
    wardrl smoke-gpu   --config configs/synthetic_v0_stress.yaml --out outputs/smoke_gpu_stress --seed 0
    wardrl train       ... --execute    # only on START TRAINING
    wardrl evaluate    --config configs/synthetic_v0_stress.yaml --splits configs/splits.yaml \
                       --policy heuristic --policy max_grant --policy random \
                       --out outputs/eval_stage70 --device cpu
    wardrl evaluate    --config configs/synthetic_v0_stress.yaml --splits configs/splits.yaml \
                       --policy max_grant \
                       --ckpt-dir outputs/runs_stress_v2 \
                       --ckpt-glob 'full_v1_seed*/ckpt_update_00500.pt' \
                       --out outputs/eval_stage70_v2 --device cpu
    scripts/run-tests.sh
    scripts/run-smoke-tests.sh
    scripts/start-websites.sh
    .venv/bin/python -m wardrl.hospital.api --config configs/hospital_v2_selected.json
    .venv/bin/python scripts/icu_long_reliability_study.py --duration-s 600 --config configs/hospital_v2_selected.json --association-mode balanced --only-selected --heldout-seeds 2303 2304 2305 --output outputs/final-research/replication
    .venv/bin/python scripts/final_figures.py

The legacy synthetic benchmark commands above need their historical run
directories. Restore only the requested paths when reproducing that separate
benchmark; the verified archive remains outside active project outputs:

    tar --zstd -xf ~/Documents/Hospital_RIS_archives/historical-outputs-20261211.tar.zst -C . outputs/runs outputs/runs_stress_v2 outputs/eval_stage70 outputs/eval_stage70_v2 outputs/smoke_gpu_stress

## Evaluation on held-out test patients

`wardrl evaluate` runs on **patients 25–30** (never seen during training) and
**seeds 200–202** (never used during training). It reports per-episode metrics
and an aggregated comparison PNG showing:

- Primary metric: alert miss rate (lower is better), with blockage floor and
  max-grant hand ceiling as reference lines.
- Constraint metric: mean stream staleness (ms), with 500 ms budget line.

## What comes next (Stage 8.0, Option 3)

A follow-up benchmark with **cross-AP grants** and a redesigned workload that
is not saturated by max-grant scheduling. Requirements:

1. `env_grant_options` max ≤ 4 (currently 8 — three of four bins meet the
   minimum useful grant count, so the grant dimension is degenerate).
2. `env_burst_size ≥ 12` (currently 8 — one burst fits within max capacity).
3. Action head for cross-AP grants: AP can serve a neighbour AP's patient.
4. Neighbour-queue observation via backhaul.
5. New discriminative test: cross-AP capability must reduce miss rate below
   the single-AP ceiling by ≥ 5 pp on at least 3/5 seeds.

That is a separate paper. Stage 7.2 does not need it.

## Defect record

| Stage | Defect | Guard |
|---|---|---|
| 2 | `path_loss_exponent` unused | `test_path_loss_exponent_changes_scale` |
| 3 | retry counter never incremented | `test_genuine_miss_bounded_retries` |
| 3 | `lost_ack_duplicate` stub | rewritten smoke test |
| 3 | ACK-loss force over-scoped | `test_lost_ack_only_affects_alerts` |
| 4 | env had no routine traffic | `test_action_effect_on_reward` |
| 4 | observation leaked truth | `test_unobservable_truth_never_leaks` |
| 4 | smoke's determinism test wrong | fresh-trainer comparison |
| 6 | env same seed every rollout | `test_reset_seed_varies_events` |
| 6 | reward sign inverted | `test_reward_rewards_alert_service` |
| 6 | guard read per-epoch counter | repaired |
| 6.5 | benchmark non-discriminative | `test_stress_benchmark_discriminative` |
| 6.5 | discriminative threshold ignored floor | floor-aware thresholds |
| 6.5 | contention too weak | burst_size 5→8 |
| 6.5 | `gpu_smoke.py` stale return schema | `test_train.py` |
| 6.5 | reward weight made alerts unlearnable | Stage 6.6 |
| 6.6 | Lyapunov test asserted wrong invariant | `test_lyapunov_penalty_mechanism` |
| 7.0 | (evaluation harness) | `test_baselines.py`, `test_evaluate.py` |
| 7.2 | (frozen report — no code change) | — |

## Reproducibility

Config hashed with sorted-key canonical JSON. `requirements.lock.txt` pins
the resolved CPU-only environment (Python 3.11.18, torch 2.7.1+cpu; verified 2026-12-20).
The CUDA-era lock used by the historical GPU runs is kept as `requirements.lock.historical-cu124.txt`. Every run records config hash, torch build, GPU
name, dependency fingerprint. Training validates its receipt against the
current config hash at launch and fails closed on drift. Evaluation uses
held-out patients and seeds; `comparison.json` and `episodes.json` preserve
raw results for re-analysis.
## Scalable hospital v2

This branch adds a scalable hospital implementation under `wardrl/hospital`.
The original commands and studies above remain available for reproducing
historical work. The original v2 benchmark topology has 10 wards, 100 patient
beds, 20 installed APs, 10 passive RIS panels and 10 dedicated RF chargers.
Every bed has one sensor, rectenna, PMU and battery. The current ICU deployment
configuration is documented above and in `configs/hospital_v2.json`.

```bash
scripts/install-dependencies.sh
scripts/run-tests.sh
scripts/start-simulation.sh --scenarios A B C D E F G H I J
scripts/start-websites.sh
```

Open [Signal Simulation](http://127.0.0.1:8501) and
[Hospital Command Centre](http://127.0.0.1:8502). Press **Start** in the
command centre to begin the shared simulation. The settings form accepts
static or dynamic infrastructure, ward dimensions and counts, AP overrides,
network and radios. JSON topology and patient CSV can be exported from the
backend. Both sites bind only to loopback. For later NetBird use, an
authenticated HTTPS reverse proxy can preserve the requested upstream
host and ports. Optional HTTP Basic authentication uses
`HOSPITAL_BASIC_AUTH=user:password` in the service environment and
`HOSPITAL_ALLOWED_HOSTS` for a comma-separated proxy host allowlist.

```bash
scripts/start-training.sh --profile eco --wards 1 --beds 3 --updates 10
scripts/training-status.sh
scripts/resume-training.sh --profile eco --wards 1 --beds 3 --updates 20
```

The ngspice sweep and ns-3 packet validation are separate from training.

```bash
.venv/bin/python -m wardrl.hospital.calibrate
uv pip install --python .venv/bin/python -e '.[ns3]'
scripts/build-ns3.sh
.venv/bin/python -m wardrl.hospital.ns3_validate --scenario B --profile pi4
```

See [model audit](docs/EXISTING_MODEL_AUDIT.md), [topology](docs/TOPOLOGY.md),
[mathematical model](docs/MATHEMATICAL_MODEL.md),
[energy harvesting](docs/ENERGY_HARVESTING.md),
[MAHDRL architecture](docs/MAHDRL_ARCHITECTURE.md),
[training guide](docs/TRAINING_GUIDE.md),
[laptop optimization](docs/LAPTOP_OPTIMIZATION.md),
[validation report](docs/VALIDATION_REPORT.md) and
[known limitations](docs/KNOWN_LIMITATIONS.md). All patient data and targets
are synthetic research settings.

## Final research study

The consolidated study, its ablations, energy analysis, held-out comparison,
figures and Word report are under `outputs/final-research/`. Full narrative:
[docs/FINAL_RESEARCH_REPORT.md](docs/FINAL_RESEARCH_REPORT.md) and
[docs/FINAL_RESEARCH_REPORT.docx](docs/FINAL_RESEARCH_REPORT.docx).
Machine-checked tables: `outputs/final-research/RESULTS.md`.

```bash
scripts/run-final-research.sh              # full pipeline, resumable
scripts/run-final-research.sh --quick      # minutes, smoke version
scripts/run-final-research.sh --after-training
scripts/build-final-zip.sh                 # archive + SHA-256 verification
```

Historical benchmark results (scenario C, 10 wards, 100 beds, 3 seeds):

- Inter-ward channel reuse (`reuse_channels = 3`) reduces weighted AoI from
  3.67 s to 0.54 s and raises PDR from 66% to 99% for the same scheduler.
- Under a single shared channel, demand-capped AoI scheduling reaches 0.59 s
  AoI with 0.09% deadline violations, against 3.67 s and 16.9% for plain
  AoI-priority scheduling.
- The RF energy balance is decisively negative: 5.2 nW received and 4.9 fW
  rectified per bed against 2.1 mW consumption. Re-siting the RIS and charger
  beside the beds and using 256 RIS elements raises harvested power by five
  orders of magnitude and still needs 888 kW EIRP, 2.2e5 times the 4 W ceiling.
  Results are conditional on the 5 J initial battery charge.
- The original adaptive sampler was inert. A queue-aware closed-loop sampler
  reaches 0.390 s held-out weighted AoI at 99.98% PDR with zero violations, at
  roughly double the energy cost and with a per-patient p95 of 0.50 s. It is a
  workload change reported separately from the controller comparison.

- Individual streams are tracked as well as the cohort average. On independent
  seeds 1001-1003 with reuse 4 and SINR association, the `fair` scheduler keeps
  the worst patient's time-average at 0.463 s and weighted AoI at 0.381 s, with
  100% of patients under 0.5 s on average; instantaneous peaks still reach 1.25 s.
  A static association plan leaves the same tail at 1.007 s.
- Sensor architecture is a real but insufficient lever: an efficient radio
  doubles battery life (0.64 h to 1.53 h) at unchanged freshness, while the
  required harvested power stays five orders of magnitude above the best
  measured placement.
- Predictive scheduling is implemented and measured as a null result, and joint
  MAHDRL control (sampling rate and AP association in the action space) was
  trained for 500 updates per arm. On independent seeds it beats its matched
  architecture-v3 control (0.407 s vs 0.567 s) but not the preserved curriculum
  controller (0.392 s), and it misses the individual tail (0.727 s). The
  update-500 checkpoint is unstable (1.166 s). The joint heads are not adopted;
  the measured comparison is in `outputs/final-research/training-joint/summary.json`.

```bash
.venv/bin/python -m wardrl.hospital.sampling_analysis    # sampling workloads
.venv/bin/python -m wardrl.hospital.placement_analysis   # placement / charger study
.venv/bin/python -m wardrl.hospital.tail_analysis         # tail, association, modes, energy
.venv/bin/python -m wardrl.hospital.sensor_analysis       # sensor-architecture sensitivity
scripts/train-joint.sh                                   # 2 arms x 500 updates, tmux
.venv/bin/python scripts/evaluate_joint.py               # independent-seed comparison
scripts/build-ns3.sh                                     # compile ns-3 validation binary
.venv/bin/python -m wardrl.hospital.ns3_validate --scenario B --seed 801
scripts/build_deployment_config.py                       # regenerate the proposal
```

`SimulationConfig.reuse_channels=1` (the default) reproduces the historical
single-channel model exactly, and the preserved 500-update curriculum
checkpoint still evaluates to its recorded 0.616/0.667/0.756 s per seed.

## ICU research update

The active ICU experiment extends the hospital to 11 wards / 110 beds, with
Ward 11 permanently Critical and three dedicated data APs (two active, one
redundant). The selectable 100-bed benchmark and historical results remain.
Three 32 J, six-hour modeled outage runs kept all 110 sensors operating for
21,600 s, but net battery energy remained negative (−1.914 to −2.014 kJ per
hospital run); this is battery-supported operation, not RF energy neutrality.
The held-out fair heuristic remains the selected controller; the 500-update
ICU-aware MAHDRL candidate underperformed. See
[`docs/FINAL_RESEARCH_REPORT.md`](docs/FINAL_RESEARCH_REPORT.md),
`outputs/final-research/reports/icu-objective-scorecard.csv`, and
`HANDOVER.md` for measured results and unresolved limitations. The prior
exact-seed ns-3 replay reproduces approximately 30% for reflected-only
propagation but not the historical combined-path 49.35%; its original
binary/configuration provenance is unavailable. A later three-channel,
64-element geometry-code study raised reflected-only PDR to roughly 83–86%.
A subsequent matched three-channel study of a 512-element, 1.20 m aperture
with minimax shared RIS phase selection measured 99.636% mean reflected-only
PDR on three independent held-out ns-3 seeds (99.341–99.835% range). This is
configuration-specific simulation evidence; the larger aperture, near-field
model accuracy, longer runs, and hardware phase behavior remain unvalidated.
The fresh seed-704, 32 J six-hour model outage kept all 110 sensors operating,
but aggregate net battery energy was −1.815 kJ, so RF energy neutrality remains
unmet. See the dated final-optimization report addendum and raw records under
`outputs/final-research/optimization-20261211/`.

Editable parameter/results report: `docs/Hospital_RIS_MAHDRL_Model_Parameters_and_Results.docx`
and `~/Documents/Hospital_RIS_MAHDRL_Model_Parameters_and_Results.docx`. Regenerate
from measured project outputs with `scripts/build_model_parameters_report.py`.

### Latest selected 110-bed configuration

The website default is now `configs/hospital_v2_selected.json`: a 512-element modeled shared RIS, balanced AP association, 3 dB handover hysteresis and 2 s minimum residence. On three held-out 600 s Python event-model runs it reduced handovers by 59.3% versus matched SINR association, with ICU PDR 89,966/89,966, weighted AoI 109.1 ms and ICU mean AoI 134.6 ms. The worst instantaneous ICU peak was 850.1 ms, so the <500 ms peak objective remains unmet. This result is simulation evidence, not a hardware or clinical claim. See `outputs/final-research/optimization-20261211/icu-handover3-512-heldout/` and `docs/FINAL_RESEARCH_REPORT.md`.

A fresh selected-configuration seed-705 power-outage simulation also ran 21,600 s with 32 J per sensor and 110/110 sensors surviving; minimum remaining battery was 19.317 J. Aggregate cell energy change was −1,379.372 J, so harvesting still does not offset sensor demand. The outage used the explicitly documented outage protocol (0.25 s sampling, four-channel setting, generator-backed 974 W infrastructure); its PDR/AoI is not the 50 ms communication benchmark. Results: `outputs/final-research/optimization-20261211/outage-6h-32j-ris512-seed705/`.
