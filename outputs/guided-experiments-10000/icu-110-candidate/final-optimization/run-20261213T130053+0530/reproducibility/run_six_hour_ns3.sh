#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel)"
cd -- "$PROJECT_ROOT"
ROOT="outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T130053+0530"
PYTHONPATH='NS-3 Simulation/src:.' OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6 \
  .venv/bin/python -m hospital_ns3.persistent_hospital \
  --config configs/hospital_v2_selected.json \
  --output "$ROOT/ns3-validation/mahdrl-six-hour-outage-seed95101.json" \
  --binary 'NS-3 Simulation/build/hospital-ns3' --seed 95101 \
  --duration 21600 --interval 0.05 --control-interval 0.5 --channels 3 \
  --propagation reflected --controller mahdrl \
  --checkpoint outputs/guided-experiments-10000/icu-110-candidate/best.pt \
  --tpc on --charger off --initial-battery-j 32 --watchdog-ticks 3 \
  --patient-trace /dev/null \
  --live-telemetry "$ROOT/ns3-validation/six-hour-live.json" \
  --live-telemetry-every-ticks 120
