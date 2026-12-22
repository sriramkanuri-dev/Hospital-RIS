#!/usr/bin/env bash
# Complete 21,600 s persistent ns-3 battery validation with the selected MAHDRL controller
# (dynamic scenario, 50 J, chargers off, parity association). SEL_CKPT = selected checkpoint.
set -euo pipefail
P=/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates
D=$P/dynamic-20261214 N=$P/dynamic-20261215
CONFIG=$D/config/hospital_v2_dynamic_50j_rxfloor.json BATTERY_J=50 CHECKPOINT=${SEL_CKPT:?set SEL_CKPT} \
  "$D/tools/run_arm.sh" "$N/six-hour-mahdrl" selected-s98102-21600s 98102 21600 mahdrl priority-adaptive \
  --server-arp-prefill --mahdrl-association parity
echo SIXHOUR-DONE
