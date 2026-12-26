"""F02: PROJECT_FILE_INVENTORY.csv from PRE_ORGANIZATION_SHA256SUMS.

Columns: path, size_bytes, file_type, purpose, sha256, status (active/historical/...),
dependency_references, packaging (which final packages A-E carry the file).
Reuses the classification rules of the consolidation inventory.
"""
import ast
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "outputs/mahdrl-consolidation-20261225"))
import build_inventory as bi  # noqa: E402

STATUS = {bi.CANON: "active", bi.SUPPORT: "active-support", bi.HIST: "historical", bi.DUP: "duplicate-or-obsolete",
          bi.EVID: "evidence", bi.EXT: "external"}
TYPES = {".py": "Python source", ".cc": "C++ source", ".cpp": "C++ source", ".h": "C/C++ header", ".hpp": "C++ header",
         ".c": "C source", ".ino": "Arduino sketch", ".json": "JSON data", ".jsonl": "JSON-lines log", ".csv": "CSV data",
         ".tsv": "TSV data", ".md": "Markdown document", ".txt": "text", ".docx": "Word document", ".pdf": "PDF",
         ".png": "PNG figure", ".svg": "SVG figure", ".jpg": "JPEG image", ".pt": "PyTorch checkpoint", ".pkl": "pickle state",
         ".npz": "NumPy archive", ".npy": "NumPy array", ".sh": "shell script", ".toml": "TOML config", ".yaml": "YAML config",
         ".yml": "YAML config", ".html": "HTML", ".css": "CSS", ".js": "JavaScript", ".gz": "gzip archive", ".zst": "zstd archive",
         ".tar": "tar archive", ".zip": "zip archive", ".elf": "firmware ELF", ".bin": "firmware binary", ".hex": "firmware hex",
         ".so": "shared library", ".log": "log", ".sqlite3": "SQLite database", ".conf": "config", ".resc": "Renode script",
         ".repl": "Renode platform", ".cmake": "CMake", ".overlay": "devicetree overlay", ".dts": "devicetree"}


def ftype(p):
    name = p.rsplit("/", 1)[-1]
    if name == "CMakeLists.txt":
        return "CMake"
    if "SHA256SUMS" in name:
        return "checksum manifest"
    suf = Path(name).suffix.lower()
    return TYPES.get(suf, suf.lstrip(".") or "file")


def purpose(p, cls, note):
    if note:
        return note
    if p.startswith("outputs/mahdrl-5hz-final-20261225/trained/"):
        return "final trained checkpoint or training log"
    if p.startswith("outputs/guided-experiments-10000/"):
        return "historical PPO 10,000-update campaign"
    if p.startswith("outputs/guided-experiments-500/"):
        return "historical PPO 500-update campaign"
    if p.startswith("NS-3 Simulation/src/"):
        return "ns-3 integration source"
    if p.startswith("outputs/environment-restoration/"):
        return "copied ns-3.44 source and build used to restore the environment"
    if p.startswith("outputs/"):
        return "experiment output (" + p.split("/")[1] + ")"
    if p.startswith("tests/"):
        return "regression test"
    if p.startswith("scripts/"):
        return "execution or helper script"
    if p.startswith("configs/"):
        return "configuration"
    if p.startswith("docs/"):
        return "documentation"
    return cls.replace("_", " ")


def py_imports(path):
    try:
        tree = ast.parse(path.read_text(errors="replace"))
    except Exception:
        return ""
    mods = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names if a.name.split(".")[0] in ("wardrl", "hospital_ns3")}
        elif isinstance(n, ast.ImportFrom) and n.module and n.module.split(".")[0] in ("wardrl", "hospital_ns3"):
            mods.add(n.module)
    return ";".join(sorted(mods))


def deps(p):
    f = ROOT / p
    if p.endswith(".py") and not p.startswith(("outputs/environment-restoration/", "NS-3 Simulation/vendor/")):
        return py_imports(f)
    if p.endswith(".pt") and "mahdrl-5hz-final" in p:
        return "loaded by wardrl.mahdrl.checkpoints.load_controller (wardrl.version4.mahdrl_ddm_v4)"
    if p.endswith(".pt") and "guided-experiments" in p:
        return "loaded by wardrl.hospital.final_evaluation.load_model"
    if p == "configs/mahdrl/hospital.json":
        return "wardrl.mahdrl.config.CANONICAL_CONFIG"
    if p.startswith("wardrl/mahdrl/web/"):
        return "served by wardrl.mahdrl.web_api"
    return ""


def packaging(p, cls):
    pk = set()
    if cls in (bi.CANON, bi.SUPPORT) and not p.startswith(("PHYSICAL_HARDWARE_VERIFICATION/builds/",)):
        pk |= {"A", "D"}
    if p.startswith(("NS-3 Simulation/src/", "NS-3 Simulation/scripts/", "NS-3 Simulation/tests/", "NS-3 Simulation/CMakeLists.txt")):
        pk |= {"A", "D"}
    if p.startswith(("wardrl/",)) and p.endswith((".py", ".html", ".css", ".js")):
        pk |= {"A", "D"}
    if p.startswith(("outputs/mahdrl-final-gap0093-20261225/", "outputs/mahdrl-5hz-final-20261225/")):
        pk |= {"A", "C"}
    if cls == bi.EVID or p.startswith(("outputs/", "runs/", "archive/")) or p.endswith(".pt"):
        pk.add("C")
    if p.startswith("docs/MAHDRL_") or p == "README.md":
        pk |= {"A", "B", "D", "E"}
    if cls == bi.EXT:
        pk.discard("A"); pk.discard("D")
    return "".join(sorted(pk)) or "-"


def main():
    rows = []
    for line in (ROOT / "delivery/finalization/PRE_ORGANIZATION_SHA256SUMS").read_text().splitlines():
        h, p = line.split("  ", 1)
        p = p.removeprefix("./")
        cls, note = bi.classify(p)
        f = ROOT / p
        rows.append([p, f.stat().st_size if f.exists() else "", ftype(p), purpose(p, cls, note), h, STATUS[cls], cls,
                     bi.stage_of(p), deps(p), packaging(p, cls)])
    for d, cls, note in bi.EXCLUDED_DIRS + [("**/__pycache__", bi.DUP, "Python bytecode caches"),
                                            ("delivery/finalization", bi.SUPPORT, "this finalization run (hashed at the end)")]:
        rows.append([d + "/", "", "directory", note, "", STATUS[cls], cls, "project-wide", "", "excluded"])
    with open(ROOT / "delivery/finalization/PROJECT_FILE_INVENTORY.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["path", "size_bytes", "file_type", "purpose", "sha256", "status", "classification", "stage",
                    "dependency_references", "packages"])
        w.writerows(rows)
    print(len(rows))


main()
