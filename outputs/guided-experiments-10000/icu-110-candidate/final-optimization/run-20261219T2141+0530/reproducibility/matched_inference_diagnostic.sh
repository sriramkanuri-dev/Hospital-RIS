#!/usr/bin/env bash
set -Eeuo pipefail
ROOT=/home/ideapad/Documents/CNNP/PROJECT
RUN="$ROOT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261219T2141+0530"
D="$ROOT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/dynamic-20261214"
OUT="$RUN/controller-comparisons"
CONFIG="$D/config/hospital_v2_dynamic_50j_rxfloor.json"
BEST="$ROOT/outputs/guided-experiments-10000/icu-110-candidate/best.pt"
mkdir -p "$OUT"
LOCK="$RUN/reproducibility/inference-diagnostic.lock"
if ! mkdir "$LOCK" 2>/dev/null; then
  echo "campaign already running" >&2; exit 2
fi
cleanup(){ rmdir "$LOCK" 2>/dev/null || true; }
trap cleanup EXIT INT TERM
"$ROOT/.venv/bin/python" -m wardrl.hospital.notify --message 'Parity-corrected matched 110-bed diagnostic started (development seeds 98831-98833; frozen best vs heuristic; no training).' --key paritydiag-start >/dev/null
for seed in 98831 98832 98833; do
  for arm in heuristic frozen-best; do
    name="$arm-s$seed"
    if [[ -s "$OUT/$name.json" ]]; then
      echo "resume: preserving existing $name.json"
      continue
    fi
    if [[ "$arm" == frozen-best ]]; then
      env CONFIG="$CONFIG" BATTERY_J=50 CHARGER=off CHECKPOINT="$BEST" \
        "$D/tools/run_arm.sh" "$OUT" "$name" "$seed" 60 mahdrl priority-adaptive \
        --server-arp-prefill --event-trace
    else
      env CONFIG="$CONFIG" BATTERY_J=50 CHARGER=off \
        "$D/tools/run_arm.sh" "$OUT" "$name" "$seed" 60 heuristic priority-adaptive \
        --server-arp-prefill --event-trace
    fi
    "$ROOT/.venv/bin/python" -m wardrl.hospital.notify --message "Parity diagnostic completed $name; see per-run JSON, deadline JSON and packet traces." --key "paritydiag-$name" >/dev/null
  done
done
"$ROOT/.venv/bin/python" "$RUN/reproducibility/summarize_inference_diagnostic.py"
"$ROOT/.venv/bin/python" -m wardrl.hospital.notify --message 'Parity-corrected matched 110-bed diagnostic completed for seeds 98831-98833; summary and raw evidence are in the 2026-12-19T2141 run directory.' --key paritydiag-complete >/dev/null
