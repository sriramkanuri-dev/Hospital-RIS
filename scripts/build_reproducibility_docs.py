#!/usr/bin/env python3
"""Build the four reproducibility DOCX guides in docs/ from the experiment catalogue.

  python scripts/build_reproducibility_docs.py                  # writes docs/*.docx
  python scripts/build_reproducibility_docs.py --output-dir /tmp/docs

The results index lists result folders found under outputs/ on the machine
that runs it, so build it on the machine that holds the research results.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from reproduction_catalog import EXPERIMENTS, GRAPHS, ICU_CAND, T9DIR, T10DIR  # noqa: E402

REPO = "https://github.com/sriramkanuri-dev/Hospital-RIS.git"
BRANCH = "source-only-migration"
TODAY = dt.date.today().isoformat()
STATUS_TEXT = {
    "verified": "Verified historically: recorded result exists; command taken from project scripts/records.",
    "partial": "Partially verified: result recorded; some parameters reconstructed from the result's protocol block.",
    "failed-target": "Runs and is recorded, but the research target was NOT met.",
    "modeled-only": "MODELED ONLY: no packet-level (ns-3) validation exists.",
    "training": "Long training campaign: reproducible, not re-run during the migration.",
}


# ----------------------------------------------------------------- helpers
class Doc:
    def __init__(self, title: str, subtitle: str):
        self.d = Document()
        style = self.d.styles["Normal"]
        style.font.name = "Calibri"
        style.font.size = Pt(10.5)
        t = self.d.add_heading(title, 0)
        t.alignment = WD_ALIGN_PARAGRAPH.LEFT
        self.p(subtitle, italic=True)
        self.p(f"Repository: {REPO}  (branch {BRANCH}).  Generated {TODAY} by scripts/build_reproducibility_docs.py.",
               italic=True)

    def h(self, text: str, level: int = 1):
        self.d.add_heading(text, level)

    def p(self, text: str, bold: bool = False, italic: bool = False):
        para = self.d.add_paragraph()
        run = para.add_run(text)
        run.bold, run.italic = bold, italic
        return para

    def warn(self, text: str):
        para = self.d.add_paragraph()
        run = para.add_run("Important: " + text)
        run.bold = True
        run.font.color.rgb = RGBColor(0xA0, 0x1C, 0x1C)

    def bullets(self, items):
        for item in items:
            self.d.add_paragraph(str(item), style="List Bullet")

    def steps(self, items):
        for item in items:
            self.d.add_paragraph(str(item), style="List Number")

    def code(self, text: str):
        for line in text.strip("\n").splitlines():
            para = self.d.add_paragraph()
            para.paragraph_format.space_after = Pt(0)
            para.paragraph_format.left_indent = Pt(14)
            run = para.add_run(line if line else " ")
            run.font.name = "Consolas"
            run._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
            run.font.size = Pt(9)
            shade = OxmlElement("w:shd")
            shade.set(qn("w:val"), "clear")
            shade.set(qn("w:fill"), "F2F2F2")
            para._p.get_or_add_pPr().append(shade)
        self.d.add_paragraph()

    def table(self, header, rows, widths=None):
        table = self.d.add_table(rows=1, cols=len(header))
        table.style = "Light Grid Accent 1"
        for cell, text in zip(table.rows[0].cells, header):
            cell.text = str(text)
            for r in cell.paragraphs[0].runs:
                r.bold = True
        for row in rows:
            cells = table.add_row().cells
            for cell, text in zip(cells, row):
                cell.text = str(text)
                for para in cell.paragraphs:
                    for r in para.runs:
                        r.font.size = Pt(8.5)
        self.d.add_paragraph()

    def save(self, path: Path):
        self.d.save(path)
        print("wrote", path)


def cmdline(exp: dict, mode: str = "full", py: str = ".venv/bin/python") -> str:
    values = {"PY": py, "OUT": f"reproduction-outputs/run1/{exp['outdir']}", "ROOT": ".",
              "OUTROOT": "reproduction-outputs/run1", "SEP": ":", "NS3BIN": "'NS-3 Simulation/build/hospital-ns3'",
              "WHEELBIN": "runs/ns3/hospital-ns3", "T9DIR": T9DIR}

    def sub(items):
        out = []
        for item in items:
            for k, v in values.items():
                item = item.replace("{" + k + "}", v)
            out.append(item if (" " not in item or item.startswith("'")) else f"'{item}'")
        return " ".join(out)

    if "base" in exp:
        seeds = exp["smoke_seeds"] if mode == "smoke" else exp["seed_list"]
        dur = exp["smoke_duration"] if mode == "smoke" else exp["duration"]
        return "\n".join(sub([x.replace("{SEED}", s).replace("{ARM}", exp["arm"]).replace("{DURATION}", dur)
                              for x in exp["base"] + exp.get("add", [])]) for s in seeds)
    template = exp.get("smoke" if mode == "smoke" else "full")
    return sub(template) if template else "(none defined)"


# ------------------------------------------------------- shared content
DIRECTORY_TREE = """\
Hospital-RIS/                         repository root (= original CNNP/PROJECT)
|-- wardrl/                           Python package: simulator, physics, MAHDRL policy, training
|   |-- hospital/                     110-bed RIS hospital model, API, studies, web UI, rectenna table
|   `-- research/                     recurrent / research variants
|-- configs/                          hospital and synthetic-benchmark configurations (inputs)
|-- scripts/                          study, training, plotting, report and reproduction scripts
|-- tests/  acceptance_tests/         project unit, regression and acceptance tests
|-- validation/                       wheel-based ns-3 validator (hospital-ns3.cc) and rectenna.cir
|-- NS-3 Simulation/                  persistent packet-level simulator
|   |-- src/cpp/hospital-ns3.cc       persistent ns-3 C++ program
|   |-- src/hospital_ns3/             Python controller, runners, Task 9/10 modules
|   |-- scripts/                      setup_ns3_vendor.sh, build_ns3.sh, run scripts
|   |-- vendor/patches/               ns-3.44 Wi-Fi patch + upstream checksums (upstream source NOT committed)
|   |-- config/ tests/ web/ docs/
|-- MAHDRL Training/                  10,000-episode ICU training package (src, configs, scripts, tests)
|-- outputs/                          ONLY experiment source/commands, input configs, reference best.pt
|-- docs/                             reports, guides, this documentation set
|-- requirements.lock.txt             pinned CPU environment (Python 3.11.18, torch 2.7.1+cpu)
`-- pyproject.toml                    package metadata (requires Python >=3.11,<3.12)"""

ALGORITHMS_NOTE = (
    "The repository implements hierarchical multi-agent deep reinforcement learning (MAHDRL) trained with "
    "PPO under centralized training and decentralized execution: one hospital actor, a shared ward actor and "
    "a pooled centralized critic (docs/MAHDRL_ARCHITECTURE.md; wardrl/hospital/learning.py, "
    "wardrl/hospital/train.py), plus the legacy MAPPO stack for the synthetic benchmark (wardrl/learning.py). "
    "DQN, DDPG, QMIX, VDN or any other value-mixing network are NOT implemented in this repository; no "
    "commands are given for them because none exist. Baselines are rule-based schedulers: random, "
    "round_robin, equal, static_priority, edf, aoi, aoi_sparse, geometry (wardrl/hospital/final_evaluation.py) "
    "and fair/heuristic controllers for the ICU and ns-3 studies.")


# =============================================================== DOCUMENT 1
def setup_guide(out: Path):
    d = Doc("Complete Project Setup Guide", "Hospital-RIS: RIS-assisted wireless patient monitoring with MAHDRL control")
    d.h("1. Project overview")
    d.p("The project simulates a wireless-powered patient-monitoring hospital: wards with beds, Wi-Fi access points, "
        "one passive reconfigurable intelligent surface (RIS) and one RF charger per ward, and a sensor, rectenna, "
        "power-management unit and battery per bed. A hierarchical multi-agent controller (MAHDRL) chooses RIS "
        "codes, charger power, AP activation and scheduling weights. Results are produced by a Python event "
        "simulator and validated with ns-3 packet-level simulation. All patient data are synthetic.")
    d.h("2. Research objectives")
    d.bullets([
        "Keep Age of Information (AoI) of critical/ICU streams low (target: ICU peak AoI < 500 ms).",
        "Deliver ICU packets reliably (PDR goal 99.99%) while limiting handovers.",
        "Assess whether RIS-assisted RF harvesting can make sensors energy-neutral.",
        "Compare learned MAHDRL control with hand-designed schedulers on held-out seeds.",
        "Validate key Python results at packet level in ns-3.44."])
    d.warn("Several targets are documented as NOT met (ICU peak AoI, RF energy neutrality, MAHDRL superiority). "
           "See README.md status table and the Results Reproduction Guide before claiming any result.")
    d.h("3. System architecture")
    d.bullets([
        "wardrl.hospital.sim - Python event simulator of the hospital (geometry, channels, RIS codebook, MAC "
        "abstraction, batteries, patients).",
        "wardrl.hospital.learning / train - hierarchical MAHDRL policy and CPU PPO trainer with atomic checkpoints.",
        "wardrl.hospital.api + web/ - FastAPI back-end and two local websites (ports 8501, 8502).",
        "validation/hospital-ns3.cc - compact ns-3 validator linked against the ns3 pip wheel (scripts/build-ns3.sh).",
        "NS-3 Simulation/src/cpp/hospital-ns3.cc - persistent ns-3 process driven by the Python controller "
        "(hospital_ns3.persistent_hospital), linked against patched ns-3.44 source builds.",
        "MAHDRL Training/ - isolated package for the 10,000-episode ICU candidate campaign."])
    d.p(ALGORITHMS_NOTE)
    d.h("4. Complete directory structure")
    d.code(DIRECTORY_TREE)
    d.h("5. Hardware requirements")
    d.table(["Item", "Minimum", "Used for the recorded results"], [
        ["CPU", "4 cores x86-64", "Laptop CPU, 6 torch threads (CPU-only PyTorch)"],
        ["RAM", "8 GB", "Trainer guard --max-rss-gib 6; 16 GB recommended"],
        ["Disk", "5 GB for code + environment", "+ 2-40 GB for regenerated outputs (raw traces are large)"],
        ["GPU", "not required", "All current results are CPU; historical CUDA lock kept for reference only"]])
    d.h("6. Software requirements")
    d.table(["Component", "Version", "Notes"], [
        ["Python", "3.11 (3.11.18 recorded)", "pyproject requires >=3.11,<3.12"],
        ["PyTorch", "2.7.1+cpu", "from https://download.pytorch.org/whl/cpu"],
        ["Python packages", "requirements.lock.txt", "56 pinned distributions"],
        ["ns-3 (wheel)", "ns3==3.44.post0", "Linux only; for validation/hospital-ns3.cc"],
        ["ns-3 (source)", "3.44 + patches/ns-3.44-hospital.patch", "for NS-3 Simulation/build/hospital-ns3"],
        ["C++", "g++ with C++20, CMake, make/ninja", "ns-3 builds"],
        ["tmux", "any", "detached training and long simulations"],
        ["ngspice", "optional", "only to re-run the rectenna circuit sweep"]])
    d.h("7. Windows setup (Python experiments only)")
    d.p("Native Windows runs the Python simulator, training and tests. It cannot build or run the ns-3 packet "
        "simulator (verified during the migration: no compiler, no WSL). Use the CachyOS laptop or WSL2 for ns-3.")
    d.code(f"""git clone --branch {BRANCH} {REPO}
cd Hospital-RIS
powershell -ExecutionPolicy Bypass -File scripts\\setup_windows.ps1
.venv-windows\\Scripts\\python.exe scripts\\verify_environment.py
.venv-windows\\Scripts\\python.exe scripts\\reproduce_all_results.py --list""")
    d.p("setup_windows.ps1 creates .venv-windows (never .venv), installs requirements.lock.txt without the Linux-only "
        "ns3/cppyy packages, then installs the project in editable mode without dependencies.")
    d.h("8. CachyOS and Arch Linux setup")
    d.code(f"""sudo pacman -S --needed git
git clone --branch {BRANCH} {REPO} ~/Hospital-RIS
cd ~/Hospital-RIS
scripts/setup_linux.sh                # pacman packages, uv-managed Python 3.11 .venv, project install
scripts/setup_linux.sh --with-ns3     # additionally builds ns-3.44 (patched), hospital-ns3 and the wheel validator""")
    d.p("Packages installed by setup_linux.sh: base-devel gcc cmake ninja pkgconf git curl tmux patch python uv "
        "libxml2 zlib sqlite gsl eigen ccache.")
    d.h("9. Python environment creation (manual equivalent)")
    d.code("""export UV_PYTHON_INSTALL_DIR="$PWD/.project-python" UV_CACHE_DIR="$PWD/.uv-cache"
uv venv --managed-python --python 3.11 .venv
uv pip install --python .venv/bin/python --index-strategy unsafe-best-match \\
    --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.lock.txt
uv pip install --python .venv/bin/python --no-deps -e '.[dev,hospital,ns3]'""")
    d.h("10. Dependency installation and PyTorch")
    d.p("All versions come from requirements.lock.txt. PyTorch must be the CPU build 2.7.1+cpu from the PyTorch "
        "CPU index; do not install CUDA/ROCm builds for reproduction (results were produced on CPU). "
        "requirements.lock.historical-cu124.txt documents the earlier CUDA-era environment only.")
    d.h("11. NS-3 installation and compilation")
    d.p("Two independent ns-3 paths exist; both are Linux-only:")
    d.steps([
        "Wheel validator (validation/hospital-ns3.cc -> runs/ns3/hospital-ns3): requires the ns3 wheel; "
        "run scripts/build-ns3.sh.",
        "Persistent simulator (NS-3 Simulation/build/hospital-ns3): run "
        "'NS-3 Simulation/scripts/setup_ns3_vendor.sh' (downloads upstream ns-3.44, verifies hashes, applies "
        "vendor/patches/ns-3.44-hospital.patch, configures --build-profile=optimized with modules "
        "applications;bridge;csma;internet;mobility;propagation;wifi), then 'NS-3 Simulation/scripts/build_ns3.sh' "
        "(builds the private Wi-Fi recovery library with build_recovery_library.py and links hospital-ns3)."])
    d.code(""""NS-3 Simulation/scripts/setup_ns3_vendor.sh" --jobs 8
HOSPITAL_PYTHON="$PWD/.venv/bin/python" "NS-3 Simulation/scripts/build_ns3.sh"
scripts/build-ns3.sh""")
    d.p("The upstream archive is https://gitlab.com/nsnam/ns-3-dev/-/archive/ns-3.44/ns-3-dev-ns-3.44.tar.gz "
        "(recorded SHA-256 14539f7e...e58e). If a regenerated archive has a different hash, the script verifies "
        "the four affected upstream source files instead and stops on any mismatch. Use --tarball FILE to supply "
        "a local copy. The patch reproduces the laptop's vendored ap-wifi-mac.cc and mpdu-aggregator.cc "
        "byte-for-byte (verified during migration).")
    d.h("12. Environment configuration")
    d.table(["Variable", "Purpose"], [
        ["HOSPITAL_PYTHON", "Interpreter used by NS-3 Simulation and MAHDRL Training scripts (default .venv/bin/python)"],
        ["HOSPITAL_PROJECT", "Repository root for MAHDRL Training (set it to the clone path)"],
        ["MAHDRL_CAMPAIGN", "Alternative campaign JSON for MAHDRL Training"],
        ["PYTHONPATH", "Add 'NS-3 Simulation/src' for hospital_ns3 modules"],
        ["OMP_NUM_THREADS / THREADS", "Torch CPU threads (6 used for recorded runs)"],
        ["HOSPITAL_NS3_RECOVERY_LIBDIR", "Override the private Wi-Fi library directory for build_ns3.sh"],
        ["HOSPITAL_BASIC_AUTH / HOSPITAL_ALLOWED_HOSTS", "Optional website authentication / proxy allow-list"]])
    d.h("13. Verification commands")
    d.code(""".venv/bin/python scripts/verify_environment.py
.venv/bin/python scripts/reproduce_all_results.py --mode smoke --only tests-project energy-analysis train-smoke
.venv/bin/python -m pytest -q tests
PYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python -m pytest -q "NS-3 Simulation/tests" """)
    d.h("14. Troubleshooting")
    d.table(["Symptom", "Cause", "Fix"], [
        ["Python 3.11 required", "System Python is 3.12+ (Arch)", "Use uv --managed-python (setup_linux.sh)"],
        ["torch import fails / CUDA wheel", "Wrong index", "Reinstall torch==2.7.1+cpu from the CPU index"],
        ["'build ns-3 first' test skips", "hospital-ns3 not built", "setup_ns3_vendor.sh then build_ns3.sh"],
        ["Patched ns-3.44 libraries missing", "vendor not built", "Run setup_ns3_vendor.sh (it builds libraries)"],
        ["upstream file mismatch", "Archive is not ns-3.44", "Supply the original archive with --tarball"],
        ["fcntl / tmux errors on Windows", "Linux-only modules", "Run on Linux or WSL2"],
        ["Website ports busy", "8501/8502 in use", "Stop the other service; smoke tests refuse to disturb it"],
        [".venv was created on Windows", "Copied environment", "Move it aside; never reuse across OSes"]])
    d.save(out / "COMPLETE_PROJECT_SETUP_GUIDE.docx")


# =============================================================== DOCUMENT 2
def reproduction_guide(out: Path):
    d = Doc("Complete Results Reproduction Guide",
            "How to reproduce every supported Hospital-RIS / MAHDRL experiment from the source-only repository")
    d.warn("Commands below come from the project's scripts, recorded command files and reports. Runtimes are "
           "ESTIMATES unless marked 'recorded'. Targets that failed in the original study are labelled FAIL; "
           "a successful reproduction of those experiments reproduces the failure, not a success.")
    d.h("1. Principles and safety")
    d.bullets([
        "Run everything from the repository root on Linux (CachyOS) with .venv/bin/python unless noted.",
        "scripts/reproduce_all_results.py writes ONLY to reproduction-outputs/<timestamp>/ by default and refuses "
        "outputs/, NS-3 Simulation/results/, NS-3 Simulation/graphs/ and runs/ as targets.",
        "Its default mode is a dry run. --mode smoke runs shortened versions; --mode full runs recorded settings.",
        "Several original wrapper scripts (scripts/run-final-research.sh, run-final-training.sh, train-joint.sh, "
        "NS-3 Simulation/scripts/test.sh, wardrl.hospital.calibrate) write into outputs/ or results/ by default. "
        "On the original laptop use the reproduction runner, or always pass --output to a new directory.",
        "Training resumes from latest.pt: pass --resume with the same --output-dir."])
    d.h("2. Complete execution sequence")
    d.code(f"""git clone --branch {BRANCH} {REPO} ~/Hospital-RIS && cd ~/Hospital-RIS
scripts/setup_linux.sh --with-ns3
.venv/bin/python scripts/verify_environment.py
PY=.venv/bin/python; OUT=reproduction-outputs/run1
$PY scripts/reproduce_all_results.py --list
$PY scripts/reproduce_all_results.py --output-dir $OUT                      # dry run: review the plan
$PY scripts/reproduce_all_results.py --mode smoke --output-dir $OUT-smoke --continue-on-error
$PY scripts/reproduce_all_results.py --mode full --group tests energy network ris coexistence algorithms --output-dir $OUT --continue-on-error
$PY scripts/reproduce_all_results.py --mode full --group icu ns3 task8 task9 --output-dir $OUT --resume --continue-on-error
$PY scripts/reproduce_all_results.py --mode full --only final-training train-joint --output-dir $OUT --resume   # multi-hour
$PY scripts/reproduce_all_results.py --mode full --only final-evaluation --output-dir $OUT --resume
$PY scripts/generate_all_graphs.py --run $OUT --execute""")
    d.p("Useful options: --only ID..., --group G..., --exclude ID..., --seeds S... (overrides the seed list of "
        "experiments that accept one), --include-long, --resume, --continue-on-error, --timeout-hours H. Each "
        "experiment writes reproduction-status.json and stdout.log; the run writes reproduction-summary.json and "
        "FAILURES.md.")
    d.h("3. Algorithms and what is (not) implemented")
    d.p(ALGORITHMS_NOTE)
    d.table(["Request in the migration brief", "Repository reality"], [
        ["MAHDRL training", "Implemented: wardrl.hospital.train (hierarchical PPO, centralized critic)"],
        ["DQN training", "Not implemented - no command can be given"],
        ["DDPG training", "Not implemented - no command can be given"],
        ["QMIX / mixing network", "Not implemented; critic is a pooled centralized value function (CTDE)"],
        ["Baselines", "random, round_robin, equal, static_priority, edf, aoi, aoi_sparse, geometry; fair/heuristic"],
        ["Wi-Fi coexistence", "Inter-ward co-channel interference and channel reuse (spectrum, ablation studies); "
                              "no external/foreign Wi-Fi traffic model exists"],
        ["Beamforming", "RIS phase codebook selection (meanlog, minimax, sum, success objectives); no AP-side "
                        "MIMO beamforming"]])
    d.h("4. Seeds, hyperparameters and scale")
    d.table(["Item", "Value", "Source"], [
        ["PPO clip / discount / GAE / entropy", "0.2 / 0.98 / 0.95 / 0.005", "docs/MAHDRL_ARCHITECTURE.md"],
        ["Learning rate / grad clip", "3e-4 / 1.0 (train.py defaults)", "wardrl/hospital/train.py"],
        ["Profiles (threads, steps)", "eco (4,16), balanced (6,32), performance (8,64)", "train.py PROFILES"],
        ["Final campaign", "500 updates; seeds 321, 322 (guided), 323 (control); 10 wards x 10 beds",
         "scripts/run-final-training.sh"],
        ["Joint campaign", "500 updates; seeds 331 (--joint-control), 332; reuse 4; adaptive workload",
         "scripts/train-joint.sh"],
        ["ICU 10k candidate", "10,000 episodes; seed 20261212; validation 9401-9403; horizon 32; prior bias 0.1",
         "MAHDRL Training/configs/training-10000.json"],
        ["Evaluation seeds", "801 802 803 (matched); held-out patients 25-30, seeds 200-202 (synthetic)",
         "final_evaluation.py, README"],
        ["ICU held-out seeds", "2303 2304 2305 (600 s); development 2301 2302", "icu_long_reliability_study.py"],
        ["Dynamic ICU (Tasks 8-10)", "seeds 97301 97302 97303; 60 s; 0.05 s interval", "Task 9 *.command.json"],
        ["ns-3 RIS codebook", "dev 1601 1602; held-out 1603 1604 1605; 8 s; 512 elements, 1.2 m",
         "codebook-study.json protocol"],
        ["Hospital scale", "110 beds: 10 general wards + Ward 11 ICU (10 beds), 23 data APs; historical 100 beds",
         "configs/hospital_v2*.json"]])
    d.h("5. Experiments")
    for exp in EXPERIMENTS:
        d.h(f"5.{EXPERIMENTS.index(exp) + 1} {exp['title']}  [{exp['id']}]", 2)
        d.p(STATUS_TEXT[exp["status"]], bold=True)
        d.table(["Field", "Value"], [
            ["1. Purpose", exp["purpose"]],
            ["2. Required inputs", ", ".join(exp.get("inputs") or ["(code only)"])],
            ["3. Configuration and seeds", exp.get("seeds", "see command")],
            ["Requirements", ", ".join(exp["requires"])],
            ["5. Expected outputs", ", ".join(exp.get("outputs", []))],
            ["6. Output location", f"reproduction-outputs/<run>/{exp['outdir']}/"],
            ["Original evidence (laptop)", exp.get("evidence", "-")],
            ["Expected result", exp.get("expected", "-")],
            ["Runtime", exp.get("runtime", "-")],
            ["9. Known limitations", exp.get("limitations", "-")]])
        d.p("4. Exact command (full):", bold=True)
        d.code(f".venv/bin/python scripts/reproduce_all_results.py --mode full --only {exp['id']} --output-dir "
               f"reproduction-outputs/run1\n# equivalent direct command(s):\n{cmdline(exp)}")
        if exp.get("smoke") or "base" in exp:
            d.p("Smoke command:", bold=True)
            d.code(cmdline(exp, "smoke"))
        d.p("7. Graphs: " + ("scripts/generate_all_graphs.py --run <run> --execute (final-figures / icu-figures)"
                             if exp["group"] not in ("tests",) else "not applicable"))
        d.p("8. Verification: compare the 'Expected result' line with the produced JSON/CSV; for persistent ns-3 "
            "runs compare ICU max/mean AoI, rx/gen counts and handovers with the per-seed table in the evidence "
            "folder. Byte-identical packet traces additionally require the same binary hash.")
        d.p("10. Troubleshooting: read <output>/stdout.log; 'NOT RUNNABLE' lines name the missing binary or input; "
            "re-run with --resume after fixing.")
    d.h("6. Task 9 - ICU make-before-break (FAIL)")
    d.p(f"Folder {T9DIR}/ holds the experiment sources: run_factor.py (arm runner), hospital-ns3-mbb.cc, "
        "build_experimental.sh, summarize.py, analyze_peaks.py, plot_task9.py, and one *.command.json per arm and "
        "seed. Arms: B0 baseline, A_mbb, G_guard, R_risaware, GR, AG, AGR, AD, E_all (best), E2, E_C. "
        "Best arm E: ICU maxima 950.369 / 1100.373 / 1101.67 ms on 97301-97303; 4/3/1 ICU patients above 500 ms; "
        "discretionary handovers +18% / +19% / +34%. Verdict: FAIL, nothing adopted.")
    d.p("The reproduction runner builds hospital-ns3-mbb from the committed source with the flags of "
        "build_experimental.sh and runs arm E (task9-arm-E) and the baseline (dynamic-icu-baseline). Other arms: "
        "take the 'change' list from <arm>-<seed>.command.json and append it to the baseline command.")
    d.h("7. Task 10 - redundant ICU uplink (INCOMPLETE, modeled only)")
    d.warn("Task 10 is NOT validated. No packet-level ns-3 run exists, the dual-association (dual-STA) C++ "
           "transport is not implemented, and all comparative numbers are modeled counterfactuals.")
    d.p(f"Folder {T10DIR}/. Implemented and unit-tested: opt-in --association-repair-backoff escalating in "
        "persistent_hospital.py and NS-3 Simulation/src/hospital_ns3/redundant_uplink.py (secondary selection, pair "
        "RIS code, failover state machine, deduplicator). Modeled result: hot-standby duplication leaves 2/30 ICU "
        "patient-seeds above 500 ms (97301/101 and 97303/101, no feasible AP). model_eval.py writes into its own "
        "folder, so run it only in a clean clone after regenerating the Task 9 traces.")
    d.code(f"""PYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python -m pytest -q "NS-3 Simulation/tests/test_task10_redundant_uplink.py"
# Required next steps (not done): implement dual-STA in NS-3 Simulation/src/cpp/hospital-ns3.cc, then run arms
# baseline / E / E+escalating / E+hot-standby on 97301-97303 and on independent seeds.""")
    d.h("8. Graph and table generation")
    d.table(["Graph id", "Command"], [[g["id"], " ".join(g["cmd"])] for g in GRAPHS])
    d.p("NS-3 Simulation/scripts/plot_results.py and plot_closed_loop.py always write into NS-3 Simulation/graphs; "
        "regenerate_training_pngs.py and rebuild_historical_pngs.py write into outputs/. Run them only in a clean "
        "clone, never on the laptop that holds the preserved figures.")
    d.h("9. Statistical analysis")
    d.p("Recorded analyses use matched seeds and descriptive statistics: Wilson 95% intervals for PDR "
        "(icu_long_reliability_study.py), paired per-patient Wilcoxon tests over 30 ICU patient-seed units for "
        "Task 9 (paired-stats.txt; development seeds, descriptive only), and three-seed means for evaluation "
        "summaries. Held-out seeds are never used for selection.")
    d.h("10. Expected output directory structure")
    d.code("""reproduction-outputs/run1/
|-- reproduction-summary.json   FAILURES.md
|-- energy-analysis/ rectenna/ battery/ sensor/ ablation/ channel/ sampling/ placement/ tail/
|-- spectrum/ handover/ evaluation/ training/ training-joint/
|-- icu-research/{outage-6h,event-driven-dev,failure-study,infrastructure-power}/
|-- icu-long-reliability/ icu-handover-512/ ns3/topology-matrix/ ns3-reflected-codebook-512/
|-- dynamic-icu-baseline/ task9-arm-E/ build/hospital-ns3-mbb
|-- figures/ tables/ figures-icu/ figures-training/
`-- <each>/reproduction-status.json, stdout.log""")
    d.h("11. Validation and acceptance criteria")
    d.bullets([
        "Test suites: project 218 passed and ns-3 113 passed with 0 failures on Linux (2026-12-20 record).",
        "Deterministic Python studies: summary metrics equal the recorded values for the same seeds and package "
        "versions (requirements.lock.txt).",
        "Training: metrics.jsonl trajectories match only with identical seeds, thread counts and versions; accept "
        "a reproduction when the held-out comparison reaches the same conclusion (learned arms do not beat the "
        "curriculum reference).",
        "Persistent ns-3: per-seed ICU maxima, means and packet counts equal the recorded tables when the binary "
        "hash matches (B0 recorded c4e9afb6...; Task 9 mbb 8f9b027b...).",
        "Targets that failed (ICU peak < 500 ms, RF neutrality, MAHDRL superiority, Task 10) must still be "
        "reported as failed or unvalidated."])
    d.save(out / "COMPLETE_RESULTS_REPRODUCTION_GUIDE.docx")


# =============================================================== DOCUMENT 3
def linux_guide(out: Path):
    d = Doc("Linux Migration and Execution Guide",
            "CachyOS / Arch Linux, AMD Ryzen 7, 16 GB RAM, 120 GB partition, DankMaterialShell")
    d.h("1. Before you start")
    d.bullets([
        "Do not copy .venv or .project-python from Windows or from another machine; recreate them.",
        "Clone the source-only repository. Copy research results from the Windows laptop separately (they are not "
        "in Git); keep them read-only and outside the clone, or under outputs/ in a separate copy.",
        "DankMaterialShell is irrelevant to the workflow; everything runs in a terminal. Disable suspend/sleep "
        "for overnight runs (the trainer needs the OS awake)."])
    d.h("2. Clone the repository")
    d.code(f"""sudo pacman -Syu --needed git
git clone --branch {BRANCH} {REPO} ~/Hospital-RIS
cd ~/Hospital-RIS && git log --oneline -3""")
    d.h("3. Required Arch Linux packages")
    d.code("sudo pacman -S --needed base-devel gcc cmake ninja pkgconf git curl tmux patch python uv libxml2 zlib "
           "sqlite gsl eigen ccache\n# optional: ngspice (rectenna re-sweep), libreoffice-fresh (DOCX review)")
    d.h("4. Recreate the Python environment")
    d.code("scripts/setup_linux.sh            # or --no-pacman if packages are already installed\n"
           ".venv/bin/python scripts/verify_environment.py")
    d.p("Arch ships a newer system Python; the project needs 3.11, which uv installs into .project-python.")
    d.h("5. Compile ns-3")
    d.code("""scripts/setup_linux.sh --no-pacman --with-ns3 --jobs 8
# or step by step:
"NS-3 Simulation/scripts/setup_ns3_vendor.sh" --jobs 8          # ~20-60 min on Ryzen 7 (estimate)
HOSPITAL_PYTHON="$PWD/.venv/bin/python" "NS-3 Simulation/scripts/build_ns3.sh"
scripts/build-ns3.sh                                             # wheel validator -> runs/ns3/hospital-ns3""")
    d.p("Use --jobs 6-8 on 16 GB RAM; higher parallelism can exhaust memory while linking the Wi-Fi module.")
    d.h("6. CPU-based training")
    d.code("""export OMP_NUM_THREADS=6 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
.venv/bin/python scripts/reproduce_all_results.py --mode full --only train-smoke --output-dir reproduction-outputs/smoke
.venv/bin/python scripts/reproduce_all_results.py --mode full --only final-training --output-dir reproduction-outputs/train""")
    d.p("The trainer stops if resident memory exceeds --max-rss-gib (default 6 GiB), which suits 16 GB.")
    d.h("7. GPU acceleration")
    d.p("Not required and not used for any current result. The lock pins torch 2.7.1+cpu. A ROCm build for an AMD "
        "GPU would change numerical results and is unsupported for reproduction; use it only for exploratory work "
        "in a separate environment.")
    d.h("8. Long-running simulations with tmux")
    d.code("""tmux new -s repro
cd ~/Hospital-RIS
.venv/bin/python scripts/reproduce_all_results.py --mode full --group icu ns3 task8 task9 \\
    --output-dir reproduction-outputs/run1 --continue-on-error 2>&1 | tee -a reproduction-outputs/run1.console.log
# detach: Ctrl-b d      reattach: tmux attach -t repro      list: tmux ls""")
    d.h("9. Overnight execution")
    d.code("""systemd-inhibit --what=sleep:idle --why="hospital-ris run" \\
  tmux new -d -s overnight '.venv/bin/python scripts/reproduce_all_results.py --mode full --include-long \\
  --output-dir reproduction-outputs/overnight --continue-on-error --resume'""")
    d.h("10. Logging and progress monitoring")
    d.code("""tail -f reproduction-outputs/run1/<experiment>/stdout.log
cat reproduction-outputs/run1/*/reproduction-status.json | grep -E '"id"|"result"'
tail -n 3 reproduction-outputs/train/training/guided-s321/metrics.jsonl
htop    # CPU / memory""")
    d.h("11. Safe interruption and resuming")
    d.bullets([
        "Ctrl-C inside tmux stops the current experiment; completed experiments keep reproduction-status.json = PASS.",
        "Training writes atomic checkpoints at update boundaries; scripts/stop-training.sh stops the project "
        "trainer at a boundary.",
        "Resume: re-run the same command with --resume and the same --output-dir. Completed experiments are "
        "skipped; wardrl.hospital.train and the MAHDRL Training trainer continue from latest.pt.",
        "Persistent ns-3 runs are not resumable: a partial seed is re-run (the runner refuses to overwrite a "
        "non-empty directory without --resume)."])
    d.h("12. Storage management (120 GB partition)")
    d.table(["Item", "Approximate size"], [
        ["Repository clone", "~30 MB"], [".venv + .project-python", "~1.9 GB"],
        ["ns-3.44 source + optimized build", "~0.5-1.5 GB"],
        ["Full reproduction of all experiments", "tens of GB: raw .patients/.ticks JSONL traces dominate"],
        ["Preserved laptop results (compressed)", "~2.4 GB (outputs/) + 0.24 GB NS-3 Simulation"]])
    d.p("Compress finished raw traces with gzip -9 (the project already reads .jsonl.gz via gzip.open) and keep at "
        "least 20 GB free during runs.")
    d.h("13. Result verification")
    d.code(""".venv/bin/python scripts/reproduce_all_results.py --mode full --only tests-project tests-ns3 --output-dir reproduction-outputs/tests
.venv/bin/python scripts/generate_all_graphs.py --run reproduction-outputs/run1 --execute
sha256sum 'NS-3 Simulation/build/hospital-ns3'   # compare with binary_sha256 in the Task 9 command records""")
    d.p("Then compare each experiment's metrics with the 'Expected result' in the Results Reproduction Guide.")
    d.save(out / "LINUX_MIGRATION_AND_EXECUTION_GUIDE.docx")


# =============================================================== DOCUMENT 4
DYN_CONFIG_NAME = "dynamic-20261214 rxfloor config"
RESULT_MAP = [
    # (path prefix, experiment id or description, config, seeds, metric, status)
    ("outputs/final-research/energy-analysis", "energy-analysis", "configs/hospital_v2.json", "deterministic",
     "RF link budget, energy balance", "verified"),
    ("outputs/final-research/rectenna", "rectenna-validation", "wardrl/hospital/data/rectenna-5p8ghz.csv", "-",
     "rectenna efficiency", "verified"),
    ("outputs/final-research/battery", "battery-study", "configs/hospital_v2.json", "module default",
     "battery / harvesting", "verified"),
    ("outputs/final-research/sensor", "sensor-analysis", "-", "module default", "battery life", "verified"),
    ("outputs/final-research/ablation", "ablation", "scenario C", "911-913", "AoI, PDR (ablations)", "verified"),
    ("outputs/final-research/channel", "channel-evidence", "-", "801-803", "channel / RIS gain", "verified"),
    ("outputs/final-research/sampling", "sampling-analysis", "-", "module default", "AoI, PDR (sampling)", "verified"),
    ("outputs/final-research/placement", "placement-analysis", "-", "-", "harvested power", "verified"),
    ("outputs/final-research/tail", "tail-analysis", "-", "1001-1003 held-out", "worst-patient AoI", "verified"),
    ("outputs/final-research/spectrum", "spectrum-study", "-", "-", "co-channel interference", "verified"),
    ("outputs/final-research/handover", "handover-study", "-", "-", "handovers", "verified"),
    ("outputs/final-research/evaluation", "final-evaluation", "hospital_100_historical / v2", "801-803",
     "algorithm comparison: AoI, PDR, violations, energy", "verified"),
    ("outputs/final-research/training", "final-training", "balanced, 10x10", "321-323", "training curves", "training"),
    ("outputs/final-research/training-joint", "train-joint / evaluate-joint", "balanced, reuse 4", "331, 332",
     "joint control AoI", "training"),
    ("outputs/final-research/training-stabilized", "train-stabilized.sh (stabilized arms)", "balanced", "341, 342",
     "AoI", "training"),
    ("outputs/final-research/checkpoints", "best.pt copies of final-training arms", "-", "321-323", "checkpoints",
     "verified"),
    ("outputs/final-research/historical", "historical hospital-balanced-100 run", "-", "-",
     "reference checkpoint / PNGs", "verified"),
    ("outputs/final-research/icu-research", "icu-event-driven, icu-failure, icu-outage, infrastructure-power",
     "configs/hospital_v2.json", "701-703, 1101-1103, 1201", "ICU AoI, PDR, outage energy", "verified"),
    ("outputs/final-research/optimization-20261211", "icu-long-reliability, icu-handover-512, icu-outage-6h, "
     "ns3-reflected-codebook-512", "configs/hospital_v2_selected.json", "2303-2305, 705, 1603-1605",
     "ICU PDR/AoI, handovers, outage, RIS PDR", "verified"),
    ("outputs/final-research/ns3", "ns3-wheel-validation, ns3-topology-matrix", "configs/*", "801, 1201-1203",
     "packet PDR/AoI", "partial"),
    ("outputs/final-research/continuation-20261220T071714Z", "continuation study (*commands.txt)",
     DYN_CONFIG_NAME, "recorded in commands", "ICU parity, service", "verified"),
    ("outputs/final-research/dynamic-icu-20261220T100027Z", "dynamic ICU handover-lock fix (commands.txt)",
     DYN_CONFIG_NAME, "97301-97303, dev 97411-97413", "ICU peak AoI", "failed-target"),
    ("outputs/final-research/dynamic-icu-residual-20261220T112221Z", "residual dynamic ICU trace (commands.txt)",
     DYN_CONFIG_NAME, "97301-97303", "ICU peak AoI", "failed-target"),
    ("outputs/final-research/dynamic-icu-peak-20261220T125334Z", "dynamic ICU peak / lost-association fix",
     DYN_CONFIG_NAME, "97301-97303", "ICU peak AoI", "failed-target"),
    ("outputs/final-research/dynamic-icu-policy-20261220T133717Z", "link-failure trigger / control interval",
     DYN_CONFIG_NAME, "dev 97411-97413; 97301-97303", "ICU peak AoI, handovers", "failed-target"),
    ("outputs/final-research/queue-service-parity-20261220T135942Z", "queued-service parity (commands.txt)",
     DYN_CONFIG_NAME, "recorded", "Python/ns-3 parity", "partial"),
    ("outputs/final-research/sequential-completion-20261220T145802Z", "Tasks 1-8 and RF audit (per-task commands)",
     DYN_CONFIG_NAME, "97301-97303, 97801-97803, 212430714, 920305748", "starvation, BA stall, parity, ICU AoI, RF",
     "failed-target"),
    ("outputs/final-research/remaining-issues-resolution/task9-icu-mbb-20261220T233936Z", "task9-arm-E (+10 arms)",
     DYN_CONFIG_NAME, "97301-97303", "ICU peak/mean AoI, handovers, MAC failures", "failed-target"),
    ("outputs/final-research/remaining-issues-resolution/task10-redundant-icu-uplink-20261221",
     "task10-redundant-uplink-model", "Task 9 traces", "97301-97303", "modeled ICU peak violations", "modeled-only"),
    ("outputs/final-research/figures", "final-figures / icu-figures", "-", "-", "figures", "verified"),
    ("outputs/guided-experiments-500", "500-update curriculum/guided/freshness/control campaign "
     "(historical archive commands)", "hospital_100_historical", "-", "training curves; reference best.pt", "training"),
    ("outputs/guided-experiments-10000/icu-110-candidate", "train-icu-10000 (+ final-optimization, supervisor runs)",
     "MAHDRL Training/configs/training-10000.json", "20261212; val 9401-9403", "ICU candidate", "training"),
    ("NS-3 Simulation/results", "ns3-python-mode, ns3-persistent-mode, closed-loop, smoke tests", "NS-3 config",
     "1603, 2303, ...", "packet PDR, AoI, energy", "verified"),
    ("runs", "local smoke / scale training runs (contain private notification URL)", "-", "-", "smoke", "partial"),
]


def results_index(out: Path):
    d = Doc("Research Results Index", "Existing research results on the original laptop and how to reproduce them")
    d.p("Results are NOT in Git. This index records where they live on the original laptop "
        "(C:\\Users\\srira\\Documents\\omarchy\\CNNP\\PROJECT), which repository command regenerates them, and "
        "whether that is currently possible. Sizes and file counts come from the SHA-256 manifest taken before "
        "the migration (C:\\Users\\srira\\Documents\\Hospital-RIS-migration-audit\\sha256_before.tsv).")
    manifest = Path("C:/Users/srira/Documents/Hospital-RIS-migration-audit/sha256_before.tsv")
    sizes: dict[str, list[int]] = {}
    if manifest.exists():
        for line in manifest.read_text(encoding="utf-8").splitlines():
            digest, size, path = line.split("\t")
            if digest == "LINK" or not path.startswith("PROJECT/"):
                continue
            rel = path[len("PROJECT/"):]
            for prefix, *_ in RESULT_MAP:
                if rel.startswith(prefix + "/"):
                    entry = sizes.setdefault(prefix, [0, 0])
                    entry[0] += 1
                    entry[1] += int(size)
    reproducible = {"verified": "Yes (Linux; see guide)", "partial": "Yes, parameters partly reconstructed",
                    "failed-target": "Yes (reproduces a FAIL)", "modeled-only": "Model only; packet-level NO",
                    "training": "Yes, multi-hour training"}
    rows = []
    for prefix, generator, config, seeds, metric, status in RESULT_MAP:
        n, b = sizes.get(prefix, [0, 0])
        exists = (ROOT / prefix).exists()
        ids = [e for e in EXPERIMENTS if e["id"] in generator]
        command = (f"reproduce_all_results.py --mode full --only {' '.join(e['id'] for e in ids)}" if ids
                   else "recorded commands in the folder (*.command.json / *commands.txt)")
        deps = "; ".join(sorted({r for e in ids for r in e["requires"]})) or "python; see folder scripts"
        rows.append([generator, prefix, f"{n} files, {b / 1048576:.1f} MB" if n else ("present" if exists else "-"),
                     config, seeds, metric, command, status, deps, reproducible[status]])
    d.table(["Experiment", "Original result path", "Size", "Configuration", "Seed(s)", "Metric",
             "Reproduction command", "Verification status", "Dependencies", "Reproducible now?"], rows)
    d.h("Dependencies resolved during the migration")
    restored = Path("C:/Users/srira/Documents/Hospital-RIS-migration-audit/restored_files.json")
    if restored.exists():
        items = json.loads(restored.read_text())
        d.p("The 2026-12-22 storage cleanup had deleted or gzipped source-side files that reproduction needs. They "
            "were restored from SHA-256-identical copies (additive only):")
        d.table(["Status", "Restored path", "Copied from"],
                [[r["status"], r["path"].replace("PROJECT/", ""), (r.get("source") or "").replace("PROJECT/", "")]
                 for r in items])
    d.bullets([
        "Upstream ns-3.44 (84 MB) is not committed: setup_ns3_vendor.sh downloads it and applies the committed "
        "patch, which reproduces the vendored sources byte-for-byte.",
        "Reference checkpoints (all best.pt under outputs/, the 500-update and ICU candidate latest.pt, "
        "outputs/final-research/checkpoints/*.pt; ~2.6 MB) are committed because evaluations and tests load them.",
        "Experiment sources and command records inside outputs/ (*.py, *.sh, *.cc, *.patch, *.diff, "
        "*.command.json, *commands*.txt, config/*.json) are committed; generated data next to them are not."])
    d.h("Not reproducible from Git alone")
    d.bullets([
        "Task 10 packet-level validation: never run (dual-STA transport not implemented).",
        "Historical combined-path 49.35% ns-3 PDR: original binary/configuration provenance is unavailable.",
        "Legacy synthetic benchmark runs (outputs/runs, runs_stress_v2, eval_stage70*): need the external archive "
        "~/Documents/Hospital_RIS_archives/historical-outputs-20261211.tar.zst, which is not on this laptop.",
        "Byte-identical persistent ns-3 traces: need a binary with the recorded SHA-256 (toolchain-dependent).",
        "Website screenshots and notification history: environment-specific evidence."])
    d.save(out / "RESEARCH_RESULTS_INDEX.docx")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output-dir", type=Path, default=ROOT / "docs")
    args = ap.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    setup_guide(args.output_dir)
    reproduction_guide(args.output_dir)
    linux_guide(args.output_dir)
    results_index(args.output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
