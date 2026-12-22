#!/usr/bin/env bash
# Start every candidate in its own detached tmux session (dyn-<name>) plus one ntfy watcher.
# Usage: start_candidates.sh [--dry-run]
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/candidates.sh"
cd "$ROOT"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6 MKL_NUM_THREADS=6
for name in "${NAMES[@]}"; do
  read -r -a extra <<< "${ARGS[$name]}"
  cmd=(.venv/bin/python -m wardrl.hospital.train "${COMMON[@]}" "${extra[@]}" --directory "$D/training/$name")
  if [[ ${1:-} == --dry-run ]]; then "${cmd[@]}" --dry-run; continue; fi
  tmux has-session -t "=dyn-$name" 2>/dev/null && { echo "dyn-$name already running" >&2; continue; }
  printf -v line '%q ' "${cmd[@]}"
  tmux new-session -d -s "dyn-$name" -c "$ROOT" "exec $line >> $(printf %q "$D/training/$name.log") 2>&1"
done
[[ ${1:-} == --dry-run ]] && exit 0
tmux has-session -t =dyn-watch 2>/dev/null || \
  tmux new-session -d -s dyn-watch -c "$ROOT" "exec .venv/bin/python $(printf %q "$D/tools/candidate_watch.py")"
