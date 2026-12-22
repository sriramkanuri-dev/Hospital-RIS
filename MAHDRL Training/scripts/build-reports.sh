#!/usr/bin/env bash
# Rebuild the three Word reports from the evidence files.
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
require_python
"$PYTHON" -m mahdrl_training.reports "$@"
