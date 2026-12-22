#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel)"
cd -- "$PROJECT_ROOT"
RUN="outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T130053+0530"
LIVE="$RUN/ns3-validation/six-hour-live.json"
EXIT="$RUN/ns3-validation/six-hour-run.exit"
LAST=0
while [[ ! -f "$EXIT" ]]; do
  if [[ -f "$LIVE" ]]; then
    CURRENT=$(python -c 'import json,sys; print(int(json.load(open(sys.argv[1])).get("time_s",0)))' "$LIVE" 2>/dev/null || echo "$LAST")
    PCT=$((CURRENT * 100 / 21600))
    MILESTONE=$((PCT / 10 * 10))
    if (( MILESTONE >= LAST + 10 )); then
      .venv/bin/python -m wardrl.hospital.notify --key "research:sixhour:$MILESTONE" \
        --message "Persistent ns-3 outage validation reached ${MILESTONE}% (${CURRENT}/21600 simulated seconds). This is interim telemetry; sensor survival is determined at completion." >/dev/null 2>&1 || true
      LAST=$MILESTONE
    fi
  fi
  sleep 60
done
RC=$(sed -n 's/^EXIT_CODE=//p' "$EXIT" | tail -1)
.venv/bin/python -m wardrl.hospital.notify --key research:sixhour:finished \
  --message "Persistent ns-3 six-hour simulation process ended with code ${RC}. Inspect ${RUN}/ns3-validation/mahdrl-six-hour-outage-seed95101.json and six-hour-run.log for validated completion and all 110 patient energy outcomes." >/dev/null 2>&1 || true
