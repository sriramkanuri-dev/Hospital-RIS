#!/usr/bin/env bash
# Canonical Task 10 adapter. Historical source and binaries remain available.
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
PROJECT="$(cd -- "$ROOT/.." && pwd)"
NS_SOURCE="${HOSPITAL_NS3_SOURCE:-$PROJECT/outputs/environment-restoration/ns3-clean-copied-source-20261223T/source}"
LIB="$NS_SOURCE/build/lib"
INC="$NS_SOURCE/build/include"
[[ "$(cat "$NS_SOURCE/VERSION")" == '3.44' ]] || { echo 'Expected ns-3.44 source' >&2; exit 2; }
[[ -f "$LIB/libns3.44-wifi.so" ]] || { echo "Build ns-3.44 libraries first: $NS_SOURCE" >&2; exit 2; }
DEST="$ROOT/build/canonical-task10"
mkdir -p "$DEST"
CXX="${CXX:-g++}"
"$CXX" -std=c++20 -O2 -Wall -Wextra -Wno-unused-parameter -I"$INC" \
  "$ROOT/src/cpp/hospital-ns3-task10.cc" -L"$LIB" \
  -Wl,--disable-new-dtags -Wl,-rpath,"$LIB" -Wl,-rpath-link,"$LIB" \
  -lns3.44-applications -lns3.44-wifi -lns3.44-bridge -lns3.44-csma \
  -lns3.44-internet -lns3.44-propagation -lns3.44-mobility -lns3.44-network \
  -lns3.44-core -o "$DEST/hospital-ns3.new"
# Preserve any previous default before activating the new build.
if [[ -e "$ROOT/build/hospital-ns3" && ! -L "$ROOT/build/hospital-ns3" ]]; then
  PREVIOUS="$(sha256sum "$ROOT/build/hospital-ns3")"
  cp -an "$ROOT/build/hospital-ns3" "$ROOT/build/hospital-ns3.historical-${PREVIOUS%% *}"
fi
mv "$DEST/hospital-ns3.new" "$DEST/hospital-ns3"
ln -sfn canonical-task10/hospital-ns3 "$ROOT/build/hospital-ns3"
# Existing compact-validator callers share the same verified executable.
mkdir -p "$PROJECT/runs/ns3"
if [[ -e "$PROJECT/runs/ns3/hospital-ns3" && ! -L "$PROJECT/runs/ns3/hospital-ns3" ]]; then
  PREVIOUS="$(sha256sum "$PROJECT/runs/ns3/hospital-ns3")"
  cp -an "$PROJECT/runs/ns3/hospital-ns3" "$PROJECT/runs/ns3/hospital-ns3.historical-${PREVIOUS%% *}"
fi
ln -sfn '../../NS-3 Simulation/build/canonical-task10/hospital-ns3' "$PROJECT/runs/ns3/hospital-ns3"
sha256sum "$ROOT/src/cpp/hospital-ns3-task10.cc" "$DEST/hospital-ns3" "$NS_SOURCE/VERSION" "$LIB"/libns3.44-*.so > "$DEST/SHA256SUMS"
ldd "$DEST/hospital-ns3" > "$DEST/runtime-libraries.txt"
if grep -q 'not found' "$DEST/runtime-libraries.txt"; then echo 'Unresolved runtime library' >&2; exit 2; fi
printf 'Canonical Task 10 simulator: %s\n' "$DEST/hospital-ns3"
