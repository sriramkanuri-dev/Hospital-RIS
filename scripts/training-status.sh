#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
if tmux has-session -t '=hospital-training' 2>/dev/null; then
  tmux capture-pane -p -t '=hospital-training:' | tail -n 8
else
  printf '%s\n' 'No hospital training session.'
fi
if [[ -f ${1:-runs/hospital}/metrics.jsonl ]]; then
  tail -n 1 "${1:-runs/hospital}/metrics.jsonl"
fi
