#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT="$(cd -- "$ROOT/.." && pwd)"
PYTHON="${HOSPITAL_PYTHON:-$PROJECT/.venv/bin/python}"
if command -v ss >/dev/null && ss -ltn | grep -Eq ':(8501|8502)\b'; then echo 'Refusing to disturb an existing service on 8501/8502.' >&2; exit 2; fi
export PYTHONPATH="$ROOT/src:$PROJECT${PYTHONPATH:+:$PYTHONPATH}"
# SMOKE_DIR keeps new smoke evidence apart from the recorded results/ files.
SMOKE_DIR="${SMOKE_DIR:-$ROOT/results}"
mkdir -p "$SMOKE_DIR"
DB="$SMOKE_DIR/website-smoke.sqlite3"
LOG="$SMOKE_DIR/website-smoke.log"
"$PYTHON" -m hospital_ns3.website_replay --config "$ROOT/config/hospital_v2_selected.json" --database "$DB" >"$LOG" 2>&1 &
PID=$!
cleanup(){ kill -TERM "$PID" 2>/dev/null || true; wait "$PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM
for _ in {1..60}; do if curl -fsS http://127.0.0.1:8501/ >/dev/null && curl -fsS http://127.0.0.1:8502/ >/dev/null; then break; fi; sleep .2; done
SMOKE_OUT="$SMOKE_DIR" "$PYTHON" "$PROJECT/scripts/verify_live_websites.py" > "$SMOKE_DIR/website-controls-smoke.json"
