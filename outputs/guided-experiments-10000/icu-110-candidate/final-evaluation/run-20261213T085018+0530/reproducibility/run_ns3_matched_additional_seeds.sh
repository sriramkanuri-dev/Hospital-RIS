#!/usr/bin/env bash
set -euo pipefail
ROOT="$(git -C "$(dirname -- "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
RUN="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
CHECKPOINT="$ROOT/outputs/guided-experiments-10000/icu-110-candidate/best.pt"
for seed in 94732 94733; do
  for controller in mahdrl heuristic; do
    output="$RUN/ns3-validation/reflected-${controller}-seed${seed}-60s.json"
    args=(--config "$ROOT/NS-3 Simulation/config/hospital_v2_selected.json"
      --output "$output" --binary "$ROOT/NS-3 Simulation/build/hospital-ns3"
      --seed "$seed" --duration 60 --interval .05 --control-interval .5
      --channels 3 --propagation reflected --controller "$controller"
      --tpc on --charger on --watchdog-ticks 3)
    if [[ "$controller" == mahdrl ]]; then args+=(--checkpoint "$CHECKPOINT"); fi
    PYTHONPATH="$ROOT/NS-3 Simulation/src:$ROOT" "$ROOT/.venv/bin/python" \
      -m hospital_ns3.persistent_hospital "${args[@]}"
  done
done
