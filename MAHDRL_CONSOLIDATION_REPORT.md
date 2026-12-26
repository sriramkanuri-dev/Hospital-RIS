# MAHDRL Consolidation Report (25 December 2026)

**MAHDRL: Multi-Agent Hybrid Deep Reinforcement Learning for RIS-Assisted Energy-Efficient Hospital Monitoring**

## Outcome

MAHDRL now has one active, version-independent system: the `wardrl.mahdrl` package,
one canonical configuration and one CLI. The frozen final implementation, its
checkpoints and every historical result are unchanged and still reproduce. Simulation
behaviour did not change: the final protocol reproduces all 350 stored fields bit for
bit, and 15 selected episodes match step by step (`MAHDRL_EQUIVALENCE_VERIFICATION.md`).

No model was trained, no result file was changed, nothing was deleted, nothing was
pushed, no Version 5 was created, and the website, IEEE manuscript and packaging were
not touched.

## Approach and why

The final simulation and controller code is in `wardrl/version4/`. It was **not moved or
renamed**, because:

* part of it is checksum-recorded as frozen evidence
  (`outputs/mahdrl-final-gap0093-20261225/SHA256SUMS` covers `mahdrl_ddm_v4.py`);
* the trained checkpoints were produced and validated against it;
* 34 reproduction scripts in `outputs/` and 15 test files import
  `wardrl.version4`; moving it would break them or require editing evidence.

Instead, `wardrl/mahdrl/` is the single active interface. It gives every concern a
version-free module and name, makes the canonical configuration the default, and
turns the final-study scripts (evaluation, statistics, training, figures) into library
functions that write only to new folders. It adds no simulation or learning code, so
controller mathematics, weights, rewards, physics and acceptance thresholds are
untouched.

## Files added

| Path | Purpose |
|---|---|
| `wardrl/mahdrl/__init__.py` | public API and project title |
| `wardrl/mahdrl/config.py` | canonical config path, expected topology, `verify_topology` |
| `wardrl/mahdrl/environment.py` | `HospitalEnv` (frozen env, canonical default config), `make_env`, `SCENARIOS` |
| `wardrl/mahdrl/mobility.py`, `ris.py`, `ble.py`, `network.py`, `gateways.py`, `harvesting.py`, `energy.py` | version-free names for the physical models |
| `wardrl/mahdrl/dqn.py`, `ddpg.py`, `qmix.py`, `hybrid.py`, `baselines.py` | controllers; `hybrid.ABLATIONS` lists the 10 ablations |
| `wardrl/mahdrl/checkpoints.py` | 9-controller registry, `load_controller`, historical PPO checkpoint registry |
| `wardrl/mahdrl/evaluation.py` | final evaluation protocol (`run_final_validation`), refuses frozen folders |
| `wardrl/mahdrl/statistics.py` | paired statistics and Holm-Bonferroni |
| `wardrl/mahdrl/training.py` | final training loop (`train`, `plan`), new folders only |
| `wardrl/mahdrl/visualization.py` | figures from a validation JSON into a new folder |
| `configs/mahdrl/hospital.json` | canonical configuration |
| `configs/mahdrl/EXPERIMENT_OVERRIDES.md` | documented overrides |
| `tests/test_mahdrl_unified.py` | 12 tests for the unified interface |
| `docs/mahdrl/*.md` | installation, simulation, training, reproduction, hardware/firmware, final research report, acceptance scorecard, evidence index |
| `MAHDRL_UNIFIED_ARCHITECTURE.md`, `MAHDRL_CONSOLIDATION_REPORT.md`, `MAHDRL_EQUIVALENCE_VERIFICATION.md`, `MAHDRL_HISTORICAL_EVIDENCE_INDEX.md`, `MAHDRL_WEBSITE_COMPATIBILITY_AUDIT.md`, `MAHDRL_FILE_INVENTORY.csv`, `MAHDRL_FINAL_DIRECTORY_TREE.txt`, `MAHDRL_CONSOLIDATION_SHA256SUMS` | deliverables |
| `outputs/mahdrl-consolidation-20261225/` | manifests, equivalence runs and their scripts |
| `archive/pre-consolidation-20261225/` | byte copies (with `SHA256SUMS`) of every pre-existing file edited below |

## Files modified (originals archived byte for byte)

| Path | Change |
|---|---|
| `wardrl/cli.py` | rewritten on `wardrl.mahdrl`. Fixes: `train`, `plot` and `report` pointed at scripts that do not exist (`run_final_experiments.py`, `build_final_report_and_figures.py` in the final folder); `simulate` and `doctor` used the environment's default 2-charger configuration instead of the final 5-charger one; `plot`/`report` fell back to scripts that write into evidence folders and the project root. New: `simulate --controller --train-seed`, `evaluate --out`, `train --out / --dry-run`, `plot --out`, `report --out`, `test` passes arguments to pytest. `doctor` still prints pure JSON with `wards`, `patients`, `unit_modulus_error` (as `tests/test_cli.py` requires) and now also checks topology, configuration, checkpoints and evidence checksums. |
| `pyproject.toml` | project description is now the research title; added the `mahdrl` console script (same entry point as `wardrl`; `pip install -e .` needed to put it on PATH) |
| `README.md` | rewritten for the single system |
| `HANDOVER.md`, `FILE_INDEX.md` | new section at the top; previous content kept unchanged below a marker |

`scripts/mahdrl` was archived for reference but not changed; it already runs
`python -m wardrl.cli`.

## Files moved or deleted

None.

## Compatibility

* `wardrl.version4` imports, class names and checkpoint folder names are unchanged.
* `mahdrl-ddm-v4` is accepted as an alias of `mahdrl-ddm`.
* `configs/version4/*.json` and every older configuration are unchanged; the
  canonical file is a copy, and a test keeps it equal in substance to the final one.
* `HospitalV4Env`'s own default (`configs/version4/hospital_v4_2p4ghz.json`, 2 chargers
  per ward) is unchanged for the historical scripts that rely on it; `HospitalEnv` and the
  CLI use the canonical 5-charger configuration.
* Ablation label `full_mahdrl_ddm_v4` is `full_mahdrl_ddm` in `wardrl.mahdrl.ABLATIONS`.

## Repository audit and classification

Every hashed file is classified in `MAHDRL_FILE_INVENTORY.csv` (columns: path, size,
SHA-256 before and after, change state, classification, stage, note).

| Classification | Main locations |
|---|---|
| Canonical active implementation | `wardrl/mahdrl/`, `wardrl/version4/`, `wardrl/cli.py`, `scripts/mahdrl`, `configs/mahdrl/`, `configs/version4/hospital_v4_5charger.json` |
| Required supporting dependency | `tests/`, `acceptance_tests/`, `pyproject.toml`, `requirements.lock.txt`, `scripts/run-tests.sh`, `hardware/`, `PHYSICAL_HARDWARE_VERIFICATION/` (firmware, emulation, bench), active docs |
| Historical research implementation | stage 0 `wardrl/*.py`; stage A/B `wardrl/hospital/`, `wardrl/research/`, `NS-3 Simulation/src|scripts|tests`; stage C `wardrl/version3/`; older `configs/` and `scripts/`; `automation/` (not modified) |
| Duplicate or obsolete (kept) | `NS-3 Simulation/web/` (diverged copy of the website), `wardrl.egg-info/` (stale metadata), `archive/`, `.venv.broken-cachyos-20261222/` |
| Generated research evidence | `outputs/`, `runs/`, `NS-3 Simulation/results|graphs|build`, firmware `builds/`, root and `docs/` reports |
| External dependency | `.venv/`, `.project-python/`, `PHYSICAL_HARDWARE_VERIFICATION/toolchains/`, `NS-3 Simulation/vendor/` |

Dependency findings used before changing anything:

* `wardrl/version4` is imported by 34 scripts in `outputs/`, 15 test files and
  `wardrl/cli.py`; it reads `configs/version4/` through its own `ROOT`.
* The final evaluation loads `outputs/mahdrl-5hz-final-20261225/trained/hz5-<algo>-s<seed>/final.pt`
  with `energy_projection=True, use_lagrangian=True` for the hybrid.
* `tests/test_cli.py` runs `python -m wardrl.cli doctor/simulate` and parses JSON.
* The website (`wardrl/hospital/api.py`) depends only on stage A/B modules.

## Pre-existing issues found (not caused by consolidation, not fixed)

* 19 `SHA256SUMS` files already had entries that did not match before consolidation.
  16 are in `outputs/mahdrl-*` stage folders: each later stage re-generated root reports
  (`MAHDRL_FINAL_ACCEPTANCE_AUDIT.md`, `MAHDRL_FINAL_STATUS.csv`,
  `MAHDRL_IEEE_EVIDENCE_INDEX.md`, `MAHDRL_Project_Work_Done_and_Results.docx`) or
  `wardrl/version4` sources that an earlier stage had recorded. The other 3 are older
  ns-3 task snapshots (two in `outputs/final-research/remaining-issues-resolution/task9-icu-mbb-20261220T233936Z/`,
  one in `outputs/task1-ba-debug-20261224/pre-fix-backup/`). The canonical final folder
  (16/16) and the firmware, hardware and stage C/D snapshot sums all match. Details:
  `outputs/mahdrl-consolidation-20261225/post/sha256sums_files_check.json`.
* The ablation study predates the final channel, environment and controller changes and
  is inference-time only (`docs/mahdrl/ACCEPTANCE_SCORECARD.md`, row 14).
* The frozen final-report builder `outputs/mahdrl-final-gap0093-20261225/build_final_report.py`
  writes into the frozen folder and overwrites the root `.docx`; the new CLI never calls it.

## Verification summary

| Check | Result |
|---|---|
| 329 existing tests, before / after | 329 passed / 329 passed (+12 new, 341 total) |
| CLI health check | `doctor`: `"status": "OK"` |
| Final checkpoints load | 15/15 |
| Historical PPO checkpoints load | 7/7, bytes unchanged |
| Final evidence checksums | 16/16 |
| All project `SHA256SUMS` files | 0 newly broken entries |
| Topology and configuration | exact match |
| Final protocol reproduction | 350/350 fields bit-identical (pre and post) |
| Per-step traces | 15 episodes, 2,880 steps, 0 mismatches |
| Historical imports | 680 scripts, 1,532 imports, 0 failures |
| Documentation paths | see `MAHDRL_EQUIVALENCE_VERIFICATION.md` section 7 |

## Next steps awaiting approval

1. Website integration with the unified system (`MAHDRL_WEBSITE_COMPATIBILITY_AUDIT.md`).
2. Final distributable packaging.
