#!/usr/bin/env python3
"""Verify retained research plots are PNG files with 300-DPI pHYs metadata."""
import struct
import sys
from pathlib import Path


def dpi(path: Path):
    with path.open("rb") as f:
        if f.read(8) != b"\x89PNG\r\n\x1a\n":
            raise ValueError("not PNG")
        while True:
            header = f.read(8)
            if len(header) != 8:
                return None
            length, kind = struct.unpack(">I4s", header)
            data = f.read(length)
            f.read(4)  # CRC
            if kind == b"pHYs" and len(data) == 9 and data[8] == 1:
                x, y = struct.unpack(">II", data[:8])
                return x * 0.0254, y * 0.0254
            if kind == b"IEND":
                return None


def main():
    roots = [Path("outputs/final-research"), Path("outputs/guided-experiments-500/graphs")]
    errors, count = [], 0
    for root in roots:
        if not root.exists():
            continue
        for p in root.rglob("*"):
            if p.is_file() and p.suffix.lower() in {".svg", ".pdf"}:
                errors.append(f"non-PNG graph remains: {p}")
            if p.is_file() and p.suffix.lower() == ".png":
                count += 1
                result = dpi(p)
                if result is None or min(result) < 299.5 or max(result) > 300.5:
                    errors.append(f"{p}: missing or non-300-DPI metadata ({result})")
    print(f"verified PNG graphs: {count}; errors: {len(errors)}")
    print("\n".join(errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
