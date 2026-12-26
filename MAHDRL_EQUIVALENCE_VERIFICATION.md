# MAHDRL Equivalence Verification (consolidation, 25 December 2026)

Question: does the unified interface (`wardrl.mahdrl`, `configs/mahdrl/hospital.json`,
new CLI) behave exactly like the frozen final system? Answer: yes. Every check below
passed with zero numerical difference; no tolerance was needed.

All raw outputs are in `outputs/mahdrl-consolidation-20261225/`. No model was trained.

## 1. Full final protocol, three ways

| Run | How | Output |
|---|---|---|
| Frozen | stored result | `outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json` |
| Pre | the frozen script `run_final_100801.py`, imported unchanged, output redirected (before any code change) | `pre/FINAL_VALIDATION_100801.json` |
| Post | `scripts/mahdrl evaluate --out ... --workers 12` (canonical config, `HospitalEnv`, `load_controller`) | `post/FINAL_VALIDATION.json` |

Each run covers 9 controllers x 30 seeds at 30 s (570 episodes), the 8 Holm-Bonferroni
comparisons, 90 MAHDRL-DDM episodes at 300 s and 900 MAHDRL-DDM episodes over the other
10 scenarios: 1,560 episodes.

| Comparison | Fields compared | Bitwise identical | Max difference |
|---|---:|---:|---:|
| Pre vs frozen | 350 | 350 | 0 |
| Post vs frozen | 350 | 350 | 0 |
| Post vs pre | 350 | 350 | 0 |

Fields cover, per controller and scenario: mean and standard deviation of return,
energy-neutral counts (mean, minimum, negative observations), ICU AoI violations,
ICU PDR, handovers, RIS switches, unserved energy, ledger residual and RF exposure;
and per comparison: mean difference, 95% CI, Cohen's d, p and Holm p.

**Documented tolerance** (`compare_validation.py`): rounded fields must match exactly as
stored; p-values within a relative 1e-9; energy residuals within 1e-12 J absolute. The
tolerance was not used: all differences were exactly zero. Controller key
`mahdrl-ddm-v4` (frozen) is matched to `mahdrl-ddm` (canonical).

## 2. Step-by-step traces (selected final evaluation episodes)

`compare_step_traces.py` runs each episode through the frozen path (frozen
environment and config, frozen `build_agent`) and the canonical path, and compares
every step: discrete action, continuous action, reward, AoI of all 110 patients,
battery energy of all 110 patients, RIS codes, gateway modes, duty cycles, TX power
and the next observation; then the full episode summary.

| Episodes | Steps | Mismatching steps | Summaries identical |
|---|---:|---:|---|
| 8 non-hybrid controllers, combined worst case, 30 s, seed 100801 | 960 | 0 | 8/8 |
| MAHDRL-DDM, training seeds 0-2, combined worst case, 30 s | 360 | 0 | 3/3 |
| MAHDRL-DDM, gateway_failure, battery_depletion, changing_positions, 30 s | 360 | 0 | 3/3 |
| MAHDRL-DDM, combined worst case, 300 s | 1,200 | 0 | 1/1 |

Result: `post/step_trace_equivalence.json` (`all_identical: true`).

## 3. Regression tests

| Run | Result | Log |
|---|---|---|
| Before consolidation | 329 passed (exit 0) | `pre/pytest_baseline.log` |
| After consolidation | 341 passed = 329 existing + 12 new (exit 0), 14 third-party warnings (matplotlib/pyparsing) | `post/pytest_post.log` |

New tests (`tests/test_mahdrl_unified.py`): canonical config equals the final config;
topology; exact 5 Hz / 1 Hz packet counts (1,500 + 3,000 per 30 s); canonical and frozen
rollouts identical; all 15 checkpoints load and act within the TX cap; names and
aliases; 11 scenarios and 10 ablations; frozen folders refused as output; training
refuses the checkpoint folder; version-free public names; CLI commands.

## 4. Checkpoints

* All 15 final checkpoints (`hz5-<algo>-s<seed>/final.pt`) load through
  `load_controller` and produce valid actions (unit test, and both evaluation runs).
* All 7 historical PPO checkpoints load with their original loader
  (`wardrl.hospital.final_evaluation.load_model`) and their bytes are unchanged
  afterwards: the 10,000-update `best.pt` and `update-00010000.pt`, the 500-update
  candidate, and the four 500-update campaign arms. `historical_checkpoint_load.json`.

## 5. Topology and configuration

`scripts/mahdrl doctor`: 11 wards, 110 patients (10 ICU, 100 normal), 23 gateways
(3 ICU), 55 chargers, 2 x 512 RIS elements, 5 Hz / 1 Hz, unit-modulus error 0.0,
canonical config equal to `configs/version4/hospital_v4_5charger.json` apart from its
`version`/`name` labels, 15/15 checkpoints, 16/16 final evidence checksums,
`"status": "OK"`.

## 6. Evidence checksums

* `outputs/mahdrl-final-gap0093-20261225/SHA256SUMS`: 16/16 before and after.
* All 27 `SHA256SUMS` files in the project: 0 entries newly broken
  (`post/sha256sums_files_check.json`). Mismatches that already existed before
  consolidation are listed in `MAHDRL_CONSOLIDATION_REPORT.md`.
* Full-file comparison of the pre- and post-consolidation manifests:
  `MAHDRL_FILE_INVENTORY.csv` (`state` column).

## 7. Paths and historical reproduction

* `check_historical_imports.py`: 680 project scripts (outputs, scripts, tests,
  acceptance tests, `wardrl`, ns-3 Python sources) parsed; all 1,532 `wardrl` imports
  resolve (`historical_imports.json`).
* Every path cited in the active documentation was checked to exist
  (`post/doc_path_check.json`).
* All CLI commands were run: `doctor`, `compare`, `simulate`, `evaluate`,
  `train --dry-run`, `plot`, `report`, `test`; `plot` and `train` refuse the
  frozen folders.

## What was not verified

* Training equivalence: `wardrl.mahdrl.training.train` is a line-by-line port of the
  frozen training loop but was not run, because the consolidation forbids training.
* ns-3 and standalone C++ suites were not re-run; consolidation changed no ns-3 or C++
  file (inventory `state` column).
