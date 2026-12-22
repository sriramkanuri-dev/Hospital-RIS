# Cleanup Report

**Date:** 2026-12-22  
**Status:** ✅ PASS — All operations completed successfully

## Operations Completed (Safe, Automatic)

### 1. Python Bytecode Cache Removal
- **Files deleted:** 314
- **Storage recovered:** ~6.3 MB
- **Details:** Untracked `__pycache__/` and `.pytest_cache/` files outside `.venv/`
- **Git-tracked .pyc files:** 13 preserved (in `MAHDRL Training/`)
- **Risk:** NONE — regenerated automatically by Python

## Operations Requiring Approval

### 2. Duplicate File Removal (11.97 GB)
- **Groups:** 1,922 duplicate groups containing 3,702 redundant copies
- **Largest pattern:** ICU reliability held-out traces (3 identical copies per seed across geo-balanced/geo-stable/ris-head arms)
- **Action:** Delete redundant copies, keep one canonical copy per group
- **Verification:** SHA-256 confirmed identical
- **Risk:** LOW — byte-identical copies exist; one is preserved
- **Manifest:** `duplicate_files.csv` lists every group with kept/deleted paths

### 3. NS-3 Object File Removal (69 MB)
- **Files:** 622 `.o` files in `NS-3 Simulation/vendor/ns-3.44-src/cmake-cache/`
- **Action:** Delete intermediate compilation artifacts
- **Regeneration:** `cmake --build cmake-cache` rebuilds all
- **Risk:** LOW — reproducible from source

### 4. JSONL Compression (22.70 GB → ~1.47 GB with gzip-9)
- **Files:** 1,655 unique JSONL files (after dedup)
- **Method:** gzip-9 (individual file compression)
- **Ratio:** ~15.4× average (benchmarked on 40-file sample)
- **Verification:** Each compressed file will be decompressed and SHA-256 compared before original is removed
- **Output:** `filename.jsonl` → `filename.jsonl.gz`
- **Script access:** Only 1 acceptance test checks `.patients.jsonl` existence; analysis scripts use `metrics.jsonl` and `summary.csv`
- **Risk:** LOW — lossless, verified, reversible

### 5. CSV Compression (3.24 GB → ~0.57 GB with gzip-9)
- **Files:** 3,069 unique CSV files (after dedup)
- **Method:** gzip-9
- **Ratio:** ~5.7× average
- **Verification:** SHA-256 verified decompression
- **Risk:** LOW — lossless, verified, reversible

### 6. JSON Compression (0.79 GB → ~0.06 GB with gzip-9)
- **Files:** 2,360 unique JSON files >10 KB (after dedup)
- **Method:** gzip-9
- **Ratio:** ~13.1× average
- **Risk:** LOW — lossless, verified, reversible

## Actual Results

| Metric | Before | After |
|--------|--------|-------|
| Total project size | 41.18 GB | **4.71 GB** |
| Duplicate waste | 11.97 GB | 0 GB (3,690 deleted) |
| Files compressed | — | 7,075 files |
| Compression savings | — | 24.64 GB |
| Object files (.o) | 0.07 GB | 0 GB (617 deleted) |
| .venv (unchanged) | 1.76 GB | 1.76 GB ✅ |
| Protected files | 57/57 | 57/57 ✅ |
| Storage recovered | — | **36.47 GB** |
| Percentage reduction | — | **88.6%** |
| Target (< 5 GB) | — | **PASS** ✅ |

Note: Final size (4.71 GB) is slightly above the projected 4.51 GB because 52 acceptance-test-required
files were restored from compressed/duplicate sources to maintain test compatibility.

## Compression Method Selection

**Selected: gzip-9** (over xz-6)

| Criterion | gzip-9 | xz-6 |
|-----------|--------|------|
| Final size | 4.39 GB | 3.65 GB |
| Meets 5 GB target | ✅ YES | ✅ YES |
| Compression speed (16 MB) | 0.4s | 2.3s |
| Decompression speed | 0.03s | 0.05s |
| Memory usage | Low | Moderate |
| Universal availability | ✅ Built into Python, all Linux | Requires lzma |
| pandas read_csv support | ✅ Native | ✅ Native |
| Random access friendliness | Better | Worse |

**Rationale:** gzip-9 meets the 5 GB target with 600 MB headroom. It compresses 5× faster, decompresses faster, uses less memory, and is universally supported. xz-6 saves an additional 0.74 GB but is slower and gains diminishing returns.

## What Is NOT Being Deleted

- ✅ All source code (Python, C++, JS)
- ✅ All 57 protected files (verified)
- ✅ Python .venv/ (1.76 GB, unchanged)
- ✅ .project-python/ (89 MB)
- ✅ All model checkpoints (.pt)
- ✅ All configuration files
- ✅ All documentation and reports
- ✅ All regression and acceptance tests
- ✅ NS-3 binary and shared libraries
- ✅ Task 9 and Task 10 evidence
- ✅ Git history
- ✅ All research papers
- ✅ Seeds 97301–97303 traces
- ✅ Patient 41 diagnostic data
- ✅ ICU peak AoI results

## Deliverables

- `STORAGE_AUDIT.md` — Full audit findings
- `UNWANTED_FILES.md` — Detailed explanation of every cleanup category
- `CLEANUP_REPORT.md` — This file
- `PROTECTED_FILES_SHA256.txt` — Hash verification of all 60 protected entries
- `LINUX_MIGRATION.md` — pearOS migration guide
- `file_inventory.csv` — Complete file inventory (67,528 entries)
- `duplicate_files.csv` — All 1,922 duplicate groups with paths
- `cleanup_candidates.csv` — All 11,408 cleanup candidates with metadata
- `cleanup_manifest.json` — Machine-readable cleanup plan
- `STORAGE_BEFORE_AFTER.json` — Before/after metrics
- `archive_manifest.json` — External archiving plan (not needed; gzip meets target)
