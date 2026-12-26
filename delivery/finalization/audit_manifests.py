"""Re-verify every historical SHA256SUMS manifest now, without changing any of them.

Each entry is resolved relative to the manifest's folder first, then the project root.
A mismatch is classified as:
  stale-shared-reference   the entry points outside the manifest's own folder (shared root report or active source
                           that a later approved stage changed on purpose)
  stage-local-changed      the entry is inside the manifest's own folder and its bytes differ (would be corruption
                           unless explained)
  missing                  the file no longer exists at either path
"""
import csv, hashlib, json, os, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIP = {".git", ".venv", ".venv.broken-cachyos-20261222", ".project-python", "toolchains", "__pycache__", "finalization", "final-packages"}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


manifests = []
for dp, dn, fn in os.walk(ROOT):
    dn[:] = [d for d in dn if d not in SKIP]
    for f in fn:
        if "SHA256SUMS" in f and not f.startswith(("MAHDRL_", "PRE_ORGANIZATION", "HISTORICAL_DOC")) and Path(dp, f) != ROOT / "SHA256SUMS" and "delivery/dist" not in dp:
            manifests.append(Path(dp, f))
manifests.sort()
rows, summary = [], []
for m in manifests:
    ok = bad = 0
    cls = {"stale-shared-reference": 0, "stage-local-changed": 0, "missing": 0}
    for line in open(m, errors="replace"):
        line = line.rstrip("\n")
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2 or len(parts[0]) != 64:
            continue
        digest, name = parts[0], parts[1].lstrip("*").strip()
        cands = [m.parent / name, ROOT / name]
        target = next((c for c in cands if c.is_file()), None)
        if target is None:
            bad += 1; cls["missing"] += 1
            rows.append([str(m.relative_to(ROOT)), name, "missing", ""])
            continue
        if sha(target) == digest:
            ok += 1
            continue
        bad += 1
        inside = m.parent in target.resolve().parents and m.parent != ROOT
        c = "stage-local-changed" if inside else "stale-shared-reference"
        cls[c] += 1
        rows.append([str(m.relative_to(ROOT)), name, c, str(target.relative_to(ROOT))])
    summary.append({"manifest": str(m.relative_to(ROOT)), "entries": ok + bad, "ok": ok, **cls})
out = ROOT / "delivery/finalization"
with open(out / "HISTORICAL_MANIFEST_AUDIT.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["manifest", "entry", "classification", "resolved_path"]); w.writerows(rows)
json.dump(summary, open(out / "HISTORICAL_MANIFEST_AUDIT.json", "w"), indent=1)
clean = sum(1 for s in summary if s["ok"] == s["entries"])
print(len(summary), "manifests;", clean, "fully OK;",
      sum(s["stale-shared-reference"] for s in summary), "stale shared;",
      sum(s["stage-local-changed"] for s in summary), "stage-local changed;",
      sum(s["missing"] for s in summary), "missing")
for s in summary:
    if s["ok"] != s["entries"]:
        print(f"  {s['manifest']}: {s['ok']}/{s['entries']} shared={s['stale-shared-reference']} local={s['stage-local-changed']} missing={s['missing']}")
