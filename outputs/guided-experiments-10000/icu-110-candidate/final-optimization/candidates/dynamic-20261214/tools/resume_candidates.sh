#!/usr/bin/env bash
# Resume every stopped candidate from its newest readable checkpoint (latest.pt / update-*.pt).
set -euo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/candidates.sh"
cd "$ROOT"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6 MKL_NUM_THREADS=6
for name in "${NAMES[@]}"; do
  tmux has-session -t "=dyn-$name" 2>/dev/null && continue
  read -r -a extra <<< "${ARGS[$name]}"
  # Resume restores the recorded configuration; drop the warm-start source (mutually exclusive).
  filtered=(); skip=0
  for a in "${extra[@]}"; do
    if ((skip)); then skip=0; continue; fi
    [[ $a == --warm-start-checkpoint ]] && { skip=1; continue; }
    filtered+=("$a")
  done
  cmd=(.venv/bin/python -m wardrl.hospital.train "${COMMON[@]}" "${filtered[@]}" --resume --directory "$D/training/$name")
  printf -v line '%q ' "${cmd[@]}"
  tmux new-session -d -s "dyn-$name" -c "$ROOT" "exec $line >> $(printf %q "$D/training/$name.log") 2>&1"
done
tmux has-session -t =dyn-watch 2>/dev/null || \
  tmux new-session -d -s dyn-watch -c "$ROOT" "exec .venv/bin/python $(printf %q "$D/tools/candidate_watch.py")"
