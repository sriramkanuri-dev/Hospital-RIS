"""F11: build the five final packages in delivery/final-packages/.

  A  MAHDRL_Complete_Project.tar.gz      runnable project
  B  MAHDRL_Professor_Handover.zip       academic review set
  C  MAHDRL_Research_Evidence.tar.zst    all research evidence (split into 4 GiB parts)
  D  MAHDRL_Source_Code.tar.gz           clean source distribution
  E  MAHDRL_Final_Documentation.zip      documents only

Never deletes or changes anything in the project; it only reads files and writes into
delivery/final-packages/. Excluded everywhere: virtual environments and interpreters, caches,
git metadata, credential/agent folders (.aws, .codex, .agents), local run pointers, runs/ (holds
a private notification URL), third-party SDK toolchains, earlier archives and these packages.

Run:  .venv/bin/python -I delivery/finalization/build_packages.py [A B D E]   (C: --evidence)
"""
import csv
import fnmatch
import gzip
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "delivery/final-packages"
STAGE = ROOT / "delivery/final-packages/.staging-lists"
PREFIX = "MAHDRL"

EX_DIRS = {".venv", ".venv.broken-cachyos-20261222", ".project-python", ".git", ".aws", ".codex", ".agents",
           ".pytest_cache", "__pycache__", ".uv-cache", ".mypy_cache", ".ruff_cache", "wardrl.egg-info",
           ".dynamic-icu-run", ".dynamic-icu-peak-run", ".dynamic-icu-policy-run", ".dynamic-icu-residual-run",
           ".sequential-completion-run"}
EX_PATHS = {"runs", "delivery/dist", "delivery/final-packages", "PHYSICAL_HARDWARE_VERIFICATION/toolchains", "reproduction-outputs"}
EX_FILES = ["*.pyc", "*.pyo", ".env", ".env.*", "*.pem", "*.key", "*.pfx", "*.p12", "credentials.json"]

ROOT_FILES_ALL = sorted(p.name for p in ROOT.iterdir() if p.is_file() and not any(fnmatch.fnmatch(p.name, x) for x in EX_FILES))


def walk(rel, extra_ex=()):
    base = ROOT / rel
    if base.is_file():
        yield rel
        return
    for dp, dns, fns in os.walk(base):
        rdp = os.path.relpath(dp, ROOT)
        dns[:] = sorted(d for d in dns if d not in EX_DIRS and os.path.normpath(os.path.join(rdp, d)) not in EX_PATHS
                        and not any(fnmatch.fnmatch(os.path.normpath(os.path.join(rdp, d)), x) for x in extra_ex))
        for f in sorted(fns):
            r = os.path.normpath(os.path.join(rdp, f))
            if any(fnmatch.fnmatch(f, x) for x in EX_FILES) or any(fnmatch.fnmatch(r, x) for x in extra_ex):
                continue
            if os.path.islink(os.path.join(dp, f)) and not os.path.exists(os.path.join(dp, f)):
                continue
            yield r


FINAL_OUTPUTS = ["outputs/mahdrl-final-gap0093-20261225", "outputs/mahdrl-5hz-final-20261225",
                 "outputs/mahdrl-final-precision-20261225", "outputs/mahdrl-final-figures-20261226",
                 "outputs/mahdrl-consolidation-20261225", "outputs/mahdrl-energy-neutrality-final-20261225"]
TEST_OUTPUTS = ["outputs/final-research/deployment-config.json", "outputs/final-research/training-joint/summary.json",
                "outputs/final-research/training-stabilized/joint-s341", "outputs/guided-experiments-10000/icu-110-candidate/best.pt",
                "outputs/guided-experiments-10000/icu-110-candidate/completion.json", "outputs/guided-experiments-10000/icu-110-candidate/update-00010000.pt",
                "outputs/guided-experiments-10000/icu-110-candidate/candidates/full-actions-lr1e-4-seed42301/update-00000500.pt", "outputs/guided-experiments-500", "outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/dynamic-20261214/config",
                "outputs/dqn-ddm-correction-20261224/trained-150ep-doubleq/mahdrl-ddm"]
SOURCE_DIRS = ["wardrl", "configs", "scripts", "tests", "acceptance_tests", "website", "simulation", "hardware", "audit", "validation", "automation"]
HW_SOURCE = ["PHYSICAL_HARDWARE_VERIFICATION/" + d for d in ("zephyr_apps", "emulation", "host_emu", "bench", "firmware")] + \
            ["PHYSICAL_HARDWARE_VERIFICATION/FINAL_HARDWARE_VERIFICATION_REPORT.md", "PHYSICAL_HARDWARE_VERIFICATION/BUILD_SHA256SUMS",
             "PHYSICAL_HARDWARE_VERIFICATION/SHA256SUMS"]
SKETCH_SRC_EX = ["PHYSICAL_HARDWARE_VERIFICATION/build_sketches/*/build", "PHYSICAL_HARDWARE_VERIFICATION/build_sketches/*/build/*"]
NS3_SRC = "NS-3 Simulation"
FINAL_DOCS = ["docs/MAHDRL_Complete_Project_Report.docx", "docs/MAHDRL_Complete_Project_Report.pdf",
              "docs/MAHDRL_IEEE_Research_Paper.docx", "docs/MAHDRL_IEEE_Research_Paper.pdf", "docs/MAHDRL_TECHNICAL_DOCUMENTATION.md"]
SOURCE_ROOT = ["README.md", "LICENSE", "AGENTS.md", "pyproject.toml", "requirements.lock.txt", "requirements.lock.historical-cu124.txt"]


def files_A():
    # root files, without local run pointers (.dynamic-icu-*-run, .sequential-completion-run); the earlier
    # MAHDRL_Project_Work_Done_and_Results.docx stays because the frozen evidence manifest hashes it
    out = [f for f in ROOT_FILES_ALL if not (f.startswith(".") and f != ".gitignore")]
    for d in SOURCE_DIRS + ["docs", "figures", "models", "results", "archive", "delivery"] + FINAL_OUTPUTS + TEST_OUTPUTS + HW_SOURCE:
        out += list(walk(d))
    out += list(walk("PHYSICAL_HARDWARE_VERIFICATION/build_sketches", SKETCH_SRC_EX))
    out += list(walk(NS3_SRC))
    return out


def files_D():
    out = list(SOURCE_ROOT)
    for d in SOURCE_DIRS + HW_SOURCE:
        out += list(walk(d))
    out += list(walk("PHYSICAL_HARDWARE_VERIFICATION/build_sketches", SKETCH_SRC_EX))
    out += list(walk(NS3_SRC, ["NS-3 Simulation/results", "NS-3 Simulation/results/*", "NS-3 Simulation/build", "NS-3 Simulation/build/*",
                               "NS-3 Simulation/graphs", "NS-3 Simulation/graphs/*", "NS-3 Simulation/*.docx"]))
    return out


B_FILES = FINAL_DOCS + ["README.md", "MAHDRL_FINAL_STATUS.csv", "MAHDRL_FINAL_ACCEPTANCE_AUDIT.md", "MAHDRL_UNIFIED_ARCHITECTURE.md",
                        "delivery/MAHDRL_MASTER_HANDOVER.txt", "delivery/finalization/TOOLS_AND_VERSIONS.csv",
                        "delivery/finalization/RESEARCH_RESULTS_SUMMARY.csv", "delivery/finalization/FIGURE_INDEX.csv",
                        "delivery/finalization/REFERENCE_VERIFICATION.csv", "delivery/finalization/IEEE_CLAIM_EVIDENCE_MAP.csv",
                        "outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json", "configs/mahdrl/hospital.json",
                        "figures/FIGURE_INDEX.csv"] + sorted(str(p.relative_to(ROOT)) for p in (ROOT / "figures").glob("fig*.png")) + \
          sorted(str(p.relative_to(ROOT)) for p in (ROOT / "figures").glob("fig*.jpg"))
E_FILES = FINAL_DOCS + ["README.md", "delivery/finalization/RESEARCH_RESULTS_SUMMARY.csv", "figures/FIGURE_INDEX.csv"]

QUICK = """MAHDRL professor handover - quick start
=========================================
Read first:   docs/MAHDRL_Complete_Project_Report.pdf  (12 pages)
Paper:        docs/MAHDRL_IEEE_Research_Paper.pdf
Details:      docs/MAHDRL_TECHNICAL_DOCUMENTATION.md   (36 chapters; installation ch. 5, reproduction ch. 29)
Scorecard:    MAHDRL_FINAL_STATUS.csv (frozen audit) and chapter 33 of the technical documentation (reconciled)
Results:      outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json; summary with sources in
              delivery/finalization/RESEARCH_RESULTS_SUMMARY.csv
Architecture: MAHDRL_UNIFIED_ARCHITECTURE.md, configs/mahdrl/hospital.json
Tools:        delivery/finalization/TOOLS_AND_VERSIONS.csv

Running the project needs MAHDRL_Complete_Project.tar.gz (this zip holds documents and results only):
  mkdir mahdrl && tar -xzf MAHDRL_Complete_Project.tar.gz -C mahdrl && cd mahdrl
  scripts/setup_linux.sh            # Python 3.11 venv with pinned packages (needs uv and network)
  scripts/mahdrl doctor             # "status": "OK"
  scripts/mahdrl compare            # final results table
  scripts/start-mahdrl-web.sh       # website at http://127.0.0.1:8510 (local only)
  scripts/mahdrl evaluate --out runs/repro    # re-run the final protocol (about 6 minutes on 16 threads)
  scripts/run-tests.sh              # 345 regression tests
Tested only on CachyOS Linux. All results are simulation; physical hardware is NOT VERIFIED.
"""
D_REQUIRED = """MAHDRL source distribution - what is not included
==================================================
This package holds source code, configuration, scripts, tests, firmware and website sources only.
To run the final controllers and reproduce results you also need, from MAHDRL_Complete_Project.tar.gz
(or MAHDRL_Research_Evidence.tar.zst):
  outputs/mahdrl-5hz-final-20261225/trained/        final checkpoints (5 algorithms x 3 seeds), required by
                                                    mahdrl simulate/evaluate, the website and `mahdrl doctor`
  outputs/mahdrl-final-gap0093-20261225/            frozen final evidence (checked by `mahdrl doctor`, read by
                                                    `mahdrl compare` and the website results panel)
  outputs/mahdrl-final-precision-20261225/          30 s physical-bound diagnosis
  outputs/final-research/, outputs/guided-experiments-*/, outputs/dqn-ddm-correction-20261224/
                                                    historical checkpoints used by some regression tests
Without them, those tests fail or skip and `mahdrl doctor` reports missing checkpoints.
External (not packaged): Python packages (requirements.lock.txt), ns-3 3.44 build, Zephyr/ESP32 toolchains.
"""


def sha_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def manifest_bytes(files):
    return "".join(f"{sha_file(ROOT / f)}  {f}\n" for f in files).encode()


def add_bytes_tar(tf, name, data):
    ti = tarfile.TarInfo(name); ti.size = len(data); ti.mtime = int(time.time()); ti.mode = 0o644
    tf.addfile(ti, io.BytesIO(data))


def build_tar(name, files, extra):
    path = OUT / name
    with tarfile.open(path, "w:gz", compresslevel=6) as tf:
        for f in files:
            tf.add(ROOT / f, arcname=f"{PREFIX}/{f}", recursive=False)
        for n, data in extra.items():
            add_bytes_tar(tf, f"{PREFIX}/{n}", data)
    return path


def build_zip(name, files, extra):
    path = OUT / name
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for f in files:
            z.write(ROOT / f, arcname=f"{PREFIX}/{f}")
        for n, data in extra.items():
            z.writestr(f"{PREFIX}/{n}", data)
    return path


def uniq(files):
    seen, out = set(), []
    for f in files:
        if f not in seen and (ROOT / f).exists():
            seen.add(f); out.append(f)
    return out


def main(which):
    OUT.mkdir(parents=True, exist_ok=True); STAGE.mkdir(exist_ok=True)
    plan = {"A": ("MAHDRL_Complete_Project.tar.gz", files_A, "tar"),
            "B": ("MAHDRL_Professor_Handover.zip", lambda: B_FILES, "zip"),
            "D": ("MAHDRL_Source_Code.tar.gz", files_D, "tar"),
            "E": ("MAHDRL_Final_Documentation.zip", lambda: E_FILES, "zip")}
    for k in which:
        name, fn, kind = plan[k]
        files = uniq(fn())
        missing = [f for f in fn() if not (ROOT / f).exists()]
        extra = {"PACKAGE_SHA256SUMS": manifest_bytes(files)}
        if k == "B":
            extra["QUICK_START.txt"] = QUICK.encode()
        if k == "D":
            extra["REQUIRED_ARTIFACTS.txt"] = D_REQUIRED.encode()
        (STAGE / f"{k}.files.txt").write_text("\n".join(files) + "\n")
        t0 = time.time()
        p = (build_tar if kind == "tar" else build_zip)(name, files, extra)
        print(json.dumps({"package": k, "file": name, "files": len(files) + len(extra), "missing_requested": missing,
                          "raw_bytes": sum((ROOT / f).stat().st_size for f in files), "bytes": p.stat().st_size,
                          "seconds": round(time.time() - t0, 1)}))


def evidence():
    """Package C: everything except the global exclusions, as tar | zstd | split (4 GiB parts)."""
    OUT.mkdir(parents=True, exist_ok=True); STAGE.mkdir(exist_ok=True)
    top = sorted(p.name for p in ROOT.iterdir())
    files = []
    for t in top:
        if t in EX_DIRS or t in EX_PATHS or any(fnmatch.fnmatch(t, x) for x in EX_FILES):
            continue
        files += list(walk(t))
    files = uniq(files)
    lst = STAGE / "C.files.txt"
    lst.write_text("\n".join(files) + "\n")
    raw = sum((ROOT / f).stat().st_size for f in files)
    print(json.dumps({"package": "C", "files": len(files), "raw_bytes": raw}), flush=True)
    part_prefix = OUT / "MAHDRL_Research_Evidence.tar.zst.part-"
    cmd = (f"tar -C {sh(ROOT)} --transform 's,^,{PREFIX}/,' --no-recursion -cf - -T {sh(lst)} "
           f"| zstd -T0 -6 -q -c | split -b 4G -d -a 2 - {sh(part_prefix)}")
    t0 = time.time()
    subprocess.run(["bash", "-o", "pipefail", "-c", cmd], check=True)
    parts = sorted(OUT.glob("MAHDRL_Research_Evidence.tar.zst.part-*"))
    print(json.dumps({"package": "C", "parts": [p.name for p in parts], "bytes": sum(p.stat().st_size for p in parts),
                      "seconds": round(time.time() - t0, 1)}))


def sh(p):
    return "'" + str(p).replace("'", "'\\''") + "'"


if __name__ == "__main__":
    if "--evidence" in sys.argv:
        evidence()
    else:
        main([a for a in sys.argv[1:] if a in "ABDE"] or ["A", "D", "E"])
