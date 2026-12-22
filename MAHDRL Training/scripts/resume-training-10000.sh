#!/usr/bin/env bash
# Resume the campaign from latest.pt after a reboot, crash or manual stop.
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
require_python

if [[ ! -f "$RUN_DIR/latest.pt" ]]; then
  echo "No latest.pt in $RUN_DIR; start the campaign with scripts/start-training-10000.sh." >&2
  exit 1
fi
if tmux has-session -t "=$SESSION" 2>/dev/null; then
  echo "Session $SESSION is already running." >&2
  exit 1
fi
exec "$(dirname -- "${BASH_SOURCE[0]}")/start-training-10000.sh"
