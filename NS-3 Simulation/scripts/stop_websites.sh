#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PIDFILE="$ROOT/results/websites.pid"
if [[ ! -f "$PIDFILE" ]]; then echo "No recorded website PID."; exit 0; fi
PID="$(cat "$PIDFILE")"
if kill -0 "$PID" 2>/dev/null; then kill -TERM "$PID"; for _ in {1..50}; do kill -0 "$PID" 2>/dev/null || break; sleep .1; done; fi
rm -f "$PIDFILE"
echo "Stopped website process $PID"
