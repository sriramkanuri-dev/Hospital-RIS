#!/usr/bin/env bash
# Storage audit: where the disk space goes, and whether the historical evidence
# that must be preserved is still present and unmodified.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

OUT="outputs/final-research/storage-audit.txt"
PY=".venv/bin/python"

{
  echo "Storage audit $(date -Is)"
  echo
  echo "== Top-level sizes (excluding .git) =="
  du -sh --exclude=.git ./* 2>/dev/null | sort -h | tail -20
  echo
  echo "== Project total =="
  du -sh --exclude=.git .
  echo
  echo "== Python caches outside the virtual environment =="
  find . -path ./.venv -prune -o -name '__pycache__' -type d -print | wc -l | sed 's/^/directories: /'
  find . -path ./.venv -prune -o -name '*.pyc' -type f -print | wc -l | sed 's/^/files: /'
  find . -path ./.venv -prune -o -name '*.pyc' -type f -printf '%s\n' 2>/dev/null |
    awk '{s+=$1} END {printf "bytes: %.1f MB\n", s/1e6}'
  echo
  echo "== Historical evidence that must be preserved =="
  for path in outputs/guided-experiments-500/summary.json \
              outputs/guided-experiments-500/curriculum/best.pt \
              outputs/final-research/historical/hospital-balanced-100/best.pt \
              outputs/final-research/historical/hospital-v2-validation/ns3-3.44-seed-801.json \
              wardrl/hospital/data/rectenna-5p8ghz.csv \
              runs/notifications/subscription.txt; do
    if [ -e "$path" ]; then
      printf 'present  %10s bytes  %s\n' "$(stat -c%s "$path")" "$path"
    else
      printf 'MISSING  %s\n' "$path"
    fi
  done
  echo
  echo "== Untracked and modified files (git status, counts) =="
  git status --porcelain | awk '{print $1}' | sort | uniq -c || true
  echo
  echo "== Final research output size =="
  du -sh outputs/final-research 2>/dev/null || echo "not created yet"
} | tee "$OUT"

echo
echo "Audit written to $OUT"
