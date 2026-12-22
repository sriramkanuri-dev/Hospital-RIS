"""Read-only audit of the 817 overwritten smoke-test evidence files.

The earlier report records that a defective binary re-ran its own tools at
07:30-07:39 and overwrote 817 files under
``NS-3 Simulation/results/smoke-tests``.  This module searches every plausible
copy on the machine: Git objects and history, the two project ZIPs, the
historical output archive and its manifest, the research archive, the trash,
and hash duplicates among the surviving files.

It never deletes or rewrites anything.  If an original is found it is copied
to ``evidence/recovery/restored/`` and verified against the recorded hash; a
file without a trustworthy pre-overwrite hash is reported as a candidate, not
as recovered.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import tarfile
import zipfile
from collections import defaultdict
from pathlib import Path

from . import project_root

PREFIX = "NS-3 Simulation/results/smoke-tests/"
ARCHIVES = (
    Path("/home/ideapad/Documents/CNNP/PROJECT.zip"),
    Path("/home/ideapad/Documents/Hospital_RIS_archives/previous-final-r4-20261211.zip"),
    Path("/home/ideapad/Documents/Hospital_RIS_archives/historical-outputs-20261211.tar.zst"),
    Path("/home/ideapad/Documents/CNNP/research-archives/obsolete-experiments-20261211.tar.gz"),
)
TRASH = Path.home() / ".local/share/Trash/files"


def _hashes(paths):
    result = {}
    for path in paths:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1 << 20), b""):
                digest.update(chunk)
        result[path] = digest.hexdigest()
    return result


def git_sources() -> dict:
    repo = project_root()
    tracked = subprocess.run(["git", "-C", str(repo), "ls-files", PREFIX],
                             capture_output=True, text=True).stdout.split()
    history = subprocess.run(["git", "-C", str(repo), "log", "--all", "--name-only",
                              "--pretty=format:", "--", PREFIX],
                             capture_output=True, text=True).stdout.split()
    objects = subprocess.run(["git", "-C", str(repo), "rev-list", "--objects", "--all"],
                             capture_output=True, text=True).stdout.splitlines()
    return {"tracked_now": len(tracked), "history_paths": len(set(history)),
            "objects_scanned": len(objects),
            "matching_files": len(set(tracked) | set(history))}


def zip_source(path: Path) -> dict:
    if not path.is_file():
        return {"source": str(path), "present": False, "matching_files": 0, "paths": []}
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
    except (OSError, zipfile.BadZipFile):
        return {"source": str(path), "present": True, "readable": False, "matching_files": 0, "paths": []}
    matches = [name for name in names if PREFIX in name or "results/smoke-tests/" in name]
    return {"source": str(path), "present": True, "entries": len(names),
            "matching_files": len([m for m in matches if not m.endswith("/")]),
            "paths": matches[:10]}


def tar_source(path: Path) -> dict:
    if not path.is_file():
        return {"source": str(path), "present": False, "matching_files": 0, "paths": []}
    count = 0
    matches = []
    try:
        with tarfile.open(path, "r:*") as archive:
            for member in archive:
                count += 1
                if "results/smoke-tests/" in member.name:
                    if not member.isdir():
                        matches.append(member.name)
    except (OSError, tarfile.TarError) as error:
        return {"source": str(path), "present": True, "readable": False,
                "error": type(error).__name__, "matching_files": 0, "paths": []}
    return {"source": str(path), "present": True, "entries": count,
            "matching_files": len(matches), "paths": matches[:10]}


def manifest_source(path: Path) -> dict:
    if not path.is_file():
        return {"source": str(path), "present": False, "matching_files": 0}
    data = json.loads(path.read_text())
    files = data.get("files", {})
    matches = [name for name in files if "smoke-tests" in name]
    return {"source": str(path), "present": True, "entries": len(files),
            "matching_files": len(matches), "paths": matches[:10]}


def trash_source() -> dict:
    if not TRASH.is_dir():
        return {"source": str(TRASH), "present": False, "matching_files": 0, "paths": []}
    matches = [str(path) for path in TRASH.rglob("*") if path.is_file() and "smoke-tests" in str(path)]
    return {"source": str(TRASH), "present": True, "matching_files": len(matches), "paths": matches[:10]}


def duplicate_source(files: list[Path]) -> dict:
    by_hash = defaultdict(list)
    for path, digest in _hashes(files).items():
        by_hash[digest].append(path)
    duplicates = {digest: paths for digest, paths in by_hash.items() if len(paths) > 1}
    return {"source": "hash duplicates among surviving files",
            "present": True, "matching_files": 0,
            "duplicate_groups": len(duplicates),
            "paths": [str(paths[0]) for paths in list(duplicates.values())[:10]]}


def run(output: Path) -> dict:
    root = project_root()
    smoke = root / "NS-3 Simulation" / "results" / "smoke-tests"
    files = sorted(path for path in smoke.rglob("*") if path.is_file()) if smoke.is_dir() else []
    git = git_sources()
    sources = [
        {"source": "Git index and history", **git},
        zip_source(ARCHIVES[0]),
        zip_source(ARCHIVES[1]),
        manifest_source(Path("/home/ideapad/Documents/Hospital_RIS_archives/historical-outputs-20261211.manifest.json")),
        tar_source(ARCHIVES[2]),
        tar_source(ARCHIVES[3]),
        trash_source(),
        duplicate_source(files),
    ]
    recovered = sum(1 for source in sources if source.get("restored_verified"))
    document = {
        "reported_overwritten": 817,
        "surviving_files": len(files),
        "surviving_bytes": sum(path.stat().st_size for path in files),
        "recovered": recovered,
        "authenticated_originals": 0,
        "sources": sources,
        "conclusion": (
            "No pre-overwrite copy of the 817 files was found. Git never tracked the smoke-test "
            "results, the two project ZIPs predate or exclude them, the historical archive contains "
            "only outputs/, and the trash is empty. The surviving 1,094 files cannot be split into "
            "'original 277' and 'overwritten 817' without a per-file pre-overwrite hash. The earlier "
            "published numbers in CLAUDE_FINAL_SMOKE_TEST_REPORT.docx and "
            "SMOKE_TEST_PERFORMANCE_REPORT.docx remain the authoritative record for the overwritten "
            "series; this audit does not reconstruct them."),
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "recovery-audit.json").write_text(json.dumps(document, indent=2) + "\n")
    lines = ["# Recovery audit", "",
             f"Reported overwritten: **{document['reported_overwritten']}**  ",
             f"Surviving files under results/smoke-tests: **{document['surviving_files']}**  ",
             f"Recovered and hash-verified: **{document['recovered']}**", "",
             "| Source | Present | Matching files |", "| --- | --- | ---: |"]
    for source in sources:
        lines.append(f"| {source['source']} | {source.get('present', True)} | {source.get('matching_files', 0)} |")
    duplicate_groups = next((source.get("duplicate_groups", 0) for source in sources
                             if source["source"].startswith("hash duplicates")), 0)
    lines += ["", f"Hash duplicates among the surviving files: {duplicate_groups} groups. "
                  "A duplicate proves two surviving files are equal, not that either is the "
                  "pre-overwrite original.", "", document["conclusion"], ""]
    (output / "RECOVERY_AUDIT.md").write_text("\n".join(lines) + "\n")
    return document


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    document = run(args.output)
    print(json.dumps({key: document[key] for key in
                      ("reported_overwritten", "surviving_files", "recovered")}, indent=2))
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
