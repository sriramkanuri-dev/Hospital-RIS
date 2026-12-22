#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
mkdir -p "$ROOT/results/closed-loop-v4"
for seed in 2701 2702 2703; do
  "$SCRIPT_DIR/run_closed_loop.sh" --controller heuristic --seed "$seed" --epochs 3 --epoch-s 2 --interval .25 \
    --output "$ROOT/results/closed-loop-v4/heuristic-seed${seed}.json" \
    --live-telemetry "$ROOT/results/closed-loop-v4/live-seed${seed}.json" \
    > "$ROOT/results/closed-loop-v4/heuristic-seed${seed}.log"
done
PYTHON="$(cd -- "$ROOT/.." && pwd)/.venv/bin/python"
"$PYTHON" "$SCRIPT_DIR/plot_closed_loop.py" "$ROOT" "$ROOT"/results/closed-loop-v4/heuristic-seed*.json
