"""Depth-limited directory tree with file counts. Usage: tree.py <out.txt> <title>"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIP = {".git", ".venv", ".venv.broken-cachyos-20261222", ".project-python", "__pycache__", ".pytest_cache"}
lines = [sys.argv[2], "[N files] = files below that folder. Not expanded: .git, Python environments, caches, toolchains.", "", "PROJECT/"]


def count(p):
    n = 0
    for dp, dn, fn in os.walk(p):
        dn[:] = [d for d in dn if d not in SKIP]
        n += len(fn)
    return n


def walk(p, depth, prefix):
    ents = sorted([e for e in p.iterdir() if e.name not in SKIP], key=lambda e: (e.is_file(), e.name.lower()))
    for d in [e for e in ents if e.is_dir() and not e.is_symlink()]:
        rel = d.relative_to(ROOT).as_posix()
        if rel.endswith("toolchains"):
            lines.append(f"{prefix}{d.name}/  [external toolchains]"); continue
        lines.append(f"{prefix}{d.name}/  [{count(d)} files]")
        deep = 1 if rel.startswith(("outputs", "NS-3 Simulation", "runs", "PHYSICAL_HARDWARE_VERIFICATION", "archive")) else 2
        if depth < deep:
            walk(d, depth + 1, prefix + "    ")
    files = [e for e in ents if e.is_file()]
    if depth == 0 or len(files) <= 15:
        lines.extend(prefix + f.name for f in files)
    else:
        lines.append(f"{prefix}({len(files)} files)")


walk(ROOT, 0, "    ")
Path(sys.argv[1]).write_text("\n".join(lines) + "\n")
print(len(lines))
