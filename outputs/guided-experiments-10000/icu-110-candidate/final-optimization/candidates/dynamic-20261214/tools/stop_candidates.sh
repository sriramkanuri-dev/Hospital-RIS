#!/usr/bin/env bash
# Graceful stop: SIGTERM lets each trainer finish its current bounded update and checkpoint.
set -uo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/candidates.sh"
for name in "${NAMES[@]}"; do
  pid=$(tmux display-message -p -t "=dyn-$name:" '#{pane_pid}' 2>/dev/null) && kill -TERM "$pid" && echo "stopping dyn-$name ($pid)"
done
