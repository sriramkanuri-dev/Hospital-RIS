#!/usr/bin/env bash
# Usage: eval_arm.sh OUTDIR ARM SEED DURATION
# ARM: heuristic | fixed-geometry | frozen-best | prev-selected-parity | <candidate name in this campaign>
# Persistent ns-3 runs use the scenario config of dynamic-20261214 (ns-3 measures handovers itself;
# handover_interruption_s only affects the Python training model).
set -euo pipefail
P=/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates
D=$P/dynamic-20261214 N=$P/dynamic-20261215
OUT=$1 ARM=$2 SEED=$3 DUR=$4
[[ -f $OUT/$ARM-s$SEED.json ]] && exit 0
export CONFIG=${CONFIG:-$D/config/hospital_v2_dynamic_50j_rxfloor.json} BATTERY_J=50
case $ARM in
  heuristic) exec "$D/tools/run_arm.sh" "$OUT" "$ARM-s$SEED" "$SEED" "$DUR" heuristic priority-adaptive --server-arp-prefill ;;
  fixed-geometry) exec "$D/tools/run_arm.sh" "$OUT" "$ARM-s$SEED" "$SEED" "$DUR" fixed priority-adaptive --server-arp-prefill ;;
  frozen-best) export CHECKPOINT=/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000/icu-110-candidate/best.pt
     exec "$D/tools/run_arm.sh" "$OUT" "$ARM-s$SEED" "$SEED" "$DUR" mahdrl priority-adaptive --server-arp-prefill ;;
  prev-selected-parity) export CHECKPOINT=$D/training/fresh-lr3e-4-ent01/latest.pt ;;
  *) export CHECKPOINT=${CHECKPOINT:-$N/training/$ARM/latest.pt} ;;
esac
exec "$D/tools/run_arm.sh" "$OUT" "$ARM-s$SEED" "$SEED" "$DUR" mahdrl priority-adaptive --server-arp-prefill --mahdrl-association parity
