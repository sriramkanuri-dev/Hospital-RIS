#!/usr/bin/env bash
# Build the deliverable archive and verify every file against the manifest.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."

PY=".venv/bin/python"
NAME="${ARCHIVE_NAME:-hospital-final-research-icu-$(date +%Y%m%d)-eventtiming.zip}"
if [ -e "outputs/$NAME" ]; then
  echo "refusing to overwrite existing archive: outputs/$NAME" >&2
  exit 2
fi
STAGE="$(mktemp -d /tmp/hospital-final-research.XXXXXX)"
mkdir -p "$STAGE/scripts" "$STAGE/tests" "$STAGE/configs" "$STAGE/validation" "$STAGE/historical-comparison"

echo "Collecting deliverables"
cp -a outputs/final-research "$STAGE/final-research"
cp -a outputs/guided-experiments-500 "$STAGE/historical-comparison/"
cp -a docs "$STAGE/docs"
cp -a wardrl "$STAGE/wardrl"
cp -a scripts/*.py scripts/*.sh "$STAGE/scripts/"
cp -a tests/. "$STAGE/tests/"
cp -a configs/. "$STAGE/configs/"
cp -a validation/hospital-ns3.cc validation/rectenna.cir "$STAGE/validation/"
cp -a pyproject.toml "$STAGE/"
cp -a README.md AGENTS.md HANDOVER.md DEVELOPMENT_PROGRESS.md REVIEW_HANDOFF.md TASK_QUEUE.md FILE_INDEX.md "$STAGE/"
find "$STAGE" -name '__pycache__' -type d -prune -exec rm -rf {} +
find "$STAGE" -name '*.pyc' -delete
if [ ! -f "$STAGE/docs/FINAL_RESEARCH_REPORT.docx" ]; then
  echo "warning: Word report missing; run scripts/build_word_report.py" >&2
fi

echo "Manifest"
"$PY" "$STAGE/scripts/build_manifest.py" --output "$STAGE/MANIFEST.json" \
    final-research historical-comparison docs wardrl scripts tests configs validation \
    pyproject.toml README.md AGENTS.md HANDOVER.md DEVELOPMENT_PROGRESS.md REVIEW_HANDOFF.md TASK_QUEUE.md FILE_INDEX.md

ZIP_TMP="$(mktemp "/tmp/hospital-research-archive.XXXXXX.zip")"
rm -f "$ZIP_TMP" # mktemp creates an empty placeholder; zip requires a new path.
(cd "$STAGE" && zip -qr "$ZIP_TMP" .)
mv "$ZIP_TMP" "outputs/$NAME"
echo "Archive: outputs/$NAME ($(du -h "outputs/$NAME" | cut -f1))"

echo "Verifying archive integrity"
unzip -t "outputs/$NAME" >/dev/null && echo "zip integrity: ok"
"$PY" - "$STAGE" "outputs/$NAME" <<'PY'
import hashlib
import json
import sys
import zipfile
from pathlib import Path

stage, archive = Path(sys.argv[1]), Path(sys.argv[2])
manifest = json.loads((stage / "MANIFEST.json").read_text())["entries"]
missing, mismatched = [], []
with zipfile.ZipFile(archive) as bundle:
    names = set(bundle.namelist())
    for name, meta in manifest.items():
        if name not in names:
            missing.append(name)
            continue
        if hashlib.sha256(bundle.read(name)).hexdigest() != meta["sha256"]:
            mismatched.append(name)
print(f"manifest entries: {len(manifest)}; missing: {len(missing)}; mismatched: {len(mismatched)}")
for name in (missing + mismatched)[:10]:
    print("  ", name)
sys.exit(1 if missing or mismatched else 0)
PY
