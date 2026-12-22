#!/usr/bin/env bash
# Build an experimental hospital-ns3 from SRC into OUT with the exact flags/libraries of scripts/build_ns3.sh.
set -Eeuo pipefail
ROOT="/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation"; SRC="$1"; OUT="$2"
NS_BUILD="$ROOT/vendor/ns-3.44-src/build"; LIB="$ROOT/build/recovery-library-v2/lib"
g++ -std=c++20 -O2 -Wall -Wextra -Wno-unused-parameter -I"$NS_BUILD/include" "$SRC" -L"$LIB" -L"$NS_BUILD/lib" \
  -Wl,-rpath,"$LIB" -Wl,-rpath,"$NS_BUILD/lib" -Wl,-rpath-link,"$NS_BUILD/lib" \
  -lns3.44-applications-optimized -lns3.44-wifi-optimized -lns3.44-bridge-optimized \
  -lns3.44-csma-optimized -lns3.44-internet-optimized -lns3.44-propagation-optimized \
  -lns3.44-mobility-optimized -lns3.44-network-optimized -lns3.44-core-optimized -o "$OUT"
echo "Built $OUT"
