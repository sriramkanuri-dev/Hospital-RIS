#!/usr/bin/env bash
set -euo pipefail
ROOT=/home/ideapad/Documents/CNNP/PROJECT
RUN="$ROOT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261219T2141+0530"
D="$ROOT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/dynamic-20261214"
OUT="$RUN/parity-audit/control-interval-50ms"
mkdir -p "$OUT"
if [[ -s "$OUT/heuristic-s98834.json" || -s "$OUT/frozen-best-s98834.json" ]]; then
  echo "Refusing to overwrite existing cadence probe; choose a new OUT directory for a repeat." >&2; exit 2
fi
"$ROOT/.venv/bin/python" -m wardrl.hospital.notify --message 'Short controller-cadence parity diagnostic started; frozen model, no training.' --key cadence50-start >/dev/null
for arm in heuristic frozen-best; do
  if [[ "$arm" == frozen-best ]]; then
    env CONFIG="$D/config/hospital_v2_dynamic_50j_rxfloor.json" BATTERY_J=50 CHARGER=off CHECKPOINT="$ROOT/outputs/guided-experiments-10000/icu-110-candidate/best.pt" \
      "$RUN/reproducibility/run_arm_50ms.sh" "$OUT" "$arm-s98834" 98834 10 mahdrl priority-adaptive --server-arp-prefill
  else
    env CONFIG="$D/config/hospital_v2_dynamic_50j_rxfloor.json" BATTERY_J=50 CHARGER=off \
      "$RUN/reproducibility/run_arm_50ms.sh" "$OUT" "$arm-s98834" 98834 10 heuristic priority-adaptive --server-arp-prefill
  fi
done
"$ROOT/.venv/bin/python" - <<'PY'
import json
from pathlib import Path
root=Path('/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261219T2141+0530/parity-audit/control-interval-50ms')
for p in sorted(root.glob('*.json')):
 if p.name.endswith('-live.json'): continue
 d=json.loads(p.read_text())
 print(p.name, json.dumps({k:d.get(k) for k in ('generated_packets','received_packets','pdr','hospital_weighted_aoi_s','icu_mean_aoi_s','duration_s','control_interval_s','decision_count')},sort_keys=True))
PY
"$ROOT/.venv/bin/python" -m wardrl.hospital.notify --message 'Short 50 ms control-interval diagnostic completed; raw run files retained.' --key cadence50-complete >/dev/null
