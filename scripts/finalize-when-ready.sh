#!/usr/bin/env bash
# Wait for the training campaign to finish, then run the matched evaluation and
# regenerate every data-derived artifact. Safe to start before training ends.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
export OMP_NUM_THREADS=3 OPENBLAS_NUM_THREADS=1 PYTHONUNBUFFERED=1
PY=".venv/bin/python"
OUT="outputs/final-research"

deadline=$(( $(date +%s) + 6 * 3600 ))
while [ ! -f "$OUT/training/COMPLETE" ]; do
  if [ "$(date +%s)" -gt "$deadline" ]; then
    echo "training did not complete within six hours" >&2
    exit 1
  fi
  sleep 30
done

echo "[$(date -Is)] training complete; running held-out evaluation"
$PY -m wardrl.hospital.final_evaluation
echo "[$(date -Is)] evaluation complete; sampling and placement studies"
$PY -m wardrl.hospital.sampling_analysis
$PY -m wardrl.hospital.placement_analysis
$PY -m wardrl.hospital.tail_analysis
$PY -m wardrl.hospital.sensor_analysis
if [ -f "$OUT/training-joint/joint-s331/best.pt" ]; then
  $PY scripts/evaluate_joint.py
fi
echo "[$(date -Is)] rebuilding figures and tables"
$PY scripts/final_figures.py
$PY scripts/build_final_report.py
$PY scripts/fill_report_sections.py
$PY scripts/build_word_report.py
$PY scripts/build_deployment_config.py
$PY -m wardrl.hospital.notify --key "final-research:evaluation" \
    --message "Held-out evaluation and figures are ready." >/dev/null 2>&1 || true
echo "[$(date -Is)] done"
