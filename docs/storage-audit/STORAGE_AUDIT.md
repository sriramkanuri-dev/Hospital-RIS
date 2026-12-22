# Storage Audit Report

**Date:** 2026-12-22  
**Audit root:** `PROJECT/` (inside `CNNP/`)  
**Tool:** Automated recursive scan with SHA-256 duplicate detection

## Summary

| Metric | Value |
|--------|-------|
| Total project size | 41.18 GB (41,184,972,784 bytes) |
| Total files | 67,528 |
| Python .venv | 1.76 GB (40,301 files) — PRESERVED |
| .project-python | 0.089 GB (3,381 files) — PRESERVED |
| Outputs directory | 38.61 GB |
| NS-3 Simulation | 0.69 GB |
| Source code | 44 MB |
| Documentation | 14 MB |
| Configs | 0.4 MB |
| Tests | 17 MB |
| Model checkpoints (.pt) | 25 MB |
| Protected files (60 entries, 57 unchanged) | 3.5 MB |

## Storage by File Extension (Top 15)

| Extension | Size (MB) | File Count |
|-----------|-----------|------------|
| .jsonl | 31,161 | 2,338 |
| .csv | 6,531 | 4,478 |
| .so | 1,138 | 336 |
| .json | 928 | 6,237 |
| (none) | 189 | 3,865 |
| .py | 172 | 11,148 |
| .hpp | 114 | 12,605 |
| .gz | 111 | 269 |
| .png | 103 | 1,031 |
| .pyc | 95 | 3,928 |
| .o | 69 | 622 |
| .h | 61 | 12,938 |
| .a | 35 | 9 |
| .cc | 25 | 3,037 |
| .make | 15 | 2,361 |

## Top 10 Largest Files

| Size (MB) | Path |
|-----------|------|
| 5,154 | outputs/guided-experiments-10000/.../six-hour-50j/heuristic-50j-s98101-21600s.patients.jsonl |
| 3,060 | outputs/guided-experiments-10000/.../dynamic-20261215/six-hour-mahdrl/selected-s98102-21600s.patients.jsonl |
| 423 | outputs/guided-experiments-10000/.../dynamic-20261214/.../invalidated-pre-dispose-fix/selected-s98102-21600s.patients.jsonl |
| 418 | .venv/lib/python3.11/site-packages/torch/lib/libtorch_cpu.so |
| 228 | outputs/guided-experiments-10000/.../dynamic-20261215/checks/crashcase-181f/selected-s98102-900s.patients.jsonl |
| 228 | outputs/guided-experiments-10000/.../dynamic-20261214/checks/retarget-fix/crashcase-selected-s98102-900s.patients.jsonl |
| 201 | outputs/guided-experiments-10000/.../dynamic-20261214/six-hour-mahdrl/selected-s98102-21600s.patients.jsonl |
| 201 | outputs/guided-experiments-10000/.../dynamic-20261214/.../invalidated-pre-tpc-fix/selected-s98102-21600s.patients.jsonl |
| 141 | outputs/guided-experiments-10000/.../final-correction/raw/long-managed-nonfunctional-prefill/mahdrl-best-s97102.patients.jsonl |
| 141 | outputs/guided-experiments-10000/.../final-correction/raw/long-managed/mahdrl-best-s97102.patients.jsonl |

## Top 10 Largest Directories (under PROJECT/)

| Size (GB) | Directory |
|-----------|-----------|
| 30.14 | outputs/guided-experiments-10000/ |
| 8.42 | outputs/final-research/ |
| 1.76 | .venv/ |
| 0.69 | NS-3 Simulation/ |
| 0.09 | .project-python/ |
| 0.01 | docs/ |
| 0.01 | runs/ |
| 0.003 | research-archives/ (parent CNNP) |
| 0.002 | wardrl/ |
| 0.002 | tests/ |

## Duplicate Analysis

| Metric | Value |
|--------|-------|
| Duplicate groups (non-venv) | 1,922 |
| Redundant file copies | 3,702 |
| Wasted storage | 11.97 GB |
| Largest duplicate pattern | icu-reliability held-out seeds: 3 identical copies per seed (geo-balanced, geo-stable, ris-head) |

## Compression Benchmarks

Benchmarked on representative 16 MB samples from each file type:

| Method | JSONL ratio | CSV ratio | JSON ratio | Speed (16 MB) | Decompress |
|--------|-------------|-----------|------------|---------------|------------|
| gzip-6 | 19.9× | 5.3× | 52.1× | 0.2s | 0.03s |
| gzip-9 | 22.0× | 5.4× | 66.4× | 0.4s | 0.03s |
| xz-6 | 33.1× | 7.5× | 99.4× | 2.3s | 0.05s |

40-file aggregate sample ratios: JSONL 15.4× (gzip-9), CSV 5.7× (gzip-9), JSON 13.1× (gzip-9).

## Protected Files

60 entries in the protection manifest. 57 unchanged (verified via SHA-256). 3 intentionally changed by Tasks 8–10:
- `NS-3 Simulation/build/hospital-ns3` (binary rebuilt)
- `NS-3 Simulation/src/cpp/hospital-ns3.cc` (source modified)
- `NS-3 Simulation/src/hospital_ns3/persistent_hospital.py` (source modified)

All 57 unchanged files verified identical to their recorded hashes.

## Python Virtual Environment

- Location: `PROJECT/.venv/`
- Size: 1.76 GB (40,301 files)
- Python version: 3.11.9
- Key packages: PyTorch (libtorch_cpu.so = 418 MB), cppyy (libCling.so = 126 MB)
- Status: **PRESERVED UNCHANGED** per requirements
- Note: This is a Windows environment. A new Linux venv will be needed after migration to pearOS.

## Disposable Caches Already Removed

314 untracked `__pycache__` and `.pytest_cache` files deleted (≈6.3 MB). 13 git-tracked `.pyc` files preserved.
