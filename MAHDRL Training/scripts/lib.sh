#!/usr/bin/env bash
# Shared environment for every script in this package.
set -Eeuo pipefail

PACKAGE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT="${HOSPITAL_PROJECT:-/home/ideapad/Documents/CNNP/PROJECT}"
PYTHON="${HOSPITAL_PYTHON:-$PROJECT/.venv/bin/python}"
CAMPAIGN="${MAHDRL_CAMPAIGN:-$PACKAGE/configs/training-10000.json}"
export HOSPITAL_PROJECT="$PROJECT"
export PYTHONPATH="$PACKAGE/src:$PROJECT${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONUNBUFFERED=1
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-6}"
export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-1}"
export MKL_NUM_THREADS="${MKL_NUM_THREADS:-1}"
export MKL_INTERFACE_LAYER="${MKL_INTERFACE_LAYER:-}"
SESSION="${MAHDRL_SESSION:-mahdrl-10000}"

run_directory() {
  "$PYTHON" - "$CAMPAIGN" <<'PY'
import json, pathlib, sys
raw = json.loads(pathlib.Path(sys.argv[1]).read_text())
print(raw.get("output_directory", ""))
PY
}

RUN_DIR="$(run_directory)"
if [[ -z "$RUN_DIR" ]]; then
  echo "campaign file has no output_directory: $CAMPAIGN" >&2
  exit 2
fi

require_python() {
  if [[ ! -x "$PYTHON" ]]; then
    echo "Python interpreter not found: $PYTHON" >&2
    echo "Set HOSPITAL_PYTHON to a Python 3.11 environment with torch, numpy, matplotlib, python-docx." >&2
    exit 2
  fi
}

announce() {
  printf '\n== %s ==\n' "$*"
}
