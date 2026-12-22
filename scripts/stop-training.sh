#!/usr/bin/env bash
set -euo pipefail
# The Python process handles SIGTERM and finishes its current bounded update.
training_pid=$(tmux display-message -p -t '=hospital-training:' '#{pane_pid}')
kill -TERM "$training_pid"
