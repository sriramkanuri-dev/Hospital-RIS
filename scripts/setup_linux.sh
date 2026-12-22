#!/usr/bin/env bash
# Set up a fresh clone on CachyOS / Arch Linux (also works on other distros with --no-pacman).
#
#   scripts/setup_linux.sh                 # system packages + Python 3.11 venv + project
#   scripts/setup_linux.sh --with-ns3      # also build patched ns-3.44, hospital-ns3 and the wheel validator
#   scripts/setup_linux.sh --no-pacman     # skip system packages (install them yourself)
#   scripts/setup_linux.sh --dry-run
#
# Never reuses a Windows virtual environment. An existing .venv is kept and updated.
set -Eeuo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
ROOT="$PWD"
WITH_NS3=0 PACMAN=1 DRY=0 JOBS="$(nproc 2>/dev/null || echo 4)"
while (($#)); do
  case "$1" in
    --with-ns3) WITH_NS3=1 ;;
    --no-pacman) PACMAN=0 ;;
    --dry-run) DRY=1 ;;
    --jobs) JOBS="$2"; shift ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done
run() { echo "+ $*"; ((DRY)) || "$@"; }

if [[ -f .venv/pyvenv.cfg ]] && grep -qi 'windows\|\\' .venv/pyvenv.cfg; then
  echo ".venv was created on Windows; move it aside (e.g. mv .venv .venv-windows-old) and re-run." >&2
  exit 2
fi

if ((PACMAN)); then
  command -v pacman >/dev/null || { echo "pacman not found; use --no-pacman" >&2; exit 2; }
  run sudo pacman -S --needed base-devel gcc cmake ninja pkgconf git curl tmux patch \
      python uv libxml2 zlib sqlite gsl eigen ccache
fi

export UV_CACHE_DIR="${UV_CACHE_DIR:-$ROOT/.uv-cache}"
export UV_PYTHON_INSTALL_DIR="${UV_PYTHON_INSTALL_DIR:-$ROOT/.project-python}"
run uv venv --allow-existing --managed-python --python 3.11 .venv
run uv pip install --python .venv/bin/python --index-strategy unsafe-best-match \
    --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.lock.txt
run uv pip install --python .venv/bin/python --no-deps -e '.[dev,hospital,ns3]'

if ((WITH_NS3)); then
  run "NS-3 Simulation/scripts/setup_ns3_vendor.sh" --jobs "$JOBS"
  run env HOSPITAL_PYTHON="$ROOT/.venv/bin/python" "NS-3 Simulation/scripts/build_ns3.sh"
  run scripts/build-ns3.sh
fi

run .venv/bin/python scripts/verify_environment.py
echo
echo "Next: .venv/bin/python scripts/reproduce_all_results.py --list"
