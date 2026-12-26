#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if command -v tmux >/dev/null && tmux has-session -t mahdrl-overnight 2>/dev/null; then tmux send-keys -t mahdrl-overnight C-c; else pkill -TERM -f '[p]ython3 runner.py' || true; fi
