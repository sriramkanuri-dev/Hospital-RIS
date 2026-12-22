#!/usr/bin/env bash
# Read-only pre-flight: tests, dataset/campaign validation, dry-run, inference.
# It does not start training, step an environment for training, or write weights.
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
require_python
mkdir -p "$PACKAGE/evidence/verification" "$PACKAGE/evidence/tests"

announce "1/4 package tests"
"$PYTHON" -m pytest "$PACKAGE/tests" -q 2>&1 | tee "$PACKAGE/evidence/tests/preflight-tests.log"

announce "2/4 campaign validation and dry-run"
"$PYTHON" -m mahdrl_training.trainer --dry-run \
  --campaign "$CAMPAIGN" \
  --dry-run-report "$PACKAGE/evidence/verification/dry-run.json" \
  | tee "$PACKAGE/evidence/verification/dry-run.txt"

announce "3/4 inference-only policy check"
REFERENCE="$PROJECT/outputs/guided-experiments-500/curriculum/best.pt"
extra=()
[[ -f "$REFERENCE" ]] && extra=(--checkpoint "$REFERENCE")
"$PYTHON" -m mahdrl_training.inference_check \
  --campaign "$CAMPAIGN" "${extra[@]}" \
  --output "$PACKAGE/evidence/sensitivity/policy-sensitivity.json" \
  | tee "$PACKAGE/evidence/verification/inference-check.txt"

announce "4/4 output directory is empty of weights"
"$PYTHON" - "$RUN_DIR" <<'PY'
import pathlib, sys
run = pathlib.Path(sys.argv[1])
weights = list(run.rglob("*.pt")) if run.exists() else []
metrics = list(run.rglob("metrics.jsonl")) if run.exists() else []
print(f"run directory: {run}")
print(f"checkpoints  : {len(weights)}")
print(f"metrics files: {len(metrics)}")
if weights or metrics:
    raise SystemExit("output directory already contains training output; choose a new directory")
PY

announce "pre-flight complete"
echo "No training was started. Start it with scripts/start-training-10000.sh."
