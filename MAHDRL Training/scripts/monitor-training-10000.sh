#!/usr/bin/env bash
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
exec watch --no-title --interval 5 --exec "$(dirname -- "${BASH_SOURCE[0]}")/status.sh"
