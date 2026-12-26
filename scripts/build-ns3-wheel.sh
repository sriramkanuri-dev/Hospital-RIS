#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
ns_wheel="$(.venv/bin/python -c 'from importlib.metadata import distribution; print(distribution("ns3").locate_file("ns3").resolve())')"
mkdir -p runs/ns3
exec g++ -std=c++20 -O2 -Wall -Wextra -Wno-unused-parameter -I"$ns_wheel/include" validation/hospital-ns3.cc \
  -L"$ns_wheel/lib64" -Wl,-rpath,"$ns_wheel/lib64" -Wl,-rpath-link,"$ns_wheel/lib64" \
  -lns3.44-applications -lns3.44-wifi -lns3.44-csma -lns3.44-internet -lns3.44-propagation \
  -lns3.44-mobility -lns3.44-network -lns3.44-core -o runs/ns3/hospital-ns3-wheel
