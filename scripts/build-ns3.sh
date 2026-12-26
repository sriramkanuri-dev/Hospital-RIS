#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
exec bash 'NS-3 Simulation/scripts/build_ns3.sh' "$@"
