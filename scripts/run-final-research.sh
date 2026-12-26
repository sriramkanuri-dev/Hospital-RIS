#!/usr/bin/env bash
# One-command reproduction of the final study. Everything runs locally, on CPU.
#
#   scripts/run-final-research.sh            # full pipeline (training resumes)
#   scripts/run-final-research.sh --quick    # skip training and use short runs
#   scripts/run-final-research.sh --after-training
#
# Any stage can be re-run safely: ablation and evaluation reuse completed runs,
# training resumes from latest.pt, and the report is regenerated from JSON.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

THREADS="${THREADS:-6}"
export OMP_NUM_THREADS="$THREADS"
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
export PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONUNBUFFERED=1
PY=".venv/bin/python"
OUT="outputs/final-research"
QUICK=0
SKIP_TRAINING=0
for argument in "$@"; do
  case "$argument" in
    --quick) QUICK=1; SKIP_TRAINING=1 ;;
    --after-training) SKIP_TRAINING=1 ;;
    --train) SKIP_TRAINING=0 ;;
    *) echo "unknown option $argument" >&2; exit 2 ;;
  esac
done

notify() {
  $PY -m wardrl.hospital.notify --key "$1" --message "$2" >/dev/null 2>&1 || true
}

stage() { echo; echo "==== $* $(date -Is) ===="; }

mkdir -p "$OUT"

stage "1/7 test suite"
$PY -m pytest -p no:warnings -q

stage "2/7 energy link budget and harvesting balance"
$PY -m wardrl.hospital.energy_analysis --output "$OUT/energy-analysis"

stage "3/7 rectenna calibration verification"
$PY -m wardrl.hospital.rectenna_validation --output "$OUT/rectenna"

stage "4/7 factor ablations and channel evidence"
if [ "$QUICK" = "1" ]; then
  $PY -m wardrl.hospital.ablation --steps 60 --seeds 911
  $PY scripts/channel_evidence.py --steps 60 --seeds 801
else
  $PY -m wardrl.hospital.ablation
  $PY scripts/channel_evidence.py
fi

stage "5/7 training campaign"
if [ "$SKIP_TRAINING" = "1" ]; then
  echo "skipped (pass --train to include it)"
else
  scripts/run-final-training.sh
fi

stage "6/7 matched evaluation"
if [ "$QUICK" = "1" ]; then
  $PY -m wardrl.hospital.final_evaluation --steps 80 --seeds 801 --scenario-seeds 801 \
      --scenario-steps 40 --trace-steps 60
else
  $PY -m wardrl.hospital.final_evaluation
fi

stage "7/9 sampling workload, charger placement and tail study"
if [ "$QUICK" = "1" ]; then
  $PY -m wardrl.hospital.sampling_analysis --steps 40 --dev-seeds 701 --heldout-seeds 801
else
  $PY -m wardrl.hospital.sampling_analysis
fi
$PY -m wardrl.hospital.placement_analysis
$PY -m wardrl.hospital.tail_analysis
$PY -m wardrl.hospital.sensor_analysis

stage "8/9 joint-control evaluation"
if [ -f "$OUT/training-joint/joint-s331/best.pt" ]; then
  $PY scripts/evaluate_joint.py
else
  echo "joint-control checkpoints not present; run scripts/train-joint.sh first"
fi

stage "9/9 figures, tables and reports"
$PY scripts/final_figures.py
$PY scripts/build_final_report.py
$PY scripts/fill_report_sections.py
$PY scripts/build_word_report.py
$PY scripts/build_deployment_config.py
$PY scripts/build_manifest.py

notify "final-research:done" "Final study pipeline completed at $(date -Is)."
echo
echo "Outputs: $OUT"
ls -1 "$OUT"
