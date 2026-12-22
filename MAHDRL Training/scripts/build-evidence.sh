#!/usr/bin/env bash
# Build every evidence artifact used by the three reports.
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
require_python

announce "audit register"
"$PYTHON" -m mahdrl_training.audit --output "$PACKAGE/evidence/audit"

announce "evidence recovery audit"
"$PYTHON" -m mahdrl_training.recovery_audit --output "$PACKAGE/evidence/recovery"

announce "policy sensitivity (inference only)"
mkdir -p "$PACKAGE/evidence/sensitivity"
REFERENCE="$PROJECT/outputs/guided-experiments-500/curriculum/best.pt"
if [[ -f "$REFERENCE" ]]; then
  "$PYTHON" -m mahdrl_training.inference_check --checkpoint "$REFERENCE" \
    --output "$PACKAGE/evidence/sensitivity/policy-sensitivity.json"
else
  "$PYTHON" -m mahdrl_training.inference_check \
    --output "$PACKAGE/evidence/sensitivity/policy-sensitivity.json"
fi

announce "figures (300 dpi)"
"$PYTHON" -m mahdrl_training.plots \
  --run-metrics "$PROJECT/outputs/guided-experiments-500/curriculum/metrics.jsonl" \
  --findings "$PACKAGE/evidence/audit/findings.json" \
  --sensitivity "$PACKAGE/evidence/sensitivity/policy-sensitivity.json" \
  --recovery "$PACKAGE/evidence/recovery/recovery-audit.json" \
  --output "$PACKAGE/graphs"

echo
echo "Evidence rebuilt under $PACKAGE/evidence and $PACKAGE/graphs"
