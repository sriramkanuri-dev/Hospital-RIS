#!/usr/bin/env bash
# Stabilised joint-control MAHDRL campaign: 500 updates per arm, CPU only.
#
# The first v4 campaign collapsed between the validation-selected and the
# update-500 checkpoint. This campaign changes only optimisation stability:
# lower learning rate, larger entropy bonus, rollout target normalisation and a
# tighter gradient clip. The action space and workload are identical, so the
# comparison against the architecture-v3 arm isolates stability, and both arms
# are still compared against the preserved curriculum checkpoint and the
# heuristic 381 ms deployment.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
OUT="outputs/final-research/training-stabilized"
mkdir -p "$OUT"
PY=".venv/bin/python"
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"

run_arm () {
  local name="$1" seed="$2"; shift 2
  echo "[$(date -Is)] starting $name (seed $seed)"
  "$PY" -m wardrl.hospital.train --profile balanced --wards 10 --beds 10 \
    --updates 500 --seed "$seed" --directory "$OUT/$name" \
    --experiment guided --packet-options 3 --adaptive-workload \
    --reuse-channels 4 --min-patient-rate 4200 \
    --learning-rate 1e-4 --entropy-coef .01 --reward-norm --max-grad-norm .5 \
    "$@" > "$OUT/$name.log" 2>&1
  echo "[$(date -Is)] finished $name"
}

run_arm joint-s341 341 --joint-control &
run_arm control-s342 342 &
wait
echo "[$(date -Is)] stabilised campaign complete"
"$PY" -m wardrl.hospital.notify --key "final-research:stabilized-training" \
  --message "Stabilised MAHDRL campaign finished (2 arms x 500 updates)." >/dev/null 2>&1 || true
