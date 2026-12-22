#!/usr/bin/env python3
"""Write a SHA-256 manifest for this immutable analysis run."""
import hashlib,json
from pathlib import Path
root=Path(__file__).resolve().parents[1]
items=[]
for p in sorted(root.rglob("*")):
    if not p.is_file() or p.name in {"manifest.json","manifest.sha256"}: continue
    h=hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda:f.read(1<<20),b""):h.update(block)
    items.append({"path":str(p.relative_to(root)),"size_bytes":p.stat().st_size,"sha256":h.hexdigest()})
payload={"run_root":str(root),"file_count":len(items),"files":items}
(root/"reproducibility/manifest.json").write_text(json.dumps(payload,indent=2)+"\n")
digest=hashlib.sha256((root/"reproducibility/manifest.json").read_bytes()).hexdigest()
(root/"reproducibility/manifest.sha256").write_text(f"{digest}  reproducibility/manifest.json\n")
print(f"manifest entries: {len(items)}; manifest sha256: {digest}")
