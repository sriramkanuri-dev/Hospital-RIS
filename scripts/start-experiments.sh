#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
mkdir -p runs
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=4 OMP_NUM_THREADS=4
printf -v experiment_command '%q ' nice -n 8 .venv/bin/python -m wardrl.hospital.experiments "$@"
tmux new-session -d -s hospital-experiments -c "$PWD" "exec $experiment_command >>runs/experiments.log 2>&1"
