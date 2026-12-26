#!/usr/bin/env bash
# Part A of the smoke campaign: every run mode, controller and topology barrier.
# All outputs go to results/smoke-tests/runs; recorded results/ files are only read.
set -Euo pipefail
SM="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
PKG="$(cd -- "$SM/../.." && pwd)"
PROJECT="$(cd -- "$PKG/.." && pwd)"
PY="$PROJECT/.venv/bin/python"
OUT="$SM/runs/modes"; MET="$SM/metrics/modes"; LOG="$SM/logs/modes"
mkdir -p "$OUT" "$MET" "$LOG"
M() { local label="$1"; shift; "$PY" "$SM/tools/measure.py" --label "$label" --out "$MET/$label.json" \
      --samples "$MET/$label-samples.csv" -- "$@" > "$LOG/$label.log" 2>&1; echo "$label exit=$?"; }
CKPT="$PROJECT/outputs/guided-experiments-500/curriculum/best.pt"
EV="$PKG/results/packet-events"
cd "$PROJECT"

M python-matched-seed1603 "$PKG/scripts/run.sh" --mode python --controller fair --seed 1603 --duration 8 --interval .25 --output "$OUT/python-matched-seed1603.json"
M python-default-seed1603 "$PKG/scripts/run.sh" --mode python --controller fair --seed 1603 --duration 8 --output "$OUT/python-default-seed1603.json"
M ns3-reflected-seed1603 "$PKG/scripts/run.sh" --mode ns3 --seed 1603 --duration 8 --interval .25 --channels 3 --propagation reflected --output "$OUT/ns3-reflected-seed1603.json"
M replay-recorded-seed1603 "$PKG/scripts/run.sh" --mode replay --seed 1603 --duration 8 --drain-s .25 --event-time-offset-s 1 --events "$EV"/selected-config-reflected-code-1-seed1603-channel{0,1,2}.csv --output "$OUT/replay-recorded-seed1603.json"
M replay-new-seed1603 "$PKG/scripts/run.sh" --mode replay --seed 1603 --duration 8 --drain-s .25 --event-time-offset-s 1 --events "$OUT"/ns3-reflected-seed1603-packet-events/*seed1603-channel*.csv --output "$OUT/replay-new-seed1603.json"
for prop in direct blocked combined; do
  M ns3-$prop-seed1603 "$PKG/scripts/run.sh" --mode ns3 --seed 1603 --duration 4 --interval .25 --channels 3 --propagation $prop --output "$OUT/ns3-$prop-seed1603.json"
done
M ns3-wifi6-seed1603 "$PKG/scripts/run.sh" --mode ns3 --seed 1603 --duration 4 --interval .25 --channels 3 --profile wifi6 --output "$OUT/ns3-wifi6-seed1603.json"
M python-mahdrl-seed2801 "$PKG/scripts/run.sh" --mode python --controller mahdrl --checkpoint "$CKPT" --seed 2801 --duration 4 --output "$OUT/python-mahdrl-seed2801.json"
M python-mahdrl-geometry-seed2801 "$PKG/scripts/run.sh" --mode python --controller mahdrl_geometry --checkpoint "$CKPT" --seed 2801 --duration 4 --output "$OUT/python-mahdrl-geometry-seed2801.json"
for ctl in aoi edf equal geometry; do
  M python-$ctl-seed2801 "$PKG/scripts/run.sh" --mode python --controller $ctl --seed 2801 --duration 4 --output "$OUT/python-$ctl-seed2801.json"
done
for seed in 2701 2702 2703; do
  M closed-loop-heuristic-seed$seed "$PKG/scripts/run_closed_loop.sh" --controller heuristic --seed $seed --epochs 3 --epoch-s 2 --interval .25 --output "$OUT/closed-loop/heuristic-seed$seed.json" --live-telemetry "$OUT/closed-loop/live-seed$seed.json"
done
M closed-loop-fixed-seed2701 "$PKG/scripts/run_closed_loop.sh" --controller fixed --seed 2701 --epochs 3 --epoch-s 2 --interval .25 --output "$OUT/closed-loop/fixed-seed2701.json" --live-telemetry "$OUT/closed-loop/live-fixed-seed2701.json"
M closed-loop-mahdrl-seed2801 "$PKG/scripts/run_closed_loop.sh" --controller mahdrl --checkpoint "$CKPT" --seed 2801 --epochs 3 --epoch-s 2 --output "$OUT/closed-loop/mahdrl-seed2801.json" --live-telemetry "$OUT/closed-loop/live-mahdrl-seed2801.json"
D="$PKG/config/dynamic-test"
M dynamic-expand-shrink "$PKG/scripts/run_closed_loop.sh" --controller heuristic --seed 2901 --epochs 3 --epoch-s 1 --config-sequence "$D/one-ward-two-beds.json" "$D/two-wards-four-beds.json" "$D/one-ward-two-beds.json" --output "$OUT/dynamic/expand-shrink.json" --live-telemetry "$OUT/dynamic/live.json"
M static-rejection "$PKG/scripts/run_closed_loop.sh" --controller heuristic --seed 2902 --epochs 2 --epoch-s 1 --config-sequence "$D/static-one-ward-two-beds.json" "$D/two-wards-four-beds.json" --output "$OUT/dynamic/static.json" --live-telemetry "$OUT/dynamic/static-live.json"

# Invalid input handling: each must exit non-zero with a message, not a traceback.
{
  for case in \
    "run.sh --mode ns3 --duration 1 --binary /nonexistent --output $OUT/err.json" \
    "run.sh --mode replay --output $OUT/err.json" \
    "run.sh --mode replay --events /nonexistent.csv --output $OUT/err.json" \
    "run.sh --mode ns3 --duration 1 --ris-code 99 --output $OUT/err.json" \
    "run.sh --mode python --controller mahdrl --duration 1 --output $OUT/err.json" \
    "run_closed_loop.sh --controller mahdrl --epochs 1 --output $OUT/err.json" \
    "run_closed_loop.sh --epochs 0 --output $OUT/err.json" \
    "run_closed_loop.sh --epoch-s -1 --output $OUT/err.json" \
    "run_closed_loop.sh --interval 0 --output $OUT/err.json"; do
    set -- $case; script="$1"; shift
    "$PKG/scripts/$script" "$@" > "$LOG/err.tmp" 2>&1; code=$?
    last="$(grep -v '^\s*$' "$LOG/err.tmp" | tail -1 | cut -c1-220)"
    tb=$(grep -c 'Traceback' "$LOG/err.tmp")
    printf '%s\t%s\t%s\t%s\n' "$case" "$code" "$tb" "$last"
  done
} > "$LOG/invalid-inputs.tsv"; rm -f "$LOG/err.tmp" "$OUT/err.json"

# SIGINT (Ctrl+C) during a closed-loop run: no orphan ns-3 children may remain.
"$PKG/scripts/run_closed_loop.sh" --controller heuristic --seed 2950 --epochs 50 --epoch-s 2 --output "$OUT/sigint/run.json" --live-telemetry "$OUT/sigint/live.json" > "$LOG/sigint.log" 2>&1 &
pid=$!; sleep 6; kill -INT $pid; wait $pid; code=$?
sleep 1; orphans=$(pgrep -fc "$PKG/build/hospital-ns3" || true)
printf '{"exit_code": %s, "orphan_ns3_processes": %s, "epochs_completed": %s}\n' "$code" "${orphans:-0}" \
  "$("$PY" -c "import json;print(len(json.load(open('$OUT/sigint/run.json'))['epochs']))" 2>/dev/null || echo 0)" > "$LOG/sigint.json"
cat "$LOG/sigint.json"
echo CAMPAIGN_MODES_DONE
