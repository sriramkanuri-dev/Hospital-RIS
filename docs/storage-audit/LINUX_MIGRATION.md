# Linux Migration Guide — pearOS (Arch Linux)

**Target:** Lenovo IdeaPad Slim 5, AMD Ryzen 7, 16 GB RAM, 120 GB Linux partition  
**Date:** 2026-12-22

## 1. Windows-Specific Files

### Python Virtual Environment (.venv/)
- **Size:** 1.76 GB
- **Status:** Windows-specific (Windows Python 3.11.9, Windows .pyd/.dll binaries)
- **Action:** PRESERVE during migration (do not delete until Linux env is confirmed working). The `.venv/` will not function on Linux — a new virtual environment must be created.
- **Dependencies documented:** `requirements.lock.txt` and `requirements.lock.historical-cu124.txt` in `PROJECT/`

### .project-python/
- **Size:** 89 MB
- **Status:** Windows Python installation cache
- **Action:** Can be deleted after Linux environment is set up

### NS-3 Binaries
- **`NS-3 Simulation/build/hospital-ns3`:** Currently a **Linux ELF binary** (built on a previous Linux environment). Will work on pearOS if library dependencies are met.
- **`NS-3 Simulation/build/recovery-library*/lib/libns3.44-wifi-optimized.so`:** Linux shared libraries. Compatible.
- **`NS-3 Simulation/vendor/ns-3.44-src/cmake-cache/`:** Contains `.o` object files from a previous build. Must be rebuilt on pearOS.

### Windows Path References
No hardcoded Windows paths found in source code. The `.venv/bin/python` references in HANDOVER.md use Unix paths (from the previous Linux environment).

## 2. Required Arch Linux Packages

```bash
# Base development
sudo pacman -S base-devel cmake gcc g++ make git

# Python
sudo pacman -S python python-pip python-virtualenv

# NS-3 dependencies
sudo pacman -S boost boost-libs gsl sqlite

# PyTorch/ML dependencies (from requirements.lock.txt)
# Install via pip in venv, not system packages

# Optional: plotting and documentation
sudo pacman -S tk  # for matplotlib Tk backend
```

## 3. Python Environment Recreation

```bash
cd PROJECT/

# Create new virtual environment
python -m venv .venv-linux
source .venv-linux/bin/activate

# Install from lock file
pip install -r requirements.lock.txt

# Verify key packages
python -c "import torch; print(torch.__version__)"
python -c "import wardrl; print('wardrl OK')"
python -c "from wardrl.hospital.sim import HospitalSimulator; print('simulator OK')"
```

**Key dependencies from requirements.lock.txt:**
- PyTorch (with CUDA 12.4 support — verify GPU availability on Ryzen 7 iGPU)
- numpy, scipy, pandas
- matplotlib
- pytest
- cppyy (for ns-3 Python bindings)
- wardrl (local editable install)

## 4. NS-3 Build Instructions

```bash
cd "PROJECT/NS-3 Simulation/vendor/ns-3.44-src"

# Configure
cmake -S . -B cmake-cache -DCMAKE_BUILD_TYPE=Release

# Build
cmake --build cmake-cache -j$(nproc)

# Or rebuild only the hospital binary
cd "PROJECT/NS-3 Simulation"
# Check if existing Linux ELF binary works first:
./build/hospital-ns3 --help

# If library errors, rebuild:
cd vendor/ns-3.44-src
cmake --build cmake-cache --target hospital-ns3
```

## 5. Model Loading

```bash
# Trained model checkpoints are small .pt files (25 MB total)
# They are platform-independent (PyTorch serialized)
python -c "
import torch
m = torch.load('outputs/guided-experiments-10000/icu-110-candidate/best.pt', map_location='cpu')
print('Model loaded:', type(m))
"
```

## 6. Test Execution

```bash
# Full test suite
cd PROJECT/
python -m pytest tests/ acceptance_tests/ -v

# NS-3 specific tests  
python -m pytest tests/test_ns3*.py -v

# Regression tests
python -m pytest acceptance_tests/ -v
```

## 7. Task 10 Continuation

Task 10 (dual-STA transport / redundant ICU uplink) is incomplete.

```bash
# Task 10 working directory
cd PROJECT/outputs/final-research/remaining-issues-resolution/task10-redundant-icu-uplink-20261221/

# Key files:
# - DESIGN.md — architecture for dual-STA transport
# - diagnose_task10.py — diagnostic script
# - diagnosis.json — current failure analysis
# - protected-check.json — hash verification
# - TASK10_REPORT.md — progress report

# The 500 ms ICU peak AoI target has NOT been met.
# Seeds 97301–97303 are the development seeds.
# Arm E is the experimental arm under test.
```

## 8. Compressed Data Access

After storage optimization, JSONL/CSV/JSON files will be gzip-compressed (`.gz` extension appended).

```python
import gzip, json

# Reading a compressed JSONL file
with gzip.open('path/to/file.patients.jsonl.gz', 'rt') as f:
    for line in f:
        record = json.loads(line)

# Reading a compressed CSV file  
import pandas as pd
df = pd.read_csv('path/to/file.csv.gz', compression='gzip')
```

A restoration script will be provided for bulk decompression if needed.

## 9. Storage Budget on pearOS

| Component | Size |
|-----------|------|
| Project (after optimization) | ~4.4 GB |
| New Linux .venv (estimated) | ~2.0 GB |
| OS and packages | ~15 GB |
| Swap | ~8 GB |
| Working space | ~90 GB free |
| **Total used** | **~29 GB of 120 GB** |

## 10. Migration Checklist

- [ ] Copy optimized project to pearOS partition
- [ ] Install Arch packages (Section 2)
- [ ] Create Linux Python venv (Section 3)
- [ ] Verify model loading (Section 5)
- [ ] Run test suite (Section 6)
- [ ] Verify ns-3 binary or rebuild (Section 4)
- [ ] Verify compressed data access (Section 8)
- [ ] Run Task 10 diagnostics
- [ ] Delete Windows .venv/ and .project-python/ after Linux env confirmed
