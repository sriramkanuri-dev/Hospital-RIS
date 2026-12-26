"""Build MAHDRL_FILE_INVENTORY.csv from the pre- and post-consolidation SHA-256 manifests.

Every hashed file gets: path, size, pre/post SHA-256, change state, classification,
development stage and a short note. Directory-level rows record the excluded external
environments and toolchains (listed, not hashed file by file).
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent

CANON = "canonical_active_implementation"
SUPPORT = "required_supporting_dependency"
HIST = "historical_research_implementation"
DUP = "duplicate_or_obsolete"
EVID = "generated_research_evidence"
EXT = "external_dependency"

FINAL_CHAIN = ("outputs/mahdrl-", "outputs/version4-20261225")
STAGE_A = ("outputs/guided-experiments", "outputs/final-research", "outputs/issue", "outputs/task", "outputs/ns3-",
           "outputs/training-", "outputs/retraining-", "outputs/preliminary-", "outputs/dqn-", "outputs/ai-baselines",
           "outputs/corrective-engineering", "outputs/failure-diagnosis", "outputs/environment-restoration",
           "outputs/hospital-ris-mahdrl-final-improvements")
STAGE_B = ("outputs/v2-", "outputs/version2-")
STAGE_C = ("outputs/version3-", "outputs/v3-")


def read_manifest(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text().splitlines():
        if line.strip():
            digest, rel = line.split(maxsplit=1)
            out[rel.strip().removeprefix("./")] = digest
    return out


def stage_of(p: str) -> str:
    if p.startswith("outputs/mahdrl-consolidation-20261225"):
        return "consolidation"
    if p.startswith(FINAL_CHAIN) or p.startswith(("wardrl/version4/", "configs/version4/", "wardrl/mahdrl/", "configs/mahdrl/")):
        return "final (internal stage D: BLE + physical dual-RIS + hybrid MAHDRL-DDM)"
    if p.startswith(STAGE_C) or p.startswith(("wardrl/version3/", "configs/version3/", "hardware/version3/")):
        return "internal stage C: BLE + RF harvesting, lookup-table RIS"
    if p.startswith(STAGE_B) or p.startswith("configs/version2/"):
        return "internal stage B: dual-RIS ICU Wi-Fi, residual MAHDRL"
    if p.startswith(STAGE_A) or p.startswith(("wardrl/hospital/", "NS-3 Simulation/", "wardrl/research/")):
        return "internal stage A: single-RIS Wi-Fi hospital, hierarchical PPO"
    if p.startswith("wardrl/") and p.count("/") == 1:
        return "internal stage 0: single-ward simulator"
    return "project-wide"


def classify(p: str) -> tuple[str, str]:
    name = p.rsplit("/", 1)[-1]
    if p.startswith(("wardrl/version4/", "wardrl/mahdrl/", "configs/mahdrl/")) or p in (
            "wardrl/cli.py", "scripts/mahdrl", "configs/version4/hospital_v4_5charger.json"):
        note = "frozen final implementation (checksum-protected)" if p.startswith("wardrl/version4/") else ""
        if p == "configs/version4/hospital_v4_5charger.json":
            note = "final evaluated configuration (frozen); canonical copy is configs/mahdrl/hospital.json"
        return CANON, note
    if p.startswith("tests/") or p.startswith("acceptance_tests/"):
        return SUPPORT, "regression suite"
    if p in ("pyproject.toml", "requirements.lock.txt", "scripts/run-tests.sh", "wardrl/__init__.py", "AGENTS.md",
             "README.md", "HANDOVER.md", "FILE_INDEX.md", ".gitignore") or p.startswith("docs/mahdrl/"):
        return SUPPORT, ""
    if p.startswith("MAHDRL_") and p.endswith((".md", ".csv", ".txt")) and "CONSOLIDATION" in p or p in (
            "MAHDRL_UNIFIED_ARCHITECTURE.md", "MAHDRL_HISTORICAL_EVIDENCE_INDEX.md", "MAHDRL_EQUIVALENCE_VERIFICATION.md",
            "MAHDRL_WEBSITE_COMPATIBILITY_AUDIT.md", "MAHDRL_FINAL_DIRECTORY_TREE.txt", "MAHDRL_FILE_INVENTORY.csv",
            "MAHDRL_CONSOLIDATION_SHA256SUMS"):
        return SUPPORT, "consolidation deliverable"
    if "/" not in p and (name.startswith(".dynamic-") or name == ".sequential-completion-run"):
        return EVID, "run-marker file left by an earlier automated run"
    if p.startswith("NS-3 Simulation/vendor/"):
        return EXT, "vendored third-party source"
    if p.startswith("PHYSICAL_HARDWARE_VERIFICATION/builds/") or p.startswith("PHYSICAL_HARDWARE_VERIFICATION/build_sketches/"):
        return EVID, "firmware build artefacts"
    if p.startswith("PHYSICAL_HARDWARE_VERIFICATION/"):
        return SUPPORT, "firmware, emulation and bench tooling"
    if p.startswith("hardware/"):
        return SUPPORT, "firmware sources"
    if p.startswith("NS-3 Simulation/web/"):
        return DUP, "diverged copy of wardrl/hospital/web with ns-3 replay additions; kept"
    if p.startswith(("NS-3 Simulation/results/", "NS-3 Simulation/graphs/", "NS-3 Simulation/build/")):
        return EVID, "ns-3 results or built simulator"
    if p.startswith("wardrl/hospital/web/") or p == "wardrl/hospital/api.py":
        return HIST, "website (stage A simulator); see MAHDRL_WEBSITE_COMPATIBILITY_AUDIT.md"
    if p.startswith("automation/"):
        return HIST, "overnight automation / MAHDRL Supervisor (not modified)"
    if p.startswith("wardrl.egg-info/"):
        return DUP, "stale setuptools metadata; the active install is the editable finder in .venv"
    if p.startswith("archive/"):
        return DUP, "archived superseded copy"
    if p.startswith(("outputs/", "runs/", "validation/")) or p.endswith((".docx", ".csv")) and "/" not in p:
        return EVID, ""
    if "/" not in p and name.endswith(".md"):
        return EVID, "historical or final report"
    if p.startswith(("wardrl/", "configs/", "scripts/", "NS-3 Simulation/", "audit/")):
        return HIST, ""
    if p.startswith("docs/"):
        return EVID, "historical documentation"
    return SUPPORT, ""


EXCLUDED_DIRS = [
    (".venv", EXT, "Python 3.11 project environment (CPU-only PyTorch)"),
    (".venv.broken-cachyos-20261222", DUP, "broken earlier environment, kept untouched"),
    (".project-python", EXT, "project-local Python interpreter"),
    ("PHYSICAL_HARDWARE_VERIFICATION/toolchains", EXT, "Zephyr SDK, ESP32 and Arm toolchains (7.6 GB)"),
    (".git", EXT, "git repository metadata"),
]


def main() -> None:
    pre = read_manifest(HERE / "pre_consolidation_SHA256SUMS")
    post_path = HERE / "post_consolidation_SHA256SUMS"
    post = read_manifest(post_path) if post_path.exists() else dict(pre)
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "MAHDRL_FILE_INVENTORY.csv"
    rows = []
    for p in sorted(set(pre) | set(post)):
        if p.startswith("outputs/mahdrl-consolidation-20261225/") or p in ("MAHDRL_FILE_INVENTORY.csv", "MAHDRL_CONSOLIDATION_SHA256SUMS"):
            continue
        a, b = pre.get(p, ""), post.get(p, "")
        state = "unchanged" if a == b else ("added" if not a else ("removed" if not b else "modified"))
        cls, note = classify(p)
        f = ROOT / p
        size = f.stat().st_size if f.exists() else ""
        rows.append([p, size, a, b, state, cls, stage_of(p), note])
    for d, cls, note in EXCLUDED_DIRS:
        rows.append([d + "/", "", "", "", "listed_not_hashed", cls, "project-wide", note])
    with out.open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["path", "size_bytes", "sha256_pre", "sha256_post", "state", "classification", "stage", "note"])
        w.writerows(rows)
    counts: dict[str, int] = {}
    for r in rows:
        counts[r[4]] = counts.get(r[4], 0) + 1
    print(out, len(rows), counts)


if __name__ == "__main__":
    main()
