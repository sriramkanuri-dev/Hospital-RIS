#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if command -v systemd-inhibit >/dev/null; then
  exec systemd-inhibit --what=sleep --mode=block --why='MAHDRL overnight engineering' python3 runner.py
fi
exec python3 runner.py
