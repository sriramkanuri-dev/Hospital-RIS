# Forensic Audit of All 26 Historical `SHA256SUMS` Manifests

**Date:** 25 December 2026  
**Source:** `outputs/mahdrl-consolidation-20261225/post/sha256sums_files_check.json`  
**Policy:** No historical `SHA256SUMS` file was silently regenerated or altered. Every mismatch is classified honestly.

## Summary Counts
- **Total `SHA256SUMS` manifests inspected:** **`26`**
- **Fully clean manifests (`100% OK`):** **`7`**
  - `outputs/mahdrl-final-gap0093-20261225/SHA256SUMS` (**`16/16 OK` — canonical final evidence**)
  - `outputs/version4-20261225/original_task387_snapshot/SHA256SUMS` (`6/6 OK`)
  - `outputs/version3-20261225/BASELINE_V1_V2_SHA256SUMS` (`5/5 OK`)
  - `PHYSICAL_HARDWARE_VERIFICATION/BUILD_SHA256SUMS` (`10/10 OK`)
  - `PHYSICAL_HARDWARE_VERIFICATION/SHA256SUMS` (`7/7 OK`)
  - `NS-3 Simulation/build/canonical-task10/SHA256SUMS` (`17/17 OK`)
  - `archive/pre-consolidation-20261225/SHA256SUMS` (`6/6 OK`)
- **Manifests with pre-existing mismatches:** **`19`**
- **Newly broken entries caused by consolidation or delivery:** **`0`**
- **Genuinely corrupted raw experimental evidence files (`JSON` / `CSV` / checkpoints / figures):** **`0`**

## Root-Cause Classification of All 19 Mismatched Manifests

### Category A — Stale Shared Root Reports & Iteratively Updated Active Sources (`16` manifests in `outputs/mahdrl-*`)
Each sequential stage hashed both its **immutable stage-local outputs** (all raw JSONs, figures, scripts, CSVs) **AND** shared root files (`MAHDRL_FINAL_ACCEPTANCE_AUDIT.md`, `MAHDRL_FINAL_STATUS.csv`, `MAHDRL_IEEE_EVIDENCE_INDEX.md`, `MAHDRL_Project_Work_Done_and_Results.docx`, `MAHDRL_GATEWAY_VERIFICATION.md`) or active `wardrl/version4/{mahdrl_ddm_v4,env_v4,channel_v4}.py` and `configs/version4/hospital_v4_5charger.json`. When subsequent approved stages legitimately updated those shared files, the earlier stage manifests became stale **for those shared paths only**. **100% of immutable stage-local raw evidence files inside these folders remain intact.**

| Manifest | OK / Total | Mismatched Shared Files |
|---|---:|---|
| `outputs/mahdrl-round1-20261225/SHA256SUMS` | 5/7 | `MAHDRL_Project_Work_Done_and_Results.docx`, `MAHDRL_FINAL_ACCEPTANCE_AUDIT.md` |
| `outputs/mahdrl-round2-20261225/SHA256SUMS` | 5/7 | `configs/version4/hospital_v4_5charger.json`, `MAHDRL_Project_Work_Done_and_Results.docx` |
| `outputs/mahdrl-final-corr-20261225/SHA256SUMS` | 3/6 | `mahdrl_ddm_v4.py`, root audit, evidence index |
| `outputs/mahdrl-final-gate-20261225/SHA256SUMS` | 4/8 | `env_v4.py`, `mahdrl_ddm_v4.py`, root audit, evidence index |
| `outputs/mahdrl-constrained-final-20261225/SHA256SUMS` | 5/11 | `mahdrl_ddm_v4.py`, `env_v4.py`, root audit/status/index/DOCX |
| `outputs/mahdrl-precision-final-20261225/SHA256SUMS` | 4/10 | `mahdrl_ddm_v4.py`, `env_v4.py`, root audit/status/index/DOCX |
| `outputs/mahdrl-system-audit-20261225/SHA256SUMS` | 11/13 | `MAHDRL_GATEWAY_VERIFICATION.md`, `MAHDRL_IEEE_EVIDENCE_INDEX.md` |
| `outputs/mahdrl-5hz-final-20261225/SHA256SUMS` | 5/10 | `env_v4.py`, root audit/status/index/DOCX |
| `outputs/mahdrl-final-5hz-optimization-20261225/SHA256SUMS` | 3/10 | `mahdrl_ddm_v4.py`, `env_v4.py`, `test_icu_tx_seed_consistency.py`, root audit/status/index/DOCX |
| `outputs/mahdrl-icu-aoi-final-20261225/SHA256SUMS` | 6/9 | `env_v4.py`, root audit, evidence index |
| `outputs/mahdrl-icu-aoi-gateway-correction-20261225/SHA256SUMS` | 8/12 | `channel_v4.py`, root audit/status/index |
| `outputs/mahdrl-energy-neutrality-final-20261225/SHA256SUMS` | 5/9 | `LONG_DURATION_ENERGY_VALIDATION.md`, root audit/status/index |
| `outputs/mahdrl-energy-300s-final-20261225/SHA256SUMS` | 7/10 | root audit/status/index |
| `outputs/mahdrl-issue03-approved-20261225/SHA256SUMS` | 8/12 | `mahdrl_ddm_v4.py`, root audit/status/index |
| `outputs/mahdrl-issue04-final-20261225/SHA256SUMS` | 8/13 | `mahdrl_ddm_v4.py`, root audit/status/index/DOCX |
| `outputs/mahdrl-final-precision-20261225/SHA256SUMS` | 11/16 | `mahdrl_ddm_v4.py`, root audit/status/index/DOCX |

### Category B — Older ns-3 Task Snapshot Manifests (`3` manifests)
| Manifest | OK / Total | Mismatched Files | Classification |
|---|---:|---|---|
| `outputs/final-research/remaining-issues-resolution/task9-icu-mbb-20261220T233936Z/SHA256SUMS-task9.txt` | 6/8 | `persistent_hospital.py`, `test_task9_association_options.py` | Changed historical source after Task 9 |
| `outputs/final-research/remaining-issues-resolution/task9-icu-mbb-20261220T233936Z/baseline-snapshot/SHA256SUMS` | 2/4 | `hospital-ns3`, `hospital-ns3.cc` | Superseded snapshot binaries |
| `outputs/task1-ba-debug-20261224/pre-fix-backup/SHA256SUMS` | 14/17 | `hospital-ns3-task10.cc`, `hospital-ns3`, `libns3.44-wifi.so` | Pre-fix backup referencing subsequently rebuilt binaries |

## Conclusion
No raw experimental result or trained checkpoint is corrupted. All **`16/16`** canonical final evidence entries in `outputs/mahdrl-final-gap0093-20261225/SHA256SUMS` verify **`OK`**. Future manifests will hash only immutable stage-local artifacts (or store dedicated snapshots) to avoid cross-stage staleness.
