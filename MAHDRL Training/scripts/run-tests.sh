#!/usr/bin/env bash
# Package regression tests only; no training and no weight updates.
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
require_python
mkdir -p "$PACKAGE/evidence/tests"
LOG="${TEST_LOG:-$PACKAGE/evidence/tests/package-tests.log}"
"$PYTHON" -m pytest "$PACKAGE/tests" -q 2>&1 | tee "$LOG"
