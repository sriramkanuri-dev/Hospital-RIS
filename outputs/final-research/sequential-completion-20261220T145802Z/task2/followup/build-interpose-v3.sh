#!/bin/bash
set -euo pipefail
O="$(dirname "$0")"
B="$PWD/NS-3 Simulation/vendor/ns-3.44-src/build"
S="$PWD/NS-3 Simulation/vendor/ns-3.44-src/src/wifi/model"
g++ -std=c++20 -shared -fPIC -O2 -I"$B/include" -I"$S" "$O/trace-recipient-block-ack-agreement-v3.cc" "$O/trace-block-ack-manager-v3.cc" -L"$B/lib" -Wl,-rpath,"$B/lib" -lns3.44-wifi-optimized -lns3.44-network-optimized -lns3.44-core-optimized -o "$O/trace-ba-v3.so"
