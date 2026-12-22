#!/usr/bin/env bash
# Detached, resumable-by-stage final research checks; outputs are append-only.
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
OUT=outputs/final-research/optimization-20261211
mkdir -p "$OUT"
PY=.venv/bin/python
notify() { "$PY" -m wardrl.hospital.notify --key "research:optimization:$1" --message "$2" >/dev/null 2>&1 || true; }
stage() { printf '%s\t%s\n' "$(date -Is)" "$1" >> "$OUT/stages.tsv"; notify "$1-start" "Final optimization stage started: $1"; }
trap 'rc=$?; notify failed "Final optimization workflow failed with exit code $rc. Inspect outputs/final-research/optimization-20261211/"; exit "$rc"' ERR
export OMP_NUM_THREADS=6 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONUNBUFFERED=1
stage rectenna-ngspice
"$PY" -m wardrl.hospital.rectenna_validation --rerun --output "$OUT/rectenna-ngspice-repeat"
stage topology-lifecycle
"$PY" -m wardrl.hospital.topology_lifecycle --output "$OUT/topology-lifecycle"
stage six-hour-32j-seed704
nice -n 10 "$PY" scripts/icu_outage_study.py --hours 6 --capacity-j 32 --seed 704 \
  --interval-s .25 --output "$OUT/outage-6h-32j-seed704"
stage matched-python-ns3
nice -n 10 "$PY" scripts/matched_event_ns3_study.py --duration 8 --interval .25 \
  --seeds 1501 1502 1503 --output "$OUT/matched-event-ns3"
stage reflected-ris-codebook
nice -n 10 "$PY" scripts/ns3_reflected_codebook_study.py --duration 8 --interval .05 \
  --channels 3 --seeds 1601 1602 --output "$OUT/ns3-reflected-codebook"
stage event-control-resolution
nice -n 10 "$PY" scripts/icu_control_resolution_study.py --duration 50 \
  --seeds 1701 1702 1703 --output "$OUT/event-control-resolution"
stage complete-test-suite
scripts/run-tests.sh -q > "$OUT/test-suite.log" 2>&1
stage workflow-complete
notify completed "Final optimization measurement workflow completed. Results are under outputs/final-research/optimization-20261211/; inspect each stage's JSON/CSV and logs before drawing conclusions."
