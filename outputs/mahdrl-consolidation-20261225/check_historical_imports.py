"""Statically check that every project script's `from wardrl... import ...` still resolves.

Scripts are parsed, not executed (several write files when run). For each import of a
wardrl module, the module is imported and each imported name must exist on it.
"""
import ast
import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
roots = [ROOT / "outputs", ROOT / "scripts", ROOT / "tests", ROOT / "acceptance_tests", ROOT / "wardrl",
         ROOT / "NS-3 Simulation/src", ROOT / "NS-3 Simulation/scripts", ROOT / "NS-3 Simulation/tests"]
files = sorted({p for r in roots if r.exists() for p in r.rglob("*.py") if "__pycache__" not in p.parts})
checked, failures = 0, []
for f in files:
    try:
        tree = ast.parse(f.read_text(errors="replace"))
    except SyntaxError as e:
        failures.append({"file": str(f.relative_to(ROOT)), "error": f"SyntaxError {e}"})
        continue
    pkg = ".".join(f.relative_to(ROOT).with_suffix("").parts[:-1]) if f.is_relative_to(ROOT / "wardrl") else None
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if node.level and pkg:
                base = pkg.split(".")
                base = base[: len(base) - node.level + 1]
                mod = ".".join(base + ([mod] if mod else []))
            if not mod.startswith("wardrl"):
                continue
            try:
                m = importlib.import_module(mod)
            except Exception as e:
                failures.append({"file": str(f.relative_to(ROOT)), "module": mod, "error": f"{type(e).__name__}: {e}"})
                continue
            for a in node.names:
                checked += 1
                if a.name != "*" and not hasattr(m, a.name):
                    try:
                        importlib.import_module(f"{mod}.{a.name}")
                    except Exception:
                        failures.append({"file": str(f.relative_to(ROOT)), "module": mod, "name": a.name, "error": "missing"})
        elif isinstance(node, ast.Import):
            for a in node.names:
                if a.name.startswith("wardrl"):
                    checked += 1
                    try:
                        importlib.import_module(a.name)
                    except Exception as e:
                        failures.append({"file": str(f.relative_to(ROOT)), "module": a.name, "error": f"{type(e).__name__}: {e}"})
res = {"files_scanned": len(files), "imports_checked": checked, "failures": failures}
print(json.dumps(res, indent=2))
sys.exit(1 if failures else 0)
