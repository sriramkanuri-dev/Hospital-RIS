#!/usr/bin/env bash
# Usage: eval_arm.sh OUTDIR ARM SEED DURATION   (ARM: heuristic | fixed-geometry | frozen-best | frozen-latest | <candidate name>)
set -euo pipefail
D=/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/dynamic-20261214
OUT=$1 ARM=$2 SEED=$3 DUR=$4
[[ -f $OUT/$ARM-s$SEED.json ]] && exit 0
export CONFIG=${CONFIG:-$D/config/hospital_v2_dynamic_50j_rxfloor.json} BATTERY_J=50
case $ARM in
  heuristic) exec "$D/tools/run_arm.sh" "$OUT" "$ARM-s$SEED" "$SEED" "$DUR" heuristic priority-adaptive --server-arp-prefill ;;
  fixed-geometry) exec "$D/tools/run_arm.sh" "$OUT" "$ARM-s$SEED" "$SEED" "$DUR" fixed priority-adaptive --server-arp-prefill ;;
  frozen-best) export CHECKPOINT=/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000/icu-110-candidate/best.pt ;;
  frozen-latest) export CHECKPOINT=/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000/icu-110-candidate/latest.pt ;;
  *) export CHECKPOINT=${CHECKPOINT:-$D/training/$ARM/latest.pt} ;;
esac
exec "$D/tools/run_arm.sh" "$OUT" "$ARM-s$SEED" "$SEED" "$DUR" mahdrl priority-adaptive --server-arp-prefill
