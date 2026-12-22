#!/usr/bin/env bash
# Matched multi-seed check (project root). Usage: bash run_multiseed.sh <out-dir> <binary-label> [seeds]
set -u
O="$1"; B="$2"; SEEDS="${3:-48202 48203 48204}"
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH='NS-3 Simulation/src:NS-3 Simulation/tests:.'
for s in $SEEDS; do
  .venv/bin/python "$O/paired_service.py" --binary "$PWD/$O/$B-hospital-ns3" --out "$O/multiseed-$B/clean-seed$s" --seed $s --rates 0,512,2048,4096 > "$O/multiseed-$B/clean-seed$s.log" 2>&1 &
  .venv/bin/python "$O/paired_service.py" --binary "$PWD/$O/$B-hospital-ns3" --out "$O/multiseed-$B/loss-seed$s" --seed $s --rates 512,2048,4096 --loss > "$O/multiseed-$B/loss-seed$s.log" 2>&1 &
done
wait
echo done
