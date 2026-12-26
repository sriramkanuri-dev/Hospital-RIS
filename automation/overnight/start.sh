#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if command -v tmux >/dev/null && ! tmux has-session -t mahdrl-overnight 2>/dev/null; then
  tmux new-session -d -s mahdrl-overnight "bash '$PWD/resume.sh'"
  echo "started tmux session mahdrl-overnight"
elif command -v tmux >/dev/null; then echo "tmux session already exists"
else
  nohup bash ./resume.sh >> runner-console.log 2>&1 < /dev/null &
  echo "started detached runner pid $!"
fi
