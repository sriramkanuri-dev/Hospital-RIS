#!/usr/bin/env python3
"""Write a deterministic manifest for the final-study artifacts.

Records size and SHA-256 for every file under the final-research output, the
report documents and the figures, so the archive can be verified after copying.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INCLUDE = ["outputs/final-research", "docs/FINAL_RESEARCH_REPORT.md",
           "docs/FINAL_RESEARCH_REPORT.docx", "docs/", "scripts/", "wardrl/hospital/",
           "tests/test_hospital_final.py", "HANDOVER.md", "DEVELOPMENT_PROGRESS.md",
           "README.md", "REVIEW_HANDOFF.md"]


def digest(path):
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            hasher.update(block)
    return hasher.hexdigest()


def collect(paths, exclude=None):
    seen = {}
    excluded = Path(exclude).resolve() if exclude is not None else None
    for entry in paths:
        path = ROOT / entry
        if path.is_file():
            files = [path]
        elif path.is_dir():
            files = [item for item in path.rglob("*") if item.is_file()]
        else:
            continue
        for item in files:
            if excluded is not None and item.resolve() == excluded:
                continue
            relative = item.relative_to(ROOT).as_posix()
            if any(part in relative for part in ("__pycache__", ".pyc")):
                continue
            seen[relative] = {"bytes": item.stat().st_size, "sha256": digest(item)}
    return seen


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path,
                        default=ROOT / "outputs/final-research/MANIFEST.json")
    parser.add_argument("paths", nargs="*", default=INCLUDE)
    args = parser.parse_args()
    files = collect(args.paths, args.output)
    payload = {"root": str(ROOT), "files": len(files),
               "total_bytes": sum(item["bytes"] for item in files.values()),
               "entries": dict(sorted(files.items()))}
    args.output.write_text(json.dumps(payload, indent=1) + "\n")
    print(f"{payload['files']} files, {payload['total_bytes'] / 1e6:.1f} MB -> {args.output}")


if __name__ == "__main__":
    main()
