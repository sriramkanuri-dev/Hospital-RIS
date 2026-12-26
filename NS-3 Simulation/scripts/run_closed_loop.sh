#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT="$(cd -- "$ROOT/.." && pwd)"
PYTHON="${HOSPITAL_PYTHON:-$PROJECT/.venv/bin/python}"
export PYTHONPATH="$ROOT/src:$PROJECT${PYTHONPATH:+:$PYTHONPATH}"
exec "$PYTHON" -m hospital_ns3.closed_loop --config "$ROOT/config/hospital_v2_selected.json" "$@"
