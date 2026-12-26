"""Check that every repository path cited in backticks in the active documentation exists."""
import glob
import importlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ["README.md", "MAHDRL_UNIFIED_ARCHITECTURE.md", "MAHDRL_CONSOLIDATION_REPORT.md", "MAHDRL_EQUIVALENCE_VERIFICATION.md",
        "MAHDRL_HISTORICAL_EVIDENCE_INDEX.md", "MAHDRL_WEBSITE_COMPATIBILITY_AUDIT.md", "configs/mahdrl/EXPERIMENT_OVERRIDES.md",
        *sorted(str(p.relative_to(ROOT)) for p in (ROOT / "docs/mahdrl").glob("*.md"))]
PARTIAL = {"HANDOVER.md": "# Pre-consolidation handover log", "FILE_INDEX.md": "# Pre-consolidation file index"}
# Files described as runtime state of the historical website or as a proposed new file.
NOT_FILES = {"runs/hospital/latest.pt", "runs/hospital/metrics.jsonl", "wardrl/mahdrl/web_api.py"}
# Deliverables written after this check by build_inventory.py and the final sha256sum step.
LATER = {"MAHDRL_FILE_INVENTORY.csv", "MAHDRL_CONSOLIDATION_SHA256SUMS"}
LATER_PRESENT = all((ROOT / f).exists() for f in LATER)


def module_ref_ok(ref):
    """`wardrl.x.y` or `wardrl/x/y.Attr`: import the longest module prefix, then resolve attributes."""
    ref = ref.rstrip("(").replace("/", ".")
    parts = ref.split(".")
    for i in range(len(parts), 0, -1):
        try:
            obj = importlib.import_module(".".join(parts[:i]))
        except Exception:
            continue
        try:
            for a in parts[i:]:
                obj = getattr(obj, a)
            return True
        except AttributeError:
            return False
    return False


TOP = ("wardrl", "configs", "outputs", "docs", "scripts", "tests", "archive", "PHYSICAL_HARDWARE_VERIFICATION", "hardware",
       "NS-3 Simulation", "runs", "MAHDRL_", "README", "HANDOVER", "FILE_INDEX", "pyproject", "requirements", "acceptance_tests")
GENERATED_BY_USER = ("runs/repro", "runs/quick", "runs/frozen-path", "runs/mahdrl-", "reproduction-outputs", "bench_capture", "open.csv", "ref_1k.csv")
results, missing = [], []
texts = {d: (ROOT / d).read_text() for d in DOCS}
for d, marker in PARTIAL.items():
    texts[d] = (ROOT / d).read_text().split(marker)[0]
for doc, text in texts.items():
    for tok in set(re.findall(r"`([^`\n]+)`", text)):
        t = tok.strip().split(" ")[0].rstrip(",.;:")
        if not t.startswith(TOP) or t.startswith(GENERATED_BY_USER):
            continue
        if t in NOT_FILES:
            results.append({"doc": doc, "path": t, "exists": None, "note": "runtime or proposed file, not expected"})
            continue
        if t in LATER and not LATER_PRESENT:
            continue
        if not (ROOT / t).exists() and t.startswith("wardrl") and ("/" not in t or t.endswith(("HierarchicalPolicy",))) and not t.endswith((".py", "/")):
            ok = module_ref_ok(t)
            results.append({"doc": doc, "path": t, "exists": ok, "kind": "python reference"})
            if not ok:
                missing.append({"doc": doc, "path": t})
            continue
        cand = t.split("|")[0].replace("<algo>", "*").replace("<seed>", "*").replace("<folder>", "*")
        if "{" in cand:
            cand = cand.split("{")[0] + "*"
        hits = glob.glob(str(ROOT / cand)) if any(ch in cand for ch in "*?[") else ([cand] if (ROOT / cand).exists() else [])
        ok = bool(hits)
        results.append({"doc": doc, "path": t, "exists": ok})
        if not ok:
            missing.append({"doc": doc, "path": t})
out = {"later_deliverables_checked": LATER_PRESENT, "docs_checked": list(texts), "paths_checked": len(results), "missing": missing}
Path(sys.argv[1]).write_text(json.dumps(out, indent=2))
print(json.dumps({"paths_checked": len(results), "missing": len(missing)}))
for m in missing:
    print("MISSING", m["doc"], m["path"])
