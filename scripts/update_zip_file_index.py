#!/usr/bin/env python3
"""Refresh FILE_INDEX and its package-manifest entry after the ZIP is built."""
import hashlib, json, os, tempfile, zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
ARCHIVE=ROOT/"outputs/hospital-ris-mahdrl-final-improvements-20261211-r5.zip"
INDEX=ROOT/"FILE_INDEX.md"
REFRESH=("FILE_INDEX.md","README.md","AGENTS.md","HANDOVER.md",
         "REVIEW_HANDOFF.md","DEVELOPMENT_PROGRESS.md","TASK_QUEUE.md",
         "outputs/final-research/MANIFEST.json")

def meta(data):return {"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}

def main():
    if not ARCHIVE.is_file() or not INDEX.is_file():raise SystemExit("ZIP or final file index is missing")
    updates={name:(ROOT/name).read_bytes() for name in REFRESH if (ROOT/name).is_file()}
    with zipfile.ZipFile(ARCHIVE) as z:
        excluded=set(updates)|{"MANIFEST.json"}
        files={name:z.read(name) for name in z.namelist() if name not in excluded}
        manifest=json.loads(z.read("MANIFEST.json"))
    files.update(updates)
    entries=manifest.setdefault("entries",{})
    for name,data in updates.items():entries[name]=meta(data)
    manifest["total_bytes"]=sum(row["bytes"] for row in manifest["entries"].values())
    files["MANIFEST.json"]=(json.dumps(manifest,indent=1,sort_keys=True)+"\n").encode()
    # Keep the temporary next to the destination so replacement is atomic and
    # cannot fail with EXDEV on systems where /tmp is a different filesystem.
    with tempfile.NamedTemporaryFile(prefix="hospital-r4-refresh-",suffix=".zip",dir=ARCHIVE.parent,delete=False) as temp:
        target=Path(temp.name)
    try:
        with zipfile.ZipFile(target,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for name,data in sorted(files.items()):z.writestr(name,data)
        os.replace(target,ARCHIVE)
    finally:
        if target.exists():target.unlink()
    with zipfile.ZipFile(ARCHIVE) as z:
        check=json.loads(z.read("MANIFEST.json"))["entries"]
        errors=[name for name,row in check.items() if name not in z.namelist() or meta(z.read(name))!=row]
    if errors:raise SystemExit("Updated package manifest failed: "+", ".join(errors[:5]))
    print(f"updated package file index; verified {len(check)} manifest entries")

if __name__=="__main__":main()
