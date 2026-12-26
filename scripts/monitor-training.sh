#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
exec watch --no-title --interval 2 --exec scripts/training-status.sh "${1:-runs/hospital}"
