#!/usr/bin/env bash
# Recreate NS-3 Simulation/vendor/ns-3.44-src from upstream ns-3.44, apply the
# project's Wi-Fi fixes and build the optimized libraries that build_ns3.sh links.
#
#   "NS-3 Simulation/scripts/setup_ns3_vendor.sh"                  # download + build
#   "NS-3 Simulation/scripts/setup_ns3_vendor.sh" --tarball FILE   # use a local archive
#   "NS-3 Simulation/scripts/setup_ns3_vendor.sh" --jobs 6 --dry-run
#
# An existing vendor/ns-3.44-src is never deleted; it is reused and only built.
set -Eeuo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd)"
VENDOR="$ROOT/vendor"
SRC="$VENDOR/ns-3.44-src"
ARCHIVE="$VENDOR/ns-3.44.tar.gz"
URL="https://gitlab.com/nsnam/ns-3-dev/-/archive/ns-3.44/ns-3-dev-ns-3.44.tar.gz"
PATCH="$VENDOR/patches/ns-3.44-hospital.patch"
SUMS="$VENDOR/ns-3.44.sha256"
MODULES="applications;bridge;csma;internet;mobility;propagation;wifi"
JOBS="$(nproc 2>/dev/null || echo 4)"
TARBALL="" DRY=0

while (($#)); do
  case "$1" in
    --tarball) TARBALL="$2"; shift ;;
    --jobs) JOBS="$2"; shift ;;
    --dry-run) DRY=1 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

run() { echo "+ $*"; ((DRY)) || "$@"; }
expected() { awk -v f="$1" '$2==f {print $1}' "$SUMS"; }

for tool in tar patch cmake g++ python3; do
  command -v "$tool" >/dev/null || { echo "missing required tool: $tool" >&2; ((DRY)) || exit 2; }
done

if [[ -d "$SRC" ]]; then
  echo "Reusing existing $SRC (not re-extracted, not deleted)."
  have="$(sha256sum "$SRC/src/wifi/model/ap-wifi-mac.cc" | cut -d' ' -f1)"
  if [[ "$have" == "$(expected src/wifi/model/ap-wifi-mac.cc)" ]]; then
    (cd "$SRC" && run patch -p1 --forward < "$PATCH")
  elif [[ "$have" != "$(expected patched:src/wifi/model/ap-wifi-mac.cc)" ]]; then
    echo "WARNING: $SRC/src/wifi/model/ap-wifi-mac.cc is neither upstream nor patched ns-3.44." >&2
  fi
else
  if [[ -n "$TARBALL" ]]; then
    ARCHIVE="$(cd -- "$(dirname -- "$TARBALL")" && pwd)/$(basename -- "$TARBALL")"
  elif [[ ! -f "$ARCHIVE" ]]; then
    run curl -fL --retry 3 -o "$ARCHIVE" "$URL"
  fi
  if ((!DRY)); then
    actual="$(sha256sum "$ARCHIVE" | cut -d' ' -f1)"
    if [[ "$actual" != "$(expected ns-3.44.tar.gz)" ]]; then
      echo "WARNING: archive SHA-256 $actual differs from the recorded archive." >&2
      echo "         Generated upstream archives can differ in metadata; verifying source files instead." >&2
    fi
  fi
  if ((DRY)); then
    echo "+ tar -xzf $ARCHIVE; verify upstream file hashes; move to $SRC"
    echo "+ (cd $SRC && patch -p1 --forward < $PATCH)"
  else
    stage="$(mktemp -d "$VENDOR/.extract.XXXXXX")"
    tar -xzf "$ARCHIVE" -C "$stage"
    top="$(find "$stage" -mindepth 1 -maxdepth 1 -type d | head -n1)"
    for f in src/wifi/model/ap-wifi-mac.cc src/wifi/model/mpdu-aggregator.cc \
             src/wifi/model/block-ack-manager.cc src/wifi/model/ht/ht-frame-exchange-manager.cc; do
      got="$(sha256sum "$top/$f" | cut -d' ' -f1)"
      [[ "$got" == "$(expected "$f")" ]] || { echo "upstream file mismatch: $f ($got); not ns-3.44" >&2; exit 3; }
    done
    mv "$top" "$SRC"
    rmdir "$stage"
    (cd "$SRC" && patch -p1 --forward < "$PATCH")
  fi
fi

if ((DRY)); then
  echo "+ cd $SRC"
else
  cd "$SRC"
fi
run ./ns3 configure --build-profile=optimized --enable-modules="$MODULES" \
  --disable-examples --disable-tests --disable-python-bindings
run ./ns3 build -j "$JOBS"
((DRY)) || test -f build/lib/libns3.44-wifi-optimized.so
echo "ns-3.44 ready: $SRC/build/lib"
echo "Next: \"$ROOT/scripts/build_ns3.sh\"   (builds the private Wi-Fi library and build/hospital-ns3)"
