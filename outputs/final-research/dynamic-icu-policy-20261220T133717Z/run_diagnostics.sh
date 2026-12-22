#!/usr/bin/env bash
# One-parameter-at-a-time diagnostic on development seeds 97411-97413 (fixed baseline + observation-only trace binary).
set -euo pipefail
cd /home/ideapad/Documents/CNNP/PROJECT
export PYTHONPATH='NS-3 Simulation/src:.'
R="outputs/final-research/dynamic-icu-policy-20261220T133717Z/run_matrix.py"; T="outputs/final-research/dynamic-icu-peak-20261220T125334Z/lifecycle-trace-fixed-hospital-ns3"; S=97411,97412,97413
.venv/bin/python $R dev-D0-baseline $S $T
.venv/bin/python $R dev-D1-control-0.25 $S $T --control-interval .25
.venv/bin/python $R dev-D2-missed-beacons-5 $S $T --ns3-attribute ns3::StaWifiMac::MaxMissedBeacons=5
.venv/bin/python $R dev-D3-missed-beacons-3 $S $T --ns3-attribute ns3::StaWifiMac::MaxMissedBeacons=3
.venv/bin/python $R dev-D4-watchdog-1 $S $T --watchdog-ticks 1
