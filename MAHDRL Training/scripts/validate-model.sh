#!/usr/bin/env bash
# Held-out validation of best.pt on the campaign seeds plus two fresh seeds.
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
require_python
if [[ ! -f "$RUN_DIR/best.pt" ]]; then
  echo "No best.pt in $RUN_DIR yet." >&2
  exit 1
fi
"$PYTHON" -m mahdrl_training.validate --campaign "$CAMPAIGN" \
  --checkpoint "$RUN_DIR/best.pt" --steps 96 \
  --output "$RUN_DIR/validation/final-validation.json"
