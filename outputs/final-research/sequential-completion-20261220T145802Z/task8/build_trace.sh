#!/usr/bin/env bash
# Observation-only lifecycle trace of the current source, linked exactly like build_ns3.sh (private recovery Wi-Fi library first).
set -Eeuo pipefail
NSB="/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/vendor/ns-3.44-src/build"; REC="/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/build/recovery-library-v2/lib"
g++ -std=c++20 -O2 -Wall -Wextra -Wno-unused-parameter -I"$NSB/include" "/home/ideapad/Documents/CNNP/PROJECT/outputs/final-research/sequential-completion-20261220T145802Z/task8/lifecycle-trace-hospital-ns3.cc" -L"$REC" -L"$NSB/lib" \
  -Wl,-rpath,"$REC" -Wl,-rpath,"$NSB/lib" -Wl,-rpath-link,"$NSB/lib" \
  -lns3.44-applications-optimized -lns3.44-wifi-optimized -lns3.44-bridge-optimized \
  -lns3.44-csma-optimized -lns3.44-internet-optimized -lns3.44-propagation-optimized \
  -lns3.44-mobility-optimized -lns3.44-network-optimized -lns3.44-core-optimized \
  -o "/home/ideapad/Documents/CNNP/PROJECT/outputs/final-research/sequential-completion-20261220T145802Z/task8/lifecycle-trace-hospital-ns3"
