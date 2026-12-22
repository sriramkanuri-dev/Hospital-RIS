#!/usr/bin/env bash
# Sequential, resumable final training campaign. Safe to run inside tmux.
# Each arm keeps its own directory and resumes from its latest checkpoint.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

ROOT="outputs/final-research/training"
mkdir -p "$ROOT" outputs/final-research/checkpoints
UPDATES="${UPDATES:-500}"
REUSE="${REUSE:-1}"
MINRATE="${MINRATE:-4200}"
THREADS="${THREADS:-6}"

export OMP_NUM_THREADS="$THREADS"
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1
export PYTHONUNBUFFERED=1

notify() {
  .venv/bin/python -m wardrl.hospital.notify --key "$1" --message "$2" >/dev/null 2>&1 || true
}

log() { echo "[$(date -Is)] $*"; }

notify "final-training:start" "Final MAHDRL training started: ${UPDATES} updates, reuse ${REUSE}."

run_arm() {
  local name="$1" experiment="$2" seed="$3" packets="$4"
  local dir="$ROOT/$name"
  log "Arm $name (experiment=$experiment seed=$seed packets=$packets)"
  notify "final-training:$name:start" "Training arm $name started."
  .venv/bin/python -m wardrl.hospital.train \
      --profile balanced --wards 10 --beds 10 --seed "$seed" --updates "$UPDATES" \
      --retain 3 --directory "$dir" --experiment "$experiment" \
      --reuse-channels "$REUSE" --min-patient-rate "$MINRATE" --packet-options "$packets" \
      >>"$ROOT/$name.log" 2>&1
  cp -f "$dir/best.pt" "outputs/final-research/checkpoints/$name-best.pt"
  local metrics
  metrics=$(.venv/bin/python - "$dir/metrics.jsonl" <<'PY'
import json, sys
rows = [json.loads(line) for line in open(sys.argv[1]) if line.strip()]
last = rows[-1]
best = min(rows, key=lambda r: r.get("evaluation_aoi_s", 1e9))
print(f"final AoI {last['weighted_aoi_s']:.4f}s PDR {100*last['pdr']:.2f}% "
      f"viol {100*last['deadline_violations']:.3f}%; best val AoI {best['evaluation_aoi_s']:.4f}s")
PY
)
  log "Arm $name done: $metrics"
  notify "final-training:$name:done" "Training arm $name completed. $metrics"
}

ARMS_LIST=(${ARMS:-guided-s321:guided:321:3 guided-s322:guided:322:3 control-s323:control:323:3})
for spec in "${ARMS_LIST[@]}"; do
  IFS=: read -r name experiment seed packets <<<"$spec"
  run_arm "$name" "$experiment" "$seed" "$packets"
done

log "All arms complete"
notify "final-training:done" "All final training arms completed at ${UPDATES} updates."
touch "$ROOT/COMPLETE"
