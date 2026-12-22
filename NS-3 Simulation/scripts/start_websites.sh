#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT="$(cd -- "$ROOT/.." && pwd)"
PYTHON="${HOSPITAL_PYTHON:-$PROJECT/.venv/bin/python}"
mkdir -p "$ROOT/results"
PIDFILE="$ROOT/results/websites.pid"
if [[ -f "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then echo "Website process already running: $(cat "$PIDFILE")"; exit 0; fi
export PYTHONPATH="$ROOT/src:$PROJECT${PYTHONPATH:+:$PYTHONPATH}"
ARGS=(--config "$ROOT/config/hospital_v2_selected.json" --database "$ROOT/results/website.sqlite3")
if [[ -n "${NS3_EVENT_DIR:-}" ]]; then ARGS+=(--event-dir "$NS3_EVENT_DIR"); fi
if [[ -n "${NS3_LIVE_TELEMETRY:-}" ]]; then ARGS+=(--live-telemetry "$NS3_LIVE_TELEMETRY"); fi
nohup "$PYTHON" -m hospital_ns3.website_replay "${ARGS[@]}" \
  >"$ROOT/results/websites.log" 2>&1 &
echo $! > "$PIDFILE"
echo "Started on http://localhost:8501 and http://localhost:8502 (PID $(cat "$PIDFILE"))"
