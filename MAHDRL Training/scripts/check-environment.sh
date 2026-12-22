#!/usr/bin/env bash
# Print the facts a support request needs. Read-only.
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
require_python

announce "host"
printf 'os      : %s\n' "$(uname -srm)"
printf 'distro  : %s\n' "$(sed -n 's/^PRETTY_NAME=//p' /etc/os-release 2>/dev/null | tr -d '\"' || echo unknown)"
printf 'cpu     : %s\n' "$(lscpu 2>/dev/null | sed -n 's/^Model name: *//p' | head -1 || echo unknown)"
printf 'cores   : %s\n' "$(nproc)"
printf 'memory  : %s\n' "$(free -h | awk '/^Mem:/{print $2}')"
printf 'disk    : %s free on %s\n' "$(df -h "$PACKAGE" | awk 'NR==2{print $4}')" "$PACKAGE"

announce "python"
"$PYTHON" -V
"$PYTHON" - <<'PY'
import platform
import torch, numpy, matplotlib
print("torch     :", torch.__version__, "cuda:", torch.cuda.is_available())
print("numpy     :", numpy.__version__)
print("matplotlib:", matplotlib.__version__)
print("python    :", platform.python_version())
PY

announce "project"
printf 'project : %s\n' "$PROJECT"
printf 'run dir : %s\n' "$RUN_DIR"
printf 'config  : %s\n' "$CAMPAIGN"
[[ -d "$PROJECT/NS-3 Simulation" ]] && echo "ns-3    : present (only needed for the persistent comparison)" || echo "ns-3    : absent (not needed for training)"

announce "optional tools"
for tool in tmux watch libreoffice soffice; do
  if command -v "$tool" >/dev/null 2>&1; then echo "$tool: $(command -v "$tool")"; else echo "$tool: missing"; fi
done
