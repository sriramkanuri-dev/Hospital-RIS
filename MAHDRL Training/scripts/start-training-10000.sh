#!/usr/bin/env bash
# Start the 10,000-episode run detached in tmux, resuming automatically.
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
require_python

if ! command -v tmux >/dev/null 2>&1; then
  echo "tmux is required for detached training." >&2
  exit 2
fi
if tmux has-session -t "=$SESSION" 2>/dev/null; then
  echo "Session $SESSION already exists. Use scripts/status.sh or scripts/stop-training-10000.sh." >&2
  exit 1
fi
if [[ -f "$RUN_DIR/.training.lock" ]] && command -v fuser >/dev/null 2>&1 && fuser "$RUN_DIR/.training.lock" >/dev/null 2>&1; then
  echo "Another process holds $RUN_DIR/.training.lock. Stop it before starting." >&2
  exit 1
fi

mkdir -p "$RUN_DIR/logs" "$RUN_DIR/checkpoints" "$RUN_DIR/validation"
rm -f "$RUN_DIR/STOP"

extra=(--campaign "$CAMPAIGN")
if [[ -f "$RUN_DIR/latest.pt" || -f "$RUN_DIR/best.pt" ]]; then
  extra+=(--resume)
  echo "Existing checkpoint found: resuming automatically."
fi

printf -v command '%q ' "$PYTHON" -u -m mahdrl_training.trainer "${extra[@]}"
tmux new-session -d -s "$SESSION" -c "$PACKAGE" \
  "exec $command >>'$RUN_DIR/logs/trainer.log' 2>&1"

echo "Started session $SESSION."
echo "  attach : tmux attach -t $SESSION"
echo "  status : $PACKAGE/scripts/status.sh"
echo "  log    : $RUN_DIR/logs/trainer.log"
echo "  output : $RUN_DIR"
