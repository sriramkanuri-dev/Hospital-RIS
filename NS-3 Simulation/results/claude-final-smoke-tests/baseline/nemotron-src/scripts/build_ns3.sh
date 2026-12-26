#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT="$(cd -- "$ROOT/.." && pwd)"
PYTHON="${HOSPITAL_PYTHON:-$PROJECT/.venv/bin/python}"
[[ -x "$PYTHON" ]] || { echo "Python 3.11 environment not found: $PYTHON" >&2; exit 2; }
NS_DIR="$("$PYTHON" -c 'from importlib.metadata import distribution; print(distribution("ns3").locate_file("ns3").resolve())')"
mkdir -p "$ROOT/build"
CXX="${CXX:-g++}"
"$CXX" -std=c++20 -O2 -Wall -Wextra -Wno-unused-parameter -I"$NS_DIR/include" \
  "$ROOT/src/cpp/hospital-ns3.cc" -L"$NS_DIR/lib64" \
  -Wl,-rpath,"$NS_DIR/lib64" -Wl,-rpath-link,"$NS_DIR/lib64" \
  -lns3.44-applications -lns3.44-wifi -lns3.44-csma -lns3.44-internet \
  -lns3.44-propagation -lns3.44-mobility -lns3.44-network -lns3.44-core \
  -o "$ROOT/build/hospital-ns3"
echo "Built $ROOT/build/hospital-ns3"
