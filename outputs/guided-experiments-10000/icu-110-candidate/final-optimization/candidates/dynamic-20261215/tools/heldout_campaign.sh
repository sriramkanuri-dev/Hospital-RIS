#!/usr/bin/env bash
# Held-out evaluation per HELDOUT_PROTOCOL.json; two runs at a time. SEL_CKPT = selected checkpoint (from SELECTION_DECISION.json).
set -u
N=/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/dynamic-20261215
SEL_CKPT=${SEL_CKPT:?set SEL_CKPT to the selected checkpoint}
for s in 99601 99602 99603 99604 99605 99606 99607 99608 99609 99610; do
  "$N/tools/eval_arm.sh" "$N/heldout" heuristic $s 60 & CHECKPOINT=$SEL_CKPT "$N/tools/eval_arm.sh" "$N/heldout" selected $s 60 & wait
  "$N/tools/eval_arm.sh" "$N/heldout" frozen-best $s 60 & "$N/tools/eval_arm.sh" "$N/heldout" fixed-geometry $s 60 & wait
done
echo HELDOUT-DONE
