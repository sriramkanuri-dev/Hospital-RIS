#!/usr/bin/env bash
# Held-out evaluation per HELDOUT_PROTOCOL.json; two runs at a time.
set -u
D=/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/dynamic-20261214
SEL=fresh-lr3e-4-ent01
for s in 99501 99502 99503 99504 99505 99506 99507 99508 99509 99510; do
  "$D/tools/eval_arm.sh" "$D/heldout" heuristic $s 60 & CHECKPOINT=$D/training/$SEL/latest.pt "$D/tools/eval_arm.sh" "$D/heldout" selected $s 60 & wait
  "$D/tools/eval_arm.sh" "$D/heldout" frozen-best $s 60 & "$D/tools/eval_arm.sh" "$D/heldout" fixed-geometry $s 60 & wait
done
echo HELDOUT-DONE
