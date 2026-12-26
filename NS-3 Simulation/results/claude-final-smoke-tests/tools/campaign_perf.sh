#!/usr/bin/env bash
# Part C: performance. Runs sequentially on an otherwise idle machine.
set -Euo pipefail
SM="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"; PKG="$(cd -- "$SM/../.." && pwd)"; PROJECT="$(cd -- "$PKG/.." && pwd)"
PY="$PROJECT/.venv/bin/python"; export PYTHONPATH="$PKG/src:$PROJECT"
OUT="$SM/runs/perf"; MET="$SM/metrics/perf"; mkdir -p "$OUT" "$MET"
for s in scaling load repeat; do "$PY" "$SM/tools/perf_ns3.py" $s > "$SM/logs/perf-ns3-$s.log" 2>&1; echo "ns3 $s exit=$?"; done
for d in 2 8 32; do
  "$PY" "$SM/tools/measure.py" --label python-fair-${d}s --out "$MET/python-fair-${d}s.json" -- "$PKG/scripts/run.sh" --mode python --controller fair --seed 1603 --duration $d --interval .25 --output "$OUT/python-fair-${d}s.json" > /dev/null 2>&1; echo "python $d exit=$?"
done
"$PY" "$SM/tools/measure.py" --label python-mahdrl-8s --out "$MET/python-mahdrl-8s.json" -- "$PKG/scripts/run.sh" --mode python --controller mahdrl --checkpoint "$PROJECT/outputs/guided-experiments-500/curriculum/best.pt" --seed 1603 --duration 8 --output "$OUT/python-mahdrl-8s.json" > /dev/null 2>&1; echo "python mahdrl exit=$?"
"$PY" "$SM/tools/measure.py" --label closed-loop-heuristic-25x2s --out "$MET/closed-loop-heuristic-25x2s.json" --samples "$MET/closed-loop-heuristic-25x2s-samples.csv" -- "$PY" -u "$SM/tools/stamp.py" "$SM/logs/closed-loop-25-epoch-stamps.txt" "$PKG/scripts/run_closed_loop.sh" --controller heuristic --seed 2960 --epochs 25 --epoch-s 2 --output "$OUT/closed-loop-long/heuristic-seed2960.json" --live-telemetry "$OUT/closed-loop-long/live.json" > /dev/null 2>&1; echo "closed loop long exit=$?"
"$PY" "$SM/tools/measure.py" --label closed-loop-mahdrl-10x2s --out "$MET/closed-loop-mahdrl-10x2s.json" --samples "$MET/closed-loop-mahdrl-10x2s-samples.csv" -- "$PY" -u "$SM/tools/stamp.py" "$SM/logs/closed-loop-mahdrl-10-epoch-stamps.txt" "$PKG/scripts/run_closed_loop.sh" --controller mahdrl --checkpoint "$PROJECT/outputs/guided-experiments-500/curriculum/best.pt" --seed 2961 --epochs 10 --epoch-s 2 --output "$OUT/closed-loop-long/mahdrl-seed2961.json" --live-telemetry "$OUT/closed-loop-long/live-mahdrl.json" > /dev/null 2>&1; echo "closed loop mahdrl exit=$?"
echo CAMPAIGN_PERF_DONE
