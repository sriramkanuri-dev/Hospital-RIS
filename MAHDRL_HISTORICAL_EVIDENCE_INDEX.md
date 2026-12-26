# MAHDRL Historical Evidence Index

MAHDRL has one active system (see `MAHDRL_UNIFIED_ARCHITECTURE.md`). Everything below is
internal development history. It is kept unchanged and stays reproducible; none of it
is a separate public version. Stage letters replace the earlier "Version 1-4" labels;
file and folder names that contain those labels are left as they are because they are
recorded evidence.

## Development stages

| Stage | Earlier label | What it contributed | Code | Configurations | Checkpoints | Main results | Reproduce |
|---|---|---|---|---|---|---|---|
| 0 | stage 1 ward simulator | single-ward wireless-powered monitoring simulator, rectenna and channel basics | `wardrl/*.py` (top level) | `configs/synthetic_v0*.yaml` | - | `runs/` | `wardrl` modules, tests |
| A | Version 1 | 100- then 110-bed Wi-Fi hospital with one RIS per ward, hierarchical PPO controller, ns-3 3.44 packet validation, Issues 02-12, DQN/DDPG/QMIX baselines and a first DQN+DDPG+mixer variant | `wardrl/hospital/`, `wardrl/research/`, `NS-3 Simulation/` | `configs/hospital_*.json`, `configs/*.yaml` | `outputs/guided-experiments-10000/icu-110-candidate/best.pt` (10,000 updates), `outputs/guided-experiments-500/*/best.pt` (500 updates) | `outputs/guided-experiments-*`, `outputs/final-research/`, `outputs/issue*`, `outputs/task*`, `docs/ISSUE_*` | `scripts/reproduce_all_results.py` |
| B | Version 2 | dual-RIS ICU, safety-constrained residual MAHDRL with coverage guard, 30-seed pre-registered statistics, RF energy-neutrality audit (FAIL for Wi-Fi) | `wardrl/hospital/residual_mahdrl.py`, `adaptive_coverage.py`, `dueling_dqn.py` | `configs/version2/` | `outputs/v2-*/trained/`, `outputs/version2-20261224/` | `VERSION_2_*.md`, `outputs/v2-final30-20261225/` | scripts in each `outputs/v2-*` folder |
| C | Version 3 | switch to BLE 5.3 + bedside RF charging, lookup-table RIS, firmware builds, three-way BLE cross-check | `wardrl/version3/`, `hardware/version3/` | `configs/version3/` | `outputs/version3-20261225/` | `VERSION_3_*.md` | scripts in `outputs/version3-20261225/` |
| D (final) | Version 4 | physical dual-RIS 2.4 GHz channel, BLE link layer, independent energy ledger, genuine hybrid MAHDRL-DDM, 5 chargers per ward, 3 ICU gateways, exact 5 Hz ICU traffic | `wardrl/version4/` (exposed as `wardrl.mahdrl`) | `configs/version4/hospital_v4_5charger.json` (canonical copy `configs/mahdrl/hospital.json`) | `outputs/mahdrl-5hz-final-20261225/trained/` | `outputs/mahdrl-final-gap0093-20261225/` | `scripts/mahdrl evaluate` |

## Checksums

* Every project file was hashed before consolidation: `outputs/mahdrl-consolidation-20261225/pre_consolidation_SHA256SUMS` (36,527 files; Python environments, `.git` and the 7.6 GB toolchain folder excluded).
* Per-file hashes before and after, with classification: `MAHDRL_FILE_INVENTORY.csv`.
* Folders that carry their own `SHA256SUMS` keep them; the table marks them. Two of them already had mismatches before consolidation (see `MAHDRL_CONSOLIDATION_REPORT.md`).
* `manifest SHA-256` below is the SHA-256 of that folder's lines in the pre-consolidation manifest; recompute it with `outputs/mahdrl-consolidation-20261225/build_historical_index.py`.

## Folders

| Folder | Stage | Files | Size (MB) | .pt files | Own SHA256SUMS | Manifest SHA-256 | Notes |
|---|---|---:|---:|---:|---|---|---|
| `(root files)` | project-wide | 61 | 1.2 | 0 |  | `7b4b800ea07a308c...` |  |
| `NS-3 Simulation` | stage A | 8330 | 289.8 | 0 | yes | `dcc32a252d9b5b49...` |  |
| `PHYSICAL_HARDWARE_VERIFICATION` | project-wide | 1161 | 294.4 | 0 | yes | `60f5ce3f1c456b6a...` |  |
| `acceptance_tests` | project-wide | 2 | 0.0 | 0 |  | `eee900e64ffa6088...` |  |
| `archive` | project-wide | 1 | 0.7 | 0 |  | `9dcadda19d28d86c...` |  |
| `audit` | project-wide | 1 | 0.0 | 0 |  | `a3d8e96f9abf3ba4...` |  |
| `automation` | project-wide | 14 | 0.0 | 0 |  | `aac19350f11e327b...` |  |
| `configs` | project-wide | 21 | 0.1 | 0 |  | `103315a2c4cf8252...` |  |
| `docs` | project-wide | 63 | 32.9 | 0 |  | `b6e39916642e47b0...` |  |
| `hardware` | project-wide | 19 | 36.2 | 0 |  | `ead293709d1886bc...` |  |
| `outputs/ai-baselines-smoke-20261224` | stage A | 5 | 1.0 | 3 |  | `f10fbbe1784ca177...` |  |
| `outputs/corrective-engineering-20261224` | stage A | 14 | 43.0 | 0 |  | `21a85a77a6518d96...` |  |
| `outputs/dqn-ddm-correction-20261224` | stage A | 73 | 493.0 | 2 |  | `e58864c28ca2c181...` |  |
| `outputs/dqn-fix-20261224` | stage A | 5 | 23.9 | 0 |  | `75ec53c6e3699857...` |  |
| `outputs/dqn-lr1e-4-150ep-20261224` | stage A | 53 | 283.8 | 17 |  | `5af463d9a5b2df05...` |  |
| `outputs/environment-restoration` | stage A | 7706 | 1131.4 | 0 |  | `e6590425c1d193dc...` |  |
| `outputs/failure-diagnosis-20261223` | stage A | 56 | 148.3 | 0 |  | `32f6de638072a522...` |  |
| `outputs/final-research` | stage A | 5125 | 592.8 | 40 | yes | `b6aff4ec50b863a4...` |  |
| `outputs/guided-experiments-10000` | stage A | 5285 | 1599.8 | 60 |  | `63d3f992cedd08e5...` | hierarchical PPO, 10,000 updates (`icu-110-candidate/best.pt`) |
| `outputs/guided-experiments-500` | stage A | 84 | 9.0 | 16 |  | `d71a03c6611cc73d...` | hierarchical PPO, 4 arms x about 500 updates |
| `outputs/hospital-ris-mahdrl-final-improvements-20261211-r5.zip` | stage A | 1 | 34.2 | 0 |  | `21f4e156440a46da...` |  |
| `outputs/hospital-ris-mahdrl-final-improvements-20261211-r5.zip.sha256` | stage A | 1 | 0.0 | 0 |  | `f47a50b52ec5a8e0...` |  |
| `outputs/issue02-20261223` | stage A | 79 | 176.5 | 0 |  | `4337a22bf336de4f...` |  |
| `outputs/issue02-delivery-20261223` | stage A | 94 | 113.9 | 0 |  | `35d0db4f749730f1...` |  |
| `outputs/issue03-failover-20261223` | stage A | 251 | 950.1 | 0 |  | `b85136b43ffcaa31...` |  |
| `outputs/issue04-20261223` | stage A | 222 | 811.3 | 0 |  | `ada3b169973a2bfb...` |  |
| `outputs/issue04-tpc-fix-20261223` | stage A | 57 | 257.9 | 0 |  | `ef089843e6bda1c9...` |  |
| `outputs/issue05-20261223` | stage A | 29 | 129.1 | 0 |  | `4b0b794d0f6755cd...` |  |
| `outputs/issue05-retry-evidence-20261223` | stage A | 5 | 0.0 | 0 |  | `6b17d0819d126755...` |  |
| `outputs/issue06-assoc-to-20261223` | stage A | 28 | 128.6 | 0 |  | `5edfb3f54dae7da9...` |  |
| `outputs/issue06-diag-20261223` | stage A | 6 | 10.4 | 0 |  | `01d864ad43dec9e3...` |  |
| `outputs/issue06-mbb-20261223` | stage A | 27 | 128.9 | 0 |  | `8902aaa8d5469156...` |  |
| `outputs/issue06-patient101-coverage-20261223` | stage A | 2 | 0.0 | 0 |  | `032e582b5eb88aa8...` |  |
| `outputs/issue06-retry250-20261223` | stage A | 27 | 128.6 | 0 |  | `09c8b7e2b5563e9a...` |  |
| `outputs/issue06-ris-stab-20261223` | stage A | 27 | 128.6 | 0 |  | `35f589c99834c081...` |  |
| `outputs/issue06-unassoc-500ms-20261223` | stage A | 27 | 128.6 | 0 |  | `e83187706fa5cb8f...` |  |
| `outputs/issue06-unassoc-retry-20261223` | stage A | 28 | 128.6 | 0 |  | `fb65ef83a27405f3...` |  |
| `outputs/issue07-patient101-20261223` | stage A | 2 | 0.0 | 0 |  | `6ffa5ae0aa59edd5...` |  |
| `outputs/issue08-decision-delay-20261223` | stage A | 1 | 0.0 | 0 |  | `3b67afe10e88d3e8...` |  |
| `outputs/issue09-allward-hyst-20261223` | stage A | 27 | 128.3 | 0 |  | `325dee4a855381ba...` |  |
| `outputs/issue09-channel-isolation-20261224` | stage A | 27 | 128.4 | 0 |  | `a62c76389bfb2138...` |  |
| `outputs/issue09-closeout-regression-20261224` | stage A | 19 | 43.0 | 0 |  | `d873d275d3e0b363...` |  |
| `outputs/issue09-final-attempt-20261224` | stage A | 27 | 127.8 | 0 |  | `92b6f5cad694411c...` |  |
| `outputs/issue09-final-pass-20261224` | stage A | 28 | 127.8 | 0 |  | `03148a02900d6e00...` |  |
| `outputs/issue09-hyst15-parity-20261223` | stage A | 27 | 128.3 | 0 |  | `99167bb2f55b74da...` |  |
| `outputs/issue09-icu-assoc-diag-20261224` | stage A | 20 | 85.4 | 0 |  | `409a1406d03327a3...` |  |
| `outputs/issue09-icu-assoc-hold-20261224` | stage A | 30 | 128.0 | 0 |  | `fa9b11784365a393...` |  |
| `outputs/issue09-icu-mask-off-control-20261224` | stage A | 10 | 42.7 | 0 |  | `6b9734f13be4f9cc...` |  |
| `outputs/issue09-icu-measured-hold-20261224` | stage A | 30 | 128.0 | 0 |  | `3cf983393c1b89f5...` |  |
| `outputs/issue09-icu-ris-hold-20261224` | stage A | 30 | 128.0 | 0 |  | `145fbcf365c2cdc0...` |  |
| `outputs/issue09-icu-stay-phase-20261224` | stage A | 32 | 128.0 | 0 |  | `d97fd5cff6133528...` |  |
| `outputs/issue09-matched-guard-20261224` | stage A | 27 | 128.3 | 0 |  | `70a679d5c73dad89...` |  |
| `outputs/issue09-measured-escape-20261223` | stage A | 27 | 128.3 | 0 |  | `9ed7279044896b12...` |  |
| `outputs/issue09-measured-guard-20261224` | stage A | 27 | 128.3 | 0 |  | `e0d3f1bf8e2af8fc...` |  |
| `outputs/issue09-normal-guard-20261224` | stage A | 31 | 128.4 | 0 |  | `74b9a7a867a70897...` |  |
| `outputs/issue09-ris-cooldown-20261223` | stage A | 27 | 128.5 | 0 |  | `c537e13e3c404989...` |  |
| `outputs/issue09-ris-transition-20261224` | stage A | 27 | 128.4 | 0 |  | `9a7fe177bb5481c2...` |  |
| `outputs/issue09-safe-hyst15-20261223` | stage A | 27 | 128.3 | 0 |  | `44dfb1646142b6c1...` |  |
| `outputs/issue09-tpc-age-s-20261223` | stage A | 27 | 128.3 | 0 |  | `6530088b1ddbdf84...` |  |
| `outputs/issue09-tpc-boost-20261223` | stage A | 27 | 128.3 | 0 |  | `09c1dfe34f057575...` |  |
| `outputs/issue10-socket-replay-20261224` | stage A | 13 | 13.5 | 0 |  | `2267a1dfb09fd459...` |  |
| `outputs/issue11-backup-savings-20261224` | stage A | 30 | 128.6 | 0 |  | `aeb0caf26a88137c...` |  |
| `outputs/issue11-backup-sleep-wake-20261224` | stage A | 2 | 0.0 | 0 |  | `bc925bd6126b7792...` |  |
| `outputs/issue11-energy-audit-20261224` | stage A | 1 | 0.0 | 0 |  | `04c2fbcfdaf527dc...` |  |
| `outputs/issue11-phy-state-20261224` | stage A | 58 | 257.5 | 0 |  | `31e63f99592b870d...` |  |
| `outputs/issue11-rf-neutrality-20261224` | stage A | 2 | 0.1 | 0 |  | `1d7f276ebddbc9b1...` |  |
| `outputs/issue12-final-validation-20261224` | stage A | 36 | 128.7 | 0 |  | `00e0a25876549117...` |  |
| `outputs/issue12-icu-stall-escape-20261224` | stage A | 30 | 128.7 | 0 |  | `e4bf191ea62b822e...` |  |
| `outputs/issue12-independent-20261224` | stage A | 30 | 128.8 | 0 |  | `05fe1b1a516d9696...` |  |
| `outputs/issue12-resumed-final-regression-20261224` | stage A | 13 | 43.0 | 0 |  | `cd8bcdd038d248f0...` |  |
| `outputs/issue12-stay-phase-fresh-20261224` | stage A | 90 | 386.4 | 0 |  | `0f57713035e9209a...` |  |
| `outputs/mahdrl-5hz-final-20261225` | final | 279 | 46.9 | 240 | yes | `74a0869f5c3102bb...` | exact 5 Hz workload; **trained the final 15 checkpoints**; ablations and robustness, seeds 99801-99830 |
| `outputs/mahdrl-constrained-final-20261225` | final | 284 | 47.0 | 240 | yes | `8c3543b71f1b697b...` | constrained hybrid, 15 retraining runs, seeds 99501-99530 |
| `outputs/mahdrl-energy-300s-final-20261225` | final | 7 | 0.0 | 0 | yes | `c8f1e68401a1b168...` | 300 s deficits, seeds 100301-100330 |
| `outputs/mahdrl-energy-neutrality-final-20261225` | final | 7 | 0.0 | 0 | yes | `adbedccdb82ad17f...` | energy-neutrality validation, seeds 100201-100230 |
| `outputs/mahdrl-final-20261225` | final | 264 | 46.2 | 240 |  | `abeb8f907dbadbba...` | unified report build after round 2 |
| `outputs/mahdrl-final-5hz-optimization-20261225` | final | 21 | 0.7 | 0 | yes | `4fa50e2046f36a24...` | 5 Hz optimisation study |
| `outputs/mahdrl-final-corr-20261225` | final | 4 | 0.0 | 0 | yes | `44b16feddc258a46...` | targeted correction, unseen seeds 99301-99330 |
| `outputs/mahdrl-final-gap0093-20261225` | final | 17 | 0.7 | 0 | yes | `3503ddecc2c51392...` | **canonical final evidence**: unseen seeds 100801-100830, 9 controllers, 300 s, 11 scenarios |
| `outputs/mahdrl-final-gate-20261225` | final | 4 | 0.0 | 0 | yes | `60df4e0f3489e47b...` | strict gate evaluation, seeds 99401-99430 |
| `outputs/mahdrl-final-precision-20261225` | final | 17 | 0.7 | 0 | yes | `046a1ef01558d75f...` | final precision correction, seeds 100701-100730; physical-bound diagnosis |
| `outputs/mahdrl-icu-aoi-final-20261225` | final | 7 | 0.0 | 0 | yes | `a30e8925c0b9a738...` | ICU AoI validation, seeds 100001-100030 |
| `outputs/mahdrl-icu-aoi-gateway-correction-20261225` | final | 7 | 0.0 | 0 | yes | `fe59e3da4b358506...` | third ICU gateway, seeds 100101-100130 |
| `outputs/mahdrl-issue03-approved-20261225` | final | 6 | 0.0 | 0 | yes | `845583467f16415b...` | remaining 300 s deficits, seeds 100401-100430 |
| `outputs/mahdrl-issue04-final-20261225` | final | 15 | 0.7 | 0 | yes | `8fa0ab620415c2f8...` | reward, hysteresis and sustained neutrality, seeds 100601-100630 |
| `outputs/mahdrl-precision-final-20261225` | final | 22 | 0.7 | 0 | yes | `547029dd063cff6e...` | precision validation, seeds 99601-99630 |
| `outputs/mahdrl-round1-20261225` | final | 92 | 23.9 | 48 | yes | `258add63c46bbb82...` | round 1 (2 chargers per ward), seeds 99101-99130 |
| `outputs/mahdrl-round2-20261225` | final | 290 | 47.7 | 240 | yes | `8c69f9f1393e0ea6...` | round 2 (5 chargers per ward, ICNIRP-compliant layout), seeds 99201-99230 |
| `outputs/mahdrl-system-audit-20261225` | final | 6 | 0.3 | 0 | yes | `b73b62d8b7e27602...` | system engineering audit (4 Hz), topology map, seeds 99701-99730 |
| `outputs/ns3-executable-repair-20261223` | stage A | 25 | 4.0 | 0 |  | `2d030a2e6b8c7d51...` |  |
| `outputs/ns3-gym-integration-20261224` | stage A | 11 | 42.9 | 0 |  | `90a53006b3cf5414...` |  |
| `outputs/preliminary-training-20261224` | stage A | 1022 | 8113.4 | 16 |  | `1aad2366c58acc92...` |  |
| `outputs/professor-progress-doc-20261225` | project-wide | 30 | 9.4 | 0 |  | `a31654ee1cdb0e50...` | professor progress documents (stage C and earlier) |
| `outputs/retraining-fixed-20261224` | stage A | 358 | 3005.4 | 11 |  | `70b44caa342c1626...` |  |
| `outputs/task0-single-ris-codebook-20261224` | stage A | 45 | 378.1 | 0 |  | `c1d2dc371fc945c1...` |  |
| `outputs/task1-ba-debug-20261224` | stage A | 40 | 288.8 | 0 | yes | `00841260a4367aae...` |  |
| `outputs/task2-ddm-freshness-20261224` | stage A | 65 | 566.9 | 0 |  | `362c1b535e976a41...` |  |
| `outputs/task2b-ddm-micro-20261224` | stage A | 103 | 736.1 | 0 |  | `c402a27a8501090f...` |  |
| `outputs/task2c-ddm-rf-20261224` | stage A | 27 | 226.6 | 0 |  | `f0bd092b8d1a2501...` |  |
| `outputs/task3-dqn-stability-20261224` | stage A | 48 | 298.5 | 17 |  | `0d4a3b91a8215a62...` |  |
| `outputs/task4-final-validation-20261224` | stage A | 37 | 271.7 | 0 |  | `943eef4a0c7be656...` |  |
| `outputs/training-diagnosis-20261224` | stage A | 1 | 0.0 | 0 |  | `ded8548a4e3e157d...` |  |
| `outputs/training-readiness-20261224` | stage A | 93 | 90.4 | 7 |  | `3650689d34cdb22b...` |  |
| `outputs/v2-adaptive-20261225` | stage B | 95 | 374.1 | 48 |  | `810e95eef70bfb2e...` |  |
| `outputs/v2-corrective-20261225` | stage B | 252 | 2351.1 | 6 |  | `307f333d16717b90...` |  |
| `outputs/v2-energy-redesign-20261225` | stage B | 3 | 0.0 | 0 |  | `9065f8f9f3c89bee...` |  |
| `outputs/v2-energy-train-20261224` | stage B | 140 | 1254.5 | 64 |  | `47b28b4693118e75...` |  |
| `outputs/v2-final-20261224` | stage B | 58 | 458.1 | 0 |  | `273f2f787dfe3677...` |  |
| `outputs/v2-final30-20261225` | stage B | 1105 | 10195.5 | 0 |  | `0957849ca8269230...` |  |
| `outputs/v2-multiseed-20261224` | stage B | 446 | 4375.6 | 223 |  | `53c88b698ffb7ac4...` |  |
| `outputs/v2-publication-figures-20261224` | stage B | 68 | 6.5 | 0 |  | `e16f8361f5412043...` |  |
| `outputs/v2-residual-20261225` | stage B | 350 | 2694.9 | 96 |  | `99fbcd0dc61b99b5...` |  |
| `outputs/v3-reference-policies-20261225` | stage C | 2 | 0.1 | 0 |  | `f9f175907cbf2038...` | evaluation-only fixed and random references for stage C |
| `outputs/version2-20261224` | stage B | 72 | 603.5 | 0 |  | `88d80a3bb92dfd70...` |  |
| `outputs/version3-20261225` | stage C | 216 | 30.2 | 180 | yes | `54c32065e1468c02...` | BLE + RF harvesting study; three-way ns-3 / C++17 / Python BLE cross-check |
| `outputs/version4-20261225` | final | 316 | 49.5 | 240 | yes | `b413c72b92927a38...` | first physics-grounded BLE + dual-RIS hybrid study; original task-387 snapshot |
| `runs` | project-wide | 46 | 9.7 | 22 |  | `1ffa14a99e09864b...` |  |
| `scripts` | project-wide | 82 | 0.6 | 0 |  | `b201d89c980e52d1...` |  |
| `tests` | project-wide | 65 | 0.2 | 0 |  | `84a2d4bebe29f506...` |  |
| `validation` | project-wide | 2 | 0.0 | 0 |  | `9850ef3c132be4a6...` |  |
| `wardrl` | stage 0 | 97 | 0.8 | 0 |  | `aed164701f66dad8...` |  |
| `wardrl.egg-info` | project-wide | 6 | 0.0 | 0 |  | `ebb3ca6b99330ed7...` |  |

Full manifest digests: `outputs/mahdrl-consolidation-20261225/historical_folder_digests.tsv`.
