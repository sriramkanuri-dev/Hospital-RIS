#!/usr/bin/env bash
# Browser tests of both websites in plain, recorded-replay and live persistent-ns-3 modes.
set -Euo pipefail
TOOLS="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation"; PROJECT="/home/ideapad/Documents/CNNP/PROJECT"
OUT="${OUT:?set OUT to a new directory}"; [[ -e "$OUT" ]] && { echo "OUT exists; refusing" >&2; exit 2; }; mkdir -p "$OUT"
PY="$PROJECT/.venv/bin/python"; export PYTHONPATH="$ROOT/src:$PROJECT"
if ss -ltn | grep -Eq ':(8501|8502)\b'; then echo 'ports 8501/8502 busy; refusing' >&2; exit 2; fi
wait_up(){ for _ in {1..100}; do curl -fsS http://127.0.0.1:8501/ >/dev/null 2>&1 && curl -fsS http://127.0.0.1:8502/ >/dev/null 2>&1 && return 0; sleep .2; done; return 1; }
stop(){ kill -TERM "$1" 2>/dev/null; wait "$1" 2>/dev/null; for _ in {1..50}; do ss -ltn | grep -Eq ':(8501|8502)\b' || return 0; sleep .1; done; }
overall=0
for mode in ${MODES:-plain replay live}; do
  rm -f "$OUT/$mode.sqlite3"
  args=(--config "$ROOT/config/hospital_v2_selected.json" --database "$OUT/$mode.sqlite3")
  expect=""; runner=""
  case $mode in
    replay) args+=(--event-dir "$ROOT/results/website-replay-events"); expect="Recorded ns-3 packet replay";;
    live) LIVE="$OUT/live-persistent-telemetry.json"; rm -f "$LIVE"
          "$PY" -m hospital_ns3.persistent_hospital --seed 9401 --duration 600 --control-interval 1 \
             --output "$OUT/live-persistent-run.json" --live-telemetry "$LIVE" > "$OUT/live-persistent-run.log" 2>&1 &
          runner=$!; for _ in {1..100}; do [[ -s "$LIVE" ]] && break; sleep .2; done
          args+=(--live-telemetry "$LIVE"); expect="Live persistent ns-3 controller";;
  esac
  "$PY" -m hospital_ns3.website_replay "${args[@]}" > "$OUT/$mode-server.log" 2>&1 & server=$!
  if wait_up; then node "$TOOLS/browser_test.mjs" "$OUT" "$mode" "$expect" | tee "$OUT/$mode-summary.json" || overall=1
  else echo "{\"label\":\"$mode\",\"error\":\"server did not start\"}" | tee "$OUT/$mode-summary.json"; overall=1; fi
  stop $server
  [[ -n "$runner" ]] && { wait "$runner"; echo "live persistent runner exit $?" >> "$OUT/live-persistent-run.log"; }
done
exit $overall
