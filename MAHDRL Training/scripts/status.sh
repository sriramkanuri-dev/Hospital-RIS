#!/usr/bin/env bash
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
require_python
"$PYTHON" -m mahdrl_training.status --directory "$RUN_DIR" "$@"
if tmux has-session -t "=$SESSION" 2>/dev/null; then
  echo "tmux       : attached session $SESSION"
else
  echo "tmux       : no session $SESSION"
fi
