#!/bin/bash
set -euo pipefail
O="$(dirname "$0")"
S="$PWD/NS-3 Simulation/vendor/ns-3.44-src"
g++ -std=c++20 -shared -fPIC -O2 -I"$S/build/include" -I"$S/src/wifi/model" -I"$S/src/wifi/model/ht" "$O/trace-ht-receive.cc" -L"$S/build/lib" -Wl,-rpath,"$S/build/lib" -lns3.44-wifi-optimized -lns3.44-network-optimized -lns3.44-core-optimized -o "$O/trace-ht.so"
