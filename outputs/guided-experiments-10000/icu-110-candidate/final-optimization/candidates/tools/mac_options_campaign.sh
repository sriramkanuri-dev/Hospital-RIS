#!/usr/bin/env bash
# Development seeds only (95602-95604); held-out seeds are not used for tuning.
set -u
cd /home/ideapad/Documents/CNNP/PROJECT
C=outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates
export CONFIG=$C/config/hospital_v2_candidate_50j_rxfloor.json BATTERY_J=50
run() { "$C/tools/run_arm.sh" "$C/mac-options" "$1-s$2" "$2" 120 heuristic priority-adaptive --server-arp-prefill "${@:3}"; }
for seed in 95602 95603 95604; do
  run baseline $seed &
  run rtscts $seed --ns3-attribute ns3::WifiRemoteStationManager::RtsCtsThreshold=0 &
  wait
  run retry12 $seed --ns3-attribute ns3::WifiMac::FrameRetryLimit=12 &
  run rtscts-retry12 $seed --ns3-attribute ns3::WifiRemoteStationManager::RtsCtsThreshold=0 --ns3-attribute ns3::WifiMac::FrameRetryLimit=12 &
  wait
done
