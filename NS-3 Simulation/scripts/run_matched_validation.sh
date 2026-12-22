#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT="$(cd -- "$ROOT/.." && pwd)"
PYTHON="${HOSPITAL_PYTHON:-$PROJECT/.venv/bin/python}"
"$SCRIPT_DIR/build_ns3.sh"
"$SCRIPT_DIR/run.sh" --mode python --duration 8 --interval .25 --seed 1603 --controller fair \
  --output "$ROOT/results/python-matched-seed1603.json" > "$ROOT/results/python-matched-run.log"
"$SCRIPT_DIR/run.sh" --mode ns3 --duration 8 --interval .25 --seed 1603 --propagation reflected \
  --channels 3 --ris-objective minimax --event-dir "$ROOT/results/packet-events" \
  --output "$ROOT/results/ns3-reflected-seed1603.json" \
  > "$ROOT/results/ns3-run.log"
"$SCRIPT_DIR/run.sh" --mode replay --seed 1603 --duration 8 --drain-s .25 --events "$ROOT"/results/packet-events/*seed1603-channel*.csv \
  --event-time-offset-s 1 --output "$ROOT/results/ns3-event-replay-summary.json" \
  > "$ROOT/results/replay-run.log"
"$PYTHON" "$SCRIPT_DIR/plot_results.py" "$ROOT/results/python-matched-seed1603.json" \
  "$ROOT/results/ns3-reflected-seed1603.json" "$ROOT/results/ns3-event-replay-summary.json"
printf 'Matched study output: %s/results\n' "$ROOT"
