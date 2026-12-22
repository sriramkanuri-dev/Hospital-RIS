#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4
if tmux has-session -t '=hospital-training' 2>/dev/null; then
  printf '%s\n' 'Hospital training is already running.' >&2
  exit 1
fi
host_runner=(.venv/bin/python -m wardrl.hospital.train "$@")
printf -v host_command '%q ' "${host_runner[@]}"
tmux new-session -d -s hospital-training -c "$PWD" "exec $host_command"
if [[ -s runs/notifications/subscription.txt ]]; then
  directory=runs/hospital
  target=""
  while (( $# )); do
    case "$1" in
      --directory) directory=$2; shift ;;
      --directory=*) directory=${1#*=} ;;
      --updates) target=$2; shift ;;
      --updates=*) target=${1#*=} ;;
    esac
    shift
  done
  read -r previous recovered_target < <(.venv/bin/python -c 'import pathlib,json,sys
p=pathlib.Path(sys.argv[1])/"metrics.jsonl"
last=json.loads(p.read_text().splitlines()[-1]) if p.exists() and p.stat().st_size else {}
print(last.get("update",0),last.get("total_updates",100))' "$directory")
  printf -v notify_command '%q ' .venv/bin/python -m wardrl.hospital.notify --watch "$directory" --start "$previous" --target "${target:-$recovered_target}"
  tmux new-session -d -c "$PWD" "exec $notify_command"
fi
