#!/usr/bin/env bash
# Persistent-mode performance on an idle machine (run after the six-hour runs finish).
set -Euo pipefail
SM="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"; PKG="$(cd -- "$SM/../.." && pwd)"; PROJECT="$(cd -- "$PKG/.." && pwd)"
PY="$PROJECT/.venv/bin/python"; export PYTHONPATH="$PKG/src:$PROJECT"
OUT="$SM/runs/perf-persistent"; MET="$SM/metrics/perf-persistent"; mkdir -p "$OUT" "$MET"
run(){ label=$1; shift; "$PY" "$SM/tools/measure.py" --label "$label" --out "$MET/$label.json" --samples "$MET/$label-samples.csv" -- "$@" > "$OUT/$label.log" 2>&1; echo "$label exit=$?"; }
run persistent-fixed-120s-tick1 "$PY" -m hospital_ns3.persistent_hospital --seed 9501 --duration 120 --control-interval 1 --output "$OUT/persistent-fixed-120s-tick1.json"
run persistent-fixed-600s-tick10 "$PY" -m hospital_ns3.persistent_hospital --seed 9502 --duration 600 --control-interval 10 --output "$OUT/persistent-fixed-600s-tick10.json"
run persistent-mahdrl-120s-tick1 "$PY" -m hospital_ns3.persistent_hospital --controller mahdrl --checkpoint "$PROJECT/outputs/guided-experiments-500/curriculum/best.pt" --seed 9501 --duration 120 --control-interval 1 --output "$OUT/persistent-mahdrl-120s-tick1.json"
run persistent-fixed-120s-interval50ms "$PY" -m hospital_ns3.persistent_hospital --seed 9503 --duration 120 --interval .05 --control-interval 1 --output "$OUT/persistent-fixed-120s-interval50ms.json"
echo PERF_PERSISTENT_DONE
