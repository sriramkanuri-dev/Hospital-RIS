#!/usr/bin/env bash
# Complete 21,600 s persistent ns-3 battery validation with the selected MAHDRL controller (dynamic config, 50 J, chargers off).
set -euo pipefail
D=/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/dynamic-20261214
CONFIG=$D/config/hospital_v2_dynamic_50j_rxfloor.json BATTERY_J=50 CHECKPOINT=$D/training/fresh-lr3e-4-ent01/latest.pt \
  "$D/tools/run_arm.sh" "$D/six-hour-mahdrl" selected-s98102-21600s 98102 21600 mahdrl priority-adaptive --server-arp-prefill
echo SIXHOUR-DONE
