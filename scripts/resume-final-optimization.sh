#!/usr/bin/env bash
# Continue only the failed/pending measurement stages; completed outage/ngspice/lifecycle runs are reused.
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
OUT=outputs/final-research/optimization-20261211
PY=.venv/bin/python
notify() { "$PY" -m wardrl.hospital.notify --key "research:optimization-resume:$1" --message "$2" >/dev/null 2>&1 || true; }
trap 'rc=$?; notify failed "Resumed optimization stages failed ($rc); see outputs/final-research/optimization-20261211/resume.log"; exit "$rc"' ERR
export OMP_NUM_THREADS=6 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONUNBUFFERED=1
notify resume-start "Resuming final optimization at the failed RIS codebook stage; completed six-hour battery, ngspice and lifecycle results are preserved."
echo "ris-codebook-64"
nice -n 10 "$PY" scripts/ns3_reflected_codebook_study.py --duration 8 --interval .05 \
  --channels 3 --seeds 1601 1602 --output "$OUT/ns3-reflected-codebook-v2"
echo "matched-python-ns3-corrected-radio-mode"
nice -n 10 "$PY" scripts/matched_event_ns3_study.py --duration 8 --interval .25 \
  --seeds 1501 1502 1503 --output "$OUT/matched-event-ns3-v2"
echo "event-control-resolution"
nice -n 10 "$PY" scripts/icu_control_resolution_study.py --duration 50 \
  --seeds 1701 1702 1703 --output "$OUT/event-control-resolution"
echo "complete-tests"
scripts/run-tests.sh -q > "$OUT/test-suite-final.log" 2>&1
notify resume-complete "Pending reflected-RIS, matched Python/ns-3 and event-resolution studies plus the complete test suite completed. Inspect raw output before conclusions."
