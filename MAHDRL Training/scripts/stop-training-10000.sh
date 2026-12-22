#!/usr/bin/env bash
# Graceful stop: finish the current episode, write the checkpoint, report status.
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
require_python

mkdir -p "$RUN_DIR"
touch "$RUN_DIR/STOP"
if tmux has-session -t "=$SESSION" 2>/dev/null; then
  tmux send-keys -t "=$SESSION" C-c
  echo "SIGINT sent to $SESSION; waiting for the episode boundary (up to 10 minutes)."
  for _ in $(seq 1 300); do
    state=$("$PYTHON" -c 'import json, pathlib, sys; p = pathlib.Path(sys.argv[1]); print(json.loads(p.read_text()).get("state", "") if p.exists() else "")' "$RUN_DIR/STATUS.json" 2>/dev/null || true)
    case "$state" in
      stopped_signal|stopped_request|complete|failed)
        echo "Trainer state: $state"
        exit 0
        ;;
    esac
    sleep 2
  done
  echo "Trainer did not stop within 10 minutes; leaving it running so the checkpoint is not lost." >&2
  exit 1
fi
echo "No tmux session $SESSION. If a trainer is still running, it will stop at the next episode boundary."
