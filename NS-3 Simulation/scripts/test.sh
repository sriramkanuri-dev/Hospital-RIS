#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT="$(cd -- "$ROOT/.." && pwd)"
PYTHON="${HOSPITAL_PYTHON:-$PROJECT/.venv/bin/python}"
export PYTHONPATH="$ROOT/src:$PROJECT${PYTHONPATH:+:$PYTHONPATH}"
# INTEGRATION_LOG lets a smoke run keep the recorded integration-tests.log intact.
"$PYTHON" -m pytest -q "$ROOT/tests" | tee "${INTEGRATION_LOG:-$ROOT/results/integration-tests.log}"
"$PYTHON" "$ROOT/scripts/plot_results.py" "$ROOT/results/python-matched-seed1603.json" \
  "$ROOT/results/ns3-reflected-seed1603.json" "$ROOT/results/ns3-event-replay-summary.json"
if compgen -G "$ROOT/results/closed-loop-v4/heuristic-seed*.json" >/dev/null; then
  "$PYTHON" "$ROOT/scripts/plot_closed_loop.py" "$ROOT" "$ROOT"/results/closed-loop-v4/heuristic-seed*.json
fi
