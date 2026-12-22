#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(git -C "$SCRIPT_DIR" rev-parse --show-toplevel)"
cd -- "$PROJECT_ROOT"
RUN="outputs/guided-experiments-10000/icu-110-candidate/final-optimization/run-20261213T130053+0530"
STATUS="$RUN/statistics/frozen-heldout-status.tsv"
printf 'seed\tarm\tstatus\tresult\n' > "$STATUS"
arms=(mahdrl hybrid heuristic)
total=9; done_count=0
for seed in 95301 95302 95303; do
  for arm in "${arms[@]}"; do
    controller=$arm; ris_policy=controller
    if [[ "$arm" == hybrid ]]; then controller=mahdrl; ris_policy=geometry-minimax; fi
    result="$RUN/controller-comparisons/${arm}-seed${seed}-heldout.json"
    log="$RUN/controller-comparisons/${arm}-seed${seed}-heldout.log"
    args=(--config configs/hospital_v2_selected.json --output "$result" --binary 'NS-3 Simulation/build/hospital-ns3'
      --seed "$seed" --duration 60 --interval .05 --control-interval .5 --channels 3
      --propagation reflected --controller "$controller" --ris-policy "$ris_policy" --tpc on
      --charger off --initial-battery-j 32 --watchdog-ticks 3 --event-trace)
    if [[ "$controller" == mahdrl ]]; then args+=(--checkpoint outputs/guided-experiments-10000/icu-110-candidate/best.pt); fi
    printf '%s\t%s\tRUNNING\t%s\n' "$seed" "$arm" "$result" >> "$STATUS"
    if PYTHONPATH='NS-3 Simulation/src:.' OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=6 \
       .venv/bin/python -m hospital_ns3.persistent_hospital "${args[@]}" > "$log" 2>&1; then
      printf '%s\t%s\tCOMPLETE\t%s\n' "$seed" "$arm" "$result" >> "$STATUS"
    else
      rc=$?; printf '%s\t%s\tFAILED_%s\t%s\n' "$seed" "$arm" "$rc" "$result" >> "$STATUS"
    fi
    done_count=$((done_count+1)); pct=$((done_count*100/total))
    if (( pct % 33 == 0 || done_count == total )); then
      .venv/bin/python -m wardrl.hospital.notify --key "research:heldout-matrix:$done_count" \
        --message "Frozen post-training ns-3 controller validation progress ${pct}% (${done_count}/${total} runs). Seeds 95301-95303; MAHDRL, geometry-RIS hybrid, and matched heuristic; no tuning or weight updates." >/dev/null 2>&1 || true
    fi
  done
done
