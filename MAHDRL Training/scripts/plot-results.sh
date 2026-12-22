#!/usr/bin/env bash
# Figures for a real (possibly partial) run.
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
require_python
export RUN_DIR
mkdir -p "$RUN_DIR/graphs"
"$PYTHON" - <<'PY'
import os
from pathlib import Path
from mahdrl_training.plots import run_figures
run = Path(os.environ["RUN_DIR"])
made = run_figures(run / "metrics.jsonl", run / "graphs", run / "validation" / "validation.jsonl")
for path in made:
    print(path)
PY
