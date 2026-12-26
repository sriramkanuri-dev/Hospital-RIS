#!/usr/bin/env python3
"""Verified archive of superseded output trees before removing their copies."""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUTS = ROOT / "outputs"
DEST = Path.home() / "Documents/Hospital_RIS_archives"
KEEP = {"final-research", "guided-experiments-500"}


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    extras = [p for p in sorted(OUTPUTS.iterdir()) if p.name not in KEEP]
    embedded = OUTPUTS / "guided-experiments-500/graphs/Archive.zip"
    if embedded.is_file():
        extras.append(embedded)
    if not extras:
        print("Nothing to archive.")
        return
    DEST.mkdir(parents=True, exist_ok=True)
    stem = "historical-outputs-20261211"
    archive = DEST / f"{stem}.tar.zst"
    sidecar = DEST / f"{stem}.manifest.json"
    if archive.exists() or sidecar.exists():
        raise SystemExit(f"Refusing to overwrite archival evidence: {archive}")

    manifest: dict[str, dict[str, int | str]] = {}
    for source in extras:
        if source.is_dir():
            files = (p for p in source.rglob("*") if p.is_file())
        else:
            files = iter((source,))
        for path in files:
            relative = path.relative_to(ROOT).as_posix()
            manifest[relative] = {"sha256": digest(path), "bytes": path.stat().st_size}

    with tempfile.TemporaryDirectory(prefix="hospital-output-archive-") as temp:
        tar_path = Path(temp) / "historical.tar"
        with tarfile.open(tar_path, "w") as tar:
            encoded = json.dumps({"files": manifest}, sort_keys=True, indent=2).encode() + b"\n"
            info = tarfile.TarInfo("ARCHIVE_MANIFEST.json")
            info.size = len(encoded)
            tar.addfile(info, __import__("io").BytesIO(encoded))
            for source in extras:
                tar.add(source, arcname=source.relative_to(ROOT).as_posix(), recursive=True)
        subprocess.run(["zstd", "-T0", "-10", "-f", str(tar_path), "-o", str(archive)], check=True)
        subprocess.run(["zstd", "-t", str(archive)], check=True, stdout=subprocess.DEVNULL)
        check_tar = Path(temp) / "verify.tar"
        with check_tar.open("wb") as f:
            subprocess.run(["zstd", "-dc", str(archive)], check=True, stdout=f)
        verified = 0
        with tarfile.open(check_tar, "r:") as tar:
            embedded_manifest = json.load(tar.extractfile("ARCHIVE_MANIFEST.json"))
            if embedded_manifest["files"] != manifest:
                raise SystemExit("Embedded archive manifest differs from source manifest")
            for name, meta in manifest.items():
                member = tar.getmember(name)
                stream = tar.extractfile(member)
                h = hashlib.sha256()
                size = 0
                while block := stream.read(1024 * 1024):
                    size += len(block)
                    h.update(block)
                if size != meta["bytes"] or h.hexdigest() != meta["sha256"]:
                    raise SystemExit(f"Archive verification failed: {name}")
                verified += 1
        if verified != len(manifest):
            raise SystemExit("Archive verification count mismatch")

    archive_sha = digest(archive)
    sidecar.write_text(json.dumps({
        "archive": str(archive), "sha256": archive_sha,
        "verified_files": len(manifest), "total_source_bytes": sum(x["bytes"] for x in manifest.values()),
        "created_utc": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "files": manifest,
    }, indent=2, sort_keys=True) + "\n")
    # Destruction is deliberately last: archive and every member were verified.
    for source in extras:
        if source.exists():
            shutil.rmtree(source) if source.is_dir() else source.unlink()
    print(json.dumps({"archive": str(archive), "sha256": archive_sha,
                      "files_verified": verified, "source_bytes": sum(x["bytes"] for x in manifest.values()),
                      "removed_entries": len(extras)}, indent=2))


if __name__ == "__main__":
    main()
