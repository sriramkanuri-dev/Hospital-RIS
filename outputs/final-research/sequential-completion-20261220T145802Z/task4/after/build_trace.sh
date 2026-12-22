#!/usr/bin/env bash
set -Eeuo pipefail
SCRIPT_DIR="/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/scripts"
ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT="$(cd -- "$ROOT/.." && pwd)"
PYTHON="${HOSPITAL_PYTHON:-$PROJECT/.venv/bin/python}"
[[ -x "$PYTHON" ]] || { echo "Python 3.11 environment not found: $PYTHON" >&2; exit 2; }
NS_SOURCE="$ROOT/vendor/ns-3.44-src"
NS_BUILD="$NS_SOURCE/build"
[[ -f "$NS_BUILD/lib/libns3.44-wifi-optimized.so" ]] || {
  echo "Patched ns-3.44 libraries missing; configure/build $NS_SOURCE first" >&2; exit 2;
}
NS_RECOVERY_LIB="${HOSPITAL_NS3_RECOVERY_LIBDIR:-$ROOT/build/recovery-library-v2/lib}"
if [[ ! -f "$NS_RECOVERY_LIB/libns3.44-wifi-optimized.so" ]]; then
  if [[ -n "${HOSPITAL_NS3_RECOVERY_LIBDIR:-}" ]]; then
    echo "Requested private Wi-Fi library missing: $NS_RECOVERY_LIB" >&2; exit 2
  fi
  "$PYTHON" "$ROOT/scripts/build_recovery_library.py" --output "$ROOT/build/recovery-library-v2"
fi
mkdir -p "$ROOT/build"
CXX="${CXX:-g++}"
"$CXX" -std=c++20 -O2 -Wall -Wextra -Wno-unused-parameter -I"$NS_BUILD/include" \
  "/home/ideapad/Documents/CNNP/PROJECT/outputs/final-research/sequential-completion-20261220T145802Z/task4/after/lifecycle-trace-hospital-ns3.cc" -L"$NS_RECOVERY_LIB" -L"$NS_BUILD/lib" \
  -Wl,-rpath,"$NS_RECOVERY_LIB" -Wl,-rpath,"$NS_BUILD/lib" -Wl,-rpath-link,"$NS_BUILD/lib" \
  -lns3.44-applications-optimized -lns3.44-wifi-optimized -lns3.44-bridge-optimized \
  -lns3.44-csma-optimized -lns3.44-internet-optimized -lns3.44-propagation-optimized \
  -lns3.44-mobility-optimized -lns3.44-network-optimized -lns3.44-core-optimized \
  -o "/home/ideapad/Documents/CNNP/PROJECT/outputs/final-research/sequential-completion-20261220T145802Z/task4/after/lifecycle-trace-hospital-ns3"
echo "Built $ROOT/build/hospital-ns3 (patched ns-3.44)"
