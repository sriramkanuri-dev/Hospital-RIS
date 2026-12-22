#!/usr/bin/env bash
# Mechanical verification of the delivered package. Read-only apart from its own log.
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
require_python
mkdir -p "$PACKAGE/evidence/verification"
LOG="$PACKAGE/evidence/verification/verify-package.log"
: > "$LOG"
exec > >(tee -a "$LOG") 2>&1

fail=0
ok()   { echo "PASS  $*"; }
bad()  { echo "FAIL  $*"; fail=1; }

announce "files and directories"
for path in README.md FILE_INDEX.md ISSUES_FIXED_REPORT.docx MAHDRL_TRAINING_READINESS_REPORT.docx \
            MAHDRL_COMPLETE_TRAINING_GUIDE.docx configs/training-10000.json src/mahdrl_training/trainer.py; do
  [[ -e "$PACKAGE/$path" ]] && ok "$path" || bad "missing $path"
done

announce "python package imports"
"$PYTHON" - <<'PY' && ok "imports" || bad "imports"
import mahdrl_training
from mahdrl_training import trainer, policy, monitor, plots, validate, status
print(mahdrl_training.__version__)
PY

announce "campaign invariants"
"$PYTHON" - <<'PY' && ok "campaign" || bad "campaign"
from mahdrl_training import config
c = config.load("/home/ideapad/Documents/CNNP/MAHDRL Training/configs/training-10000.json")
assert c.episodes == 10000
assert c.episodes * c["horizon"] == 320000
assert not set(c.training_seeds()) & set(c.validation_seeds)
print("episodes", c.episodes, "steps", c.episodes * c["horizon"], "validation", c.validation_seeds)
PY

announce "figures are 300 dpi"
"$PYTHON" - <<'PY' && ok "dpi" || bad "dpi"
from pathlib import Path
from PIL import Image
root = Path("/home/ideapad/Documents/CNNP/MAHDRL Training/graphs")
files = sorted(root.glob("*.png"))
assert files, "no figures"
for path in files:
    with Image.open(path) as image:
        dpi = image.info.get("dpi", (0, 0))
    assert round(dpi[0]) == 300, (path.name, dpi)
    print(path.name, dpi)
PY

announce "docx integrity"
"$PYTHON" - <<'PY' && ok "docx" || bad "docx"
from pathlib import Path
from docx import Document
root = Path("/home/ideapad/Documents/CNNP/MAHDRL Training")
for name in ("ISSUES_FIXED_REPORT.docx", "MAHDRL_TRAINING_READINESS_REPORT.docx",
             "MAHDRL_COMPLETE_TRAINING_GUIDE.docx"):
    document = Document(root / name)
    tables = len(document.tables)
    images = len(document.inline_shapes)
    words = sum(len(p.text.split()) for p in document.paragraphs)
    assert words > 500, (name, words)
    assert tables >= 2, (name, tables)
    assert images >= 1, (name, images)
    print(f"{name}: words={words} tables={tables} images={images}")
PY

announce "preserved evidence untouched"
"$PYTHON" - <<'PY' && ok "reference checkpoint" || bad "reference checkpoint"
import hashlib, pathlib
path = pathlib.Path("/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-500/curriculum/best.pt")
digest = hashlib.sha256(path.read_bytes()).hexdigest()
assert digest == "3460e89ae23b7661fa1b4cc2fc3ca24a2cb66190da0b29c6a5e1ac8b1e82811a", digest
print(digest)
PY

announce "configured output directory is empty"
"$PYTHON" - <<'PY' && ok "output directory" || bad "output directory"
import pathlib
run = pathlib.Path("/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000")
assert run.is_dir(), run
assert not list(run.rglob("*.pt")), "checkpoint present before training"
assert not list(run.rglob("metrics.jsonl")), "metrics present before training"
print("empty:", run)
PY

announce "package manifest"
"$PYTHON" - <<'PY' && ok "manifest" || bad "manifest"
import hashlib, json
from pathlib import Path
root = Path("/home/ideapad/Documents/CNNP/MAHDRL Training")
entries = {}
for path in sorted(root.rglob("*")):
    if not path.is_file():
        continue
    relative = str(path.relative_to(root))
    if relative.startswith("evidence/verification/package-manifest"):
        continue
    if "__pycache__" in relative or relative.endswith(".pyc"):
        continue
    entries[relative] = {"bytes": path.stat().st_size,
                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
target = root / "evidence/verification/package-manifest.json"
target.write_text(json.dumps({"files": entries, "count": len(entries)}, indent=2) + "\n")
print("files", len(entries), "->", target)
PY

announce "result"
if [[ $fail -eq 0 ]]; then
  echo "ALL CHECKS PASSED"
else
  echo "ONE OR MORE CHECKS FAILED" >&2
fi
exit $fail
