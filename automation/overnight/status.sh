#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 - <<'PY'
import json
from pathlib import Path
s=json.loads(Path('execution_state.json').read_text())
print('runner:',s.get('runner_status'),'current:',s.get('current_task'))
for task, info in s['tasks'].items():
    print(f"{task}: {info['status']} attempts={info.get('attempt',0)}")
print('heartbeat:',Path('heartbeat.json').read_text().strip())
PY
if command -v tmux >/dev/null 2>&1; then tmux list-sessions 2>/dev/null | grep -F mahdrl-overnight || true; fi
