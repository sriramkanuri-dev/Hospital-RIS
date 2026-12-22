#!/usr/bin/env bash
# Usage: run_arm.sh OUTDIR NAME SEED DURATION CONTROLLER PROFILE [extra persistent_hospital args...]
set -euo pipefail
cd /home/ideapad/Documents/CNNP/PROJECT
OUT=$1 NAME=$2 SEED=$3 DUR=$4 CTRL=$5 PROF=$6; shift 6
CK=()
[[ $CTRL == mahdrl ]] && CK=(--checkpoint "${CHECKPOINT:-outputs/guided-experiments-10000/icu-110-candidate/best.pt}")
mkdir -p "$OUT"
PYTHONPATH="NS-3 Simulation/src" .venv/bin/python -m hospital_ns3.persistent_hospital \
  --config "${CONFIG:-configs/hospital_v2_selected.json}" --output "$OUT/$NAME.json" \
  --binary "NS-3 Simulation/build/hospital-ns3" --seed "$SEED" --duration "$DUR" --interval .05 \
  --sampling-profile "$PROF" --control-interval .05 --channels 3 --propagation reflected \
  --controller "$CTRL" "${CK[@]}" --tpc on --charger "${CHARGER:-off}" --initial-battery-j "${BATTERY_J:-32}" --watchdog-ticks 3 \
  --live-telemetry-every-ticks 20 "$@" > "$OUT/$NAME.log" 2>&1
