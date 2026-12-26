"""Selective, dependency-aware export of the MAHDRL research archive into this lightweight project.

Reads (never writes) the original archive and copies the selected files here. It starts from the file list of the
verified complete-project package (delivery/final-packages/.staging-lists/A.files.txt in the original archive) and
applies the exclusion rules below. Every file is recorded in delivery/EXPORT_MANIFEST.csv as included or excluded,
with the rule that decided it.

    python3 delivery/export_from_original.py <original-archive-root>
"""
import csv
import fnmatch
import hashlib
import os
import shutil
import sys
from pathlib import Path

DEST = Path(__file__).resolve().parents[1]
SRC = Path(sys.argv[1]).expanduser().resolve()
GRAPH_EXT = (".png", ".jpg", ".jpeg", ".pdf", ".svg", ".gif")
WEB_ASSETS = ("wardrl/mahdrl/web/",)

# (pattern, category, reason) - first match wins; fnmatch on the relative path
EXCLUDE = [
    ("docs/*.pdf", "duplicate document copies", "PDF copies of the two Word documents (render from the DOCX when needed)"),
    ("archive/*", "historical backup archives", "archived reports, superseded Word documents and documentation tarball stay in the original archive"),
    ("NS-3 Simulation/vendor/ns-3.44.tar.gz", "downloaded dependency", "upstream ns-3.44 tarball; scripts/install_external_tools.sh downloads and checks it"),
    ("NS-3 Simulation/vendor/ns-3.44-src/build/*", "rebuildable build output", "ns-3 build tree; rebuilt by NS-3 Simulation/scripts/build_ns3.sh"),
    ("NS-3 Simulation/vendor/ns-3.44-src/cmake-cache/*", "rebuildable build output", "ns-3 CMake cache"),
    ("*/__pycache__/*", "Python cache", "bytecode cache"),
    ("PHYSICAL_HARDWARE_VERIFICATION/toolchains/*", "downloaded SDK", "Arduino CLI + ESP32 core, Zephyr SDK and workspace, Renode; installed by PHYSICAL_HARDWARE_VERIFICATION/install_toolchains.sh"),
    ("PHYSICAL_HARDWARE_VERIFICATION/builds/zephyr_*/*", "redundant build artifact", "Zephyr/CMake build tree; rebuilt by west build (see PHYSICAL_HARDWARE_VERIFICATION/REPRODUCE.md)"),
    ("PHYSICAL_HARDWARE_VERIFICATION/build_sketches/*/build/*", "compiled firmware", "Arduino build output; rebuilt by arduino-cli"),
    ("hardware/*/build/*", "compiled firmware", "Arduino build output; rebuilt by arduino-cli"),
    ("NS-3 Simulation/*.docx", "superseded Word documents", "earlier ns-3 user guide and smoke-test reports"),
    ("delivery/final-packages/*", "previous delivery packages", "compressed packages of the original archive"),
    ("delivery/dist/*", "previous delivery packages", "earlier frozen archive"),
]


def protected_paths(files):
    """Files hashed by a SHA256SUMS manifest inside the export: kept byte-for-byte even if they are images."""
    prot = set()
    for f in files:
        if os.path.basename(f) == "SHA256SUMS":
            base = os.path.dirname(f)
            for line in (SRC / f).read_text(errors="replace").splitlines():
                if "  " not in line:
                    continue
                p = line.split("  ", 1)[1].strip()
                p = p[2:] if p.startswith("./") else p
                for cand in (os.path.normpath(os.path.join(base, p)), os.path.normpath(p)):
                    prot.add(cand)
    return prot


BINARY_EXT = (".so", ".bin", ".elf", ".map", ".a", ".o", ".obj", ".hex")
LOCAL = {"README.md", "HANDOVER.md", "docs/MAHDRL_TECHNICAL_DOCUMENTATION.md", "results/RESULTS_INDEX.csv"}


def decide(f, prot):
    low = f.lower()
    if f.startswith("NS-3 Simulation/build/"):
        if low.endswith(BINARY_EXT) or os.path.basename(f).startswith("hospital-ns3"):
            return False, "rebuildable binary", "hospital-ns3 executable or patched ns-3 library; rebuilt by NS-3 Simulation/scripts/build_ns3.sh"
        return True, "ns-3 source modifications and build records", "patches, patched sources, manifests, checksums and build logs"
    if f.startswith("PHYSICAL_HARDWARE_VERIFICATION/builds/") and not f.startswith("PHYSICAL_HARDWARE_VERIFICATION/builds/zephyr_"):
        if low.endswith(BINARY_EXT):
            return False, "compiled firmware", "Arduino-built firmware image; rebuilt by arduino-cli; its recorded checksum is in BUILD_SHA256SUMS"
        return True, "firmware verification results", "build log"
    CANON = "outputs/environment-restoration/ns3-clean-copied-source-20261223T/"
    if f.startswith(CANON):
        if f.startswith(CANON + "source/build/") or f == CANON + "hospital-ns3-clean":
            return False, "rebuildable build output", "ns-3 build tree or simulator binary of the canonical source; rebuilt as in its REPRODUCE.md"
        if f.startswith(CANON + "source/"):
            return True, "canonical patched ns-3.44 source", "ns-3.44 with the two hospital Wi-Fi recovery patches; NS-3 Simulation/scripts/build_ns3.sh builds against it"
        return True, "ns-3 source modifications and build records", "recovery patches, build logs, REPRODUCE.md and the 110-patient smoke result"
    if f.startswith("NS-3 Simulation/vendor/ns-3.44-src/") and not f.startswith(("NS-3 Simulation/vendor/ns-3.44-src/build/", "NS-3 Simulation/vendor/ns-3.44-src/cmake-cache/")):
        return True, "third-party ns-3.44 source (unchanged)", "complete upstream source tree, including its documentation and test-reference files"
    if f.startswith("NS-3 Simulation/") and low.endswith(".docx"):
        return True, "ns-3 user guide and verification reports", "ns-3 setup guide and smoke-test reports"
    if "/runs/browser/" in f:
        return True, "verification screenshots", "website smoke-test screenshots (evidence, not research graphs)"
    for pat, cat, why in EXCLUDE:
        if fnmatch.fnmatch(f, pat):
            return False, cat, why
    if low.endswith(GRAPH_EXT) and not f.startswith(WEB_ASSETS) and f not in prot and not f.startswith("figures/"):
        return False, "duplicate graph format", "standalone graph image; its SVG version is in figures/ (see delivery/FIGURE_INDEX.csv)"
    if f.startswith("figures/") and low.endswith((".png", ".jpg", ".jpeg")):
        return False, "duplicate graph format", "PNG/JPG of a figure whose SVG is in figures/"
    if low.endswith(".docx") and f not in prot and f not in ("docs/MAHDRL_Complete_Project_Report.docx", "docs/MAHDRL_IEEE_Research_Paper.docx"):
        return False, "superseded Word documents", "not one of the two final documents"
    if f.startswith(("docs/storage-audit/", "docs/SMOKE_TEST_REPORT.md", "docs/FINAL_RESEARCH_REPORT.md", "docs/FAILURE_TRACKER.csv")):
        return False, "historical documentation", "stage A documentation kept in the original archive; docs/ holds only the three final documents"
    if f in prot and low.endswith((".png", ".jpg", ".pdf", ".docx")):
        return True, "checksum-protected evidence", "hashed by a SHA256SUMS manifest; kept unchanged so the manifest verifies"
    return True, category(f), ""


def category(f):
    for pre, cat in (("wardrl/", "source"), ("configs/", "configuration"), ("scripts/", "scripts"), ("tests/", "regression tests and fixtures"),
                     ("acceptance_tests/", "regression tests and fixtures"), ("outputs/", "research results and checkpoints"), ("docs/", "documentation"),
                     ("figures/", "figures"), ("NS-3 Simulation/", "ns-3 source and integration"), ("PHYSICAL_HARDWARE_VERIFICATION/", "firmware source"),
                     ("hardware/", "firmware source"), ("delivery/", "verification records"), ("models/", "indexes"), ("results/", "indexes")):
        if f.startswith(pre):
            return cat
    return "project files"


def main():
    files = [l for l in (SRC / "delivery/final-packages/.staging-lists/A.files.txt").read_text().splitlines() if l]
    # final-stage development evidence (25-26 Dec 2026): how the final controller and safeguards were reached
    extra = sorted(str(p.relative_to(SRC)) for d in sorted((SRC / "outputs").glob("mahdrl-*")) + [SRC / "outputs/version4-20261225"]
                   for p in d.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    # complete project-specific ns-3 simulator and hardware verification framework (exclusions applied in decide())
    for d in ("NS-3 Simulation", "PHYSICAL_HARDWARE_VERIFICATION", "hardware", "outputs/environment-restoration/ns3-clean-copied-source-20261223T"):
        for dp, dns, fns in os.walk(SRC / d):
            if os.path.relpath(dp, SRC).startswith("PHYSICAL_HARDWARE_VERIFICATION/toolchains"):
                extra.append(os.path.relpath(dp, SRC) + "/(toolchain tree, " + str(sum(len(x[2]) for x in os.walk(dp))) + " files)")
                dns[:] = []
                continue
            extra += [os.path.relpath(os.path.join(dp, x), SRC) for x in fns]
    files = list(dict.fromkeys(files + extra))
    prot = protected_paths(files)
    rows, n_in, b_in = [], 0, 0
    for f in files:
        keep, cat, why = decide(f, prot)
        s = SRC / f
        if not os.path.lexists(s):
            rows.append({"path": f, "decision": "excluded", "category": "downloaded SDK", "bytes": 0, "reason": "toolchain installation (not copied file by file)"})
            continue
        size = s.lstat().st_size
        if keep:
            d = DEST / f
            d.parent.mkdir(parents=True, exist_ok=True)
            if f in LOCAL and d.exists():
                cat, why = "documentation (adapted for this distribution)", "rewritten for the lightweight distribution; the original is unchanged in the research archive"
            else:
                shutil.copy2(s, d)  # copies the target of a symlink as a regular file: no symlinks in this project
            if s.is_symlink():
                why = (why + "; " if why else "") + "symlink in the archive, copied as a regular file"
            n_in += 1; b_in += size
        rows.append({"path": f, "decision": "included" if keep else "excluded", "category": cat, "bytes": size, "reason": why})
    with open(DEST / "delivery/EXPORT_MANIFEST.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, ["path", "decision", "category", "bytes", "reason"]); w.writeheader(); w.writerows(rows)
    print(f"included {n_in} files ({b_in / 1e6:.1f} MB); excluded {len(rows) - n_in}")


if __name__ == "__main__":
    main()
