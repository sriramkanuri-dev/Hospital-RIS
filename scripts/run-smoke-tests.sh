#!/usr/bin/env bash
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
OUT="${SMOKE_OUT:-outputs/final-research/smoke-final}"
REPORT_PATH="${SMOKE_REPORT_PATH:-docs/SMOKE_TEST_REPORT.md}"
export SMOKE_REPORT_PATH="$REPORT_PATH"
mkdir -p "$OUT"
if ss -ltn | rg -q ":8501|:8502"; then
  echo "Refusing to disturb existing service on port 8501 or 8502." >&2
  exit 2
fi
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1
.venv/bin/python -m wardrl.hospital.api \
  --config configs/hospital_v2_selected.json \
  --database "$OUT/isolated.sqlite3" > "$OUT/server.log" 2>&1 &
API_PID=$!
cleanup() { kill "$API_PID" 2>/dev/null || true; wait "$API_PID" 2>/dev/null || true; }
trap cleanup EXIT INT TERM
ready=0
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8501/ >/dev/null && curl -fsS http://127.0.0.1:8502/ >/dev/null; then ready=1; break; fi
  sleep .25
done
if [ "$ready" -ne 1 ]; then cat "$OUT/server.log"; exit 1; fi
.venv/bin/python - <<PY > "$OUT/controller-selection.json"
import json
from urllib.request import Request, urlopen
req=Request("http://127.0.0.1:8501/api/inference/geometry",data=b"{}",method="POST",
            headers={"Content-Type":"application/json"})
with urlopen(req,timeout=5) as r: print(json.dumps(json.load(r),indent=2))
PY
SMOKE_OUT="$OUT" .venv/bin/python scripts/verify_live_websites.py > "$OUT/website-functional-check.json"
scripts/run-tests.sh > "$OUT/test-suite.log" 2>&1
.venv/bin/python - "$OUT" <<'PY'
import json,sys,os
from pathlib import Path
out=Path(sys.argv[1]); checks=json.loads((out/"website-functional-check.json").read_text())
report=["# Smoke test report", "", f"Evidence directory: `{out}`", "",
        "Isolated backend configuration: `configs/hospital_v2_selected.json`.",
        "Both web applications shared one simulator database. Dynamic bed and ward lifecycle, ICU AP failover, mains switching, battery telemetry, live simulation controls, and the complete test suite were exercised.", "",
        "## Functional checks", ""]
report += [f"- {'PASS' if ok else 'FAIL'} — {name}" for name,ok in checks.items()]
lines=(out/"test-suite.log").read_text(errors="replace").splitlines()
summary=next((line for line in reversed(lines) if " passed" in line or " failed" in line),"See full suite log.")
report += ["", "## Automated test suite", "", summary, f"Full log: `{out}/test-suite.log`", ""]
Path(os.environ.get("SMOKE_REPORT_PATH","docs/SMOKE_TEST_REPORT.md")).write_text("\n".join(report))
print("all website checks:",all(checks.values()),";",summary)
if not all(checks.values()):raise SystemExit(1)
PY
rm -f "$OUT/isolated.sqlite3" "$OUT/isolated.sqlite3-wal" "$OUT/isolated.sqlite3-shm"
printf "Smoke evidence: %s\\n" "$OUT"
