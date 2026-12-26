#!/usr/bin/env bash
# Install the external tools this project needs that are not Python packages.
#
#   scripts/install_external_tools.sh            # uv (required by scripts/setup_linux.sh)
#   scripts/install_external_tools.sh --check    # only report what is present
#
# Required: uv (creates the Python 3.11 environment and installs requirements.lock.txt).
# Optional, only for the earlier-stage packet simulator and firmware work:
#   ns-3.44 build tools (gcc, cmake, ninja, libxml2, sqlite, gsl): sudo pacman -S --needed base-devel gcc cmake ninja libxml2 sqlite gsl eigen
#   Arduino CLI + ESP32 core, Zephyr SDK / nRF Connect SDK, Renode: see chapter 26 of docs/MAHDRL_TECHNICAL_DOCUMENTATION.md.
# No sudo is used here. uv is installed into ~/.local/share/mahdrl-uv and linked to ~/.local/bin/uv.
set -Eeuo pipefail
CHECK=0; [[ "${1:-}" == "--check" ]] && CHECK=1
have() { command -v "$1" >/dev/null 2>&1; }
for t in uv python3 gcc cmake ninja soffice arduino-cli renode; do
  if have "$t"; then echo "found   $t: $(command -v "$t")"; else echo "missing $t"; fi
done
((CHECK)) && exit 0
if ! have uv; then
  have python3 || { echo "python3 is required to bootstrap uv" >&2; exit 2; }
  python3 -m venv "$HOME/.local/share/mahdrl-uv"
  "$HOME/.local/share/mahdrl-uv/bin/python" -m pip install --quiet --upgrade uv
  mkdir -p "$HOME/.local/bin"
  ln -sf "$HOME/.local/share/mahdrl-uv/bin/uv" "$HOME/.local/bin/uv"
  echo "installed uv $("$HOME/.local/bin/uv" --version) at ~/.local/bin/uv (add ~/.local/bin to PATH if needed)"
fi
