#!/usr/bin/env bash
# Matched controller comparison on the persistent, concurrent ns-3 hospital.
# Same seeds, duration, tick, TPC rule and energy settings for every controller.
set -Eeuo pipefail
PROJECT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../../.." && pwd)"
cd "$PROJECT"
OUT="NS-3 Simulation/results/claude-final-smoke-tests/runs/${COMPARISON_DIR:-controller-comparison}"
mkdir -p "$OUT"
export PYTHONPATH="NS-3 Simulation/src:$PROJECT"
CK=outputs/guided-experiments-500/curriculum/best.pt
for seed in ${SEEDS:-9201 9202 9203 9204 9205 9206}; do
  for controller in fixed heuristic mahdrl; do
    extra=(); [[ $controller == mahdrl ]] && extra=(--checkpoint "$CK")
    .venv/bin/python -m hospital_ns3.persistent_hospital --controller $controller --seed $seed \
      --duration ${DURATION:-120} --control-interval ${TICK:-1} --watchdog-ticks ${WATCHDOG:-0} "${extra[@]}" \
      --output "$OUT/$controller-seed$seed.json" > "$OUT/$controller-seed$seed.log" 2>&1
  done
done
