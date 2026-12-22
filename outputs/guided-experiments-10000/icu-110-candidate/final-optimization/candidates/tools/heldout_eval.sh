#!/usr/bin/env bash
# Predefined held-out evaluation (EVALUATION_PROTOCOL.json). Two runs at a time.
set -u
cd /home/ideapad/Documents/CNNP/PROJECT
C=outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates
export CONFIG=$C/config/hospital_v2_candidate_50j_rxfloor.json BATTERY_J=50
O=$C/heldout
ckpt() { case $1 in frozen-best) echo outputs/guided-experiments-10000/icu-110-candidate/best.pt;;
  frozen-latest) echo outputs/guided-experiments-10000/icu-110-candidate/latest.pt;;
  candidate-best) echo $C/ns3-rxfloor-50j-seed42001/best.pt;; esac; }
arm() { local a=$1 s=$2
  [[ -f $O/$a-s$s.json ]] && return
  if [[ $a == heuristic ]]; then "$C/tools/run_arm.sh" $O $a-s$s $s 60 heuristic priority-adaptive --server-arp-prefill
  else CHECKPOINT=$(ckpt $a) "$C/tools/run_arm.sh" $O $a-s$s $s 60 mahdrl priority-adaptive --server-arp-prefill; fi; }
for s in 98201 98202 98203 98204 98205 98206 98207 98208 98209 98210; do
  arm heuristic $s & arm candidate-best $s & wait
  arm frozen-best $s & arm frozen-latest $s & wait
done
echo DONE
