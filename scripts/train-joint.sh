#!/usr/bin/env bash
# Joint-control MAHDRL campaign: 500 updates per arm, CPU only.
# The two arms differ only in the joint action head (sampling scale and AP
# association), so the comparison isolates joint control.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
OUT="outputs/final-research/training-joint"
mkdir -p "$OUT"
PY=".venv/bin/python"
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"

run_arm () {
  local name="$1" seed="$2"; shift 2
  echo "[$(date -Is)] starting $name (seed $seed)"
  "$PY" -m wardrl.hospital.train --profile balanced --wards 10 --beds 10 \
    --updates 500 --seed "$seed" --directory "$OUT/$name" \
    --experiment guided --packet-options 3 --adaptive-workload \
    --reuse-channels 4 --min-patient-rate 4200 "$@" > "$OUT/$name.log" 2>&1
  echo "[$(date -Is)] finished $name"
}

run_arm joint-s331 331 --joint-control &
run_arm control-s332 332 &
wait
echo "[$(date -Is)] joint campaign complete"
"$PY" -m wardrl.hospital.notify --key "final-research:joint-training" \
  --message "Joint MAHDRL campaign finished (2 arms x 500 updates)." >/dev/null 2>&1 || true
