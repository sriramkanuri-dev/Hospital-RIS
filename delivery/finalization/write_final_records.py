"""F12/F13 records, generated only from logs and files that exist.

  f12  -> delivery/finalization/{CLEAN_INSTALL_VERIFICATION,FINAL_REGRESSION_REPORT,FINAL_NUMERICAL_EQUIVALENCE,FINAL_PACKAGE_VERIFICATION}.txt
  f13  -> delivery/MAHDRL_MASTER_HANDOVER.txt
  manifests -> delivery/final-packages/{PACKAGE_MANIFEST.csv,PACKAGE_CONTENTS.txt,SHA256SUMS,PACKAGE_SIZE_REPORT.txt}

Run:  .venv/bin/python -I delivery/finalization/write_final_records.py <f12|manifests|f13> <ci-logs dir>
"""
import csv
import hashlib
import json
import re
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIN = ROOT / "delivery/finalization"
PK = ROOT / "delivery/final-packages"
now = lambda: subprocess.run(["date", "+%Y-%m-%dT%H:%M:%S%z"], capture_output=True, text=True).stdout.strip()

PACKAGES = [("A", "MAHDRL_Complete_Project.tar.gz", "Complete runnable project: source, compatibility modules, configuration, final and test checkpoints, "
             "ns-3 integration (patched ns-3.44 source, build scripts, hospital-ns3 build), website, firmware sources, scripts, 345 tests, "
             "final evidence, figures, documents, indexes"),
            ("B", "MAHDRL_Professor_Handover.zip", "Professor review set: both documents (DOCX+PDF), technical documentation, final results JSON, "
             "scorecards, key figures, tools table, results summary, quick start, master handover"),
            ("C", "MAHDRL_Research_Evidence.tar.zst", "All research evidence: every outputs/ folder (raw data, logs, all checkpoints), NS-3 results, "
             "firmware builds, historical implementations, archived documents, audits; split into 4 GiB parts"),
            ("D", "MAHDRL_Source_Code.tar.gz", "Clean source: code, configuration, scripts, tests, firmware and website sources, ns-3 integration "
             "source without results/builds; REQUIRED_ARTIFACTS.txt lists the models and evidence it does not contain"),
            ("E", "MAHDRL_Final_Documentation.zip", "Documents only: both reports (DOCX+PDF), technical documentation, README, results summary, figure index")]
EXCLUDED = ["virtual environments and interpreters (.venv, .venv.broken-cachyos-20261222, .project-python)", "Python/pytest caches, *.pyc, wardrl.egg-info",
            "git metadata (.git)", "credential and agent folders (.aws, .codex, .agents), .env*, *.pem/*.key files",
            "runs/ (local training runs; holds a private notification URL)", "local run pointers (.dynamic-icu-*-run, .sequential-completion-run)",
            "PHYSICAL_HARDWARE_VERIFICATION/toolchains (third-party Zephyr SDK, nRF modules, Arduino cores; 7.6 GB; re-download per chapter 5)",
            "delivery/dist (earlier frozen archive, kept unchanged) and delivery/final-packages (no recursive packaging)"]


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return f"{n:.1f} {u}" if u != "B" else f"{n} B"
        n /= 1024


def pkg_files(k, name):
    if k == "C":
        return sorted(PK.glob(name + ".part-*"))
    return [PK / name]


def members(k, name):
    p = PK / name
    if k == "C":
        return (PK / ".staging-lists/C.files.txt").read_text().splitlines()
    if name.endswith(".zip"):
        return [n.split("/", 1)[1] for n in zipfile.ZipFile(p).namelist()]
    with tarfile.open(p, "r:gz") as tf:
        return [m.name.split("/", 1)[1] for m in tf.getmembers() if not m.isdir()]


def manifests():
    rows, contents, sums, size_lines = [], [], [], []
    for k, name, desc in PACKAGES:
        fs = pkg_files(k, name)
        if not fs or not all(f.exists() for f in fs):
            raise SystemExit(f"missing package {name}")
        mem = members(k, name)
        size = sum(f.stat().st_size for f in fs)
        tops = {}
        for m in mem:
            t = m.split("/")[0] if "/" in m else "(root files)"
            tops[t] = tops.get(t, 0) + 1
        for f in fs:
            sums.append(f"{sha(f)}  {f.name}")
        rows.append({"package": k, "file": " + ".join(f.name for f in fs), "parts": len(fs), "bytes": size, "size": human(size),
                     "members": len(mem), "contents": desc, "excluded": "; ".join(EXCLUDED) if k in "ACD" else "n/a (explicit file list)"})
        contents.append(f"== {k}: {name} ({len(mem)} files, {human(size)}) ==\n{desc}\n" +
                        "\n".join(f"  {t:<45} {n:>6} files" for t, n in sorted(tops.items())) + "\n")
        size_lines.append(f"{k}  {name:<38} {human(size):>10}  ({size} bytes, {len(fs)} part{'s' if len(fs) > 1 else ''}, {len(mem)} files)")
    with open(PK / "PACKAGE_MANIFEST.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, list(rows[0])); w.writeheader(); w.writerows(rows)
    (PK / "PACKAGE_CONTENTS.txt").write_text(f"MAHDRL final packages - contents by top-level folder ({now()})\n"
                                              "Full per-file lists with SHA-256: PACKAGE_SHA256SUMS inside A, B, D and E; "
                                              ".staging-lists/C.files.txt for C.\n\nExcluded from all packages (still present in the project):\n" +
                                              "\n".join("  - " + e for e in EXCLUDED) + "\n\n" + "\n".join(contents))
    (PK / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    df = subprocess.run(["df", "-h", str(ROOT)], capture_output=True, text=True).stdout.splitlines()[-1]
    (PK / "PACKAGE_SIZE_REPORT.txt").write_text(f"MAHDRL final package sizes ({now()})\n\n" + "\n".join(size_lines) +
                                                f"\n\nTotal: {human(sum(r['bytes'] for r in rows))}\nDisk after packaging: {df}\n"
                                                "Package C is split into 4 GiB parts; join with: cat MAHDRL_Research_Evidence.tar.zst.part-* | zstd -d | tar -x\n"
                                                "Earlier frozen archive delivery/dist/MAHDRL-final-20261225.tar.gz kept unchanged (sha256 matches delivery/DELIVERY_SHA256SUMS).\n")
    print("\n".join(size_lines))


def pytest_summary(log):
    t = Path(log).read_text(errors="replace")
    m = re.findall(r"(\d+) passed(?:, (\d+) failed)?(?:, (\d+) skipped)?[^\n]*in ([\d.]+)s", t)
    dots = sum(l.count(".") for l in t.splitlines() if re.fullmatch(r"[.FEsx]+(\s+\[\s*\d+%\])?", l.strip()))
    fails = sum(l.count("F") + l.count("E") for l in t.splitlines() if re.fullmatch(r"[.FEsx]+(\s+\[\s*\d+%\])?", l.strip()))
    return {"summary": m[-1] if m else None, "dots": dots, "fail_marks": fails, "tail": t.strip().splitlines()[-1] if t.strip() else ""}


def f12(L):
    L = Path(L)
    clean, repo = pytest_summary(L / "pytest_clean.log"), pytest_summary(L / "pytest_repo.log")
    eq = json.loads((L / "equivalence.json").read_text())
    ck = json.loads((L / "checkpoints.json").read_text())
    doc = json.loads((L / "doctor.json").read_text())
    c = json.loads((L / "clean_checks.json").read_text())
    ts = now()

    def pt(s):
        return (f"{s['summary'][0]} passed, {s['summary'][1] or 0} failed, {s['summary'][2] or 0} skipped in {s['summary'][3]} s"
                if s["summary"] else f"{s['dots']} passed (progress dots), {s['fail_marks']} failed/error marks")
    (FIN / "FINAL_REGRESSION_REPORT.txt").write_text(f"""MAHDRL final regression report ({ts})

Original organized repository (after F03-F11):  scripts/run-tests.sh -q -p no:cacheprovider
  {pt(repo)}
Clean installation from MAHDRL_Complete_Project.tar.gz:
  {pt(clean)}
Earlier run on 26 Dec before documentation merge: 345/345 (delivery/finalization/pytest_full_20261226_f06.log)
Environment: Python 3.11.18, PyTorch 2.7.1+cpu, CPU only, OMP_NUM_THREADS=4 (set by scripts/run-tests.sh)
Logs: delivery/finalization/pytest_repo_final.log, delivery/finalization/pytest_clean_install.log
""")
    (FIN / "FINAL_NUMERICAL_EQUIVALENCE.txt").write_text(f"""MAHDRL final numerical equivalence ({ts})

1. Clean package vs recorded episodes: {len(eq['episodes'])} episodes re-run from the extracted package with `scripts/mahdrl simulate`
   (frozen checkpoints, identical seeds and settings), every reported field compared with the recorded row in
   {eq['reference']}.
   Rule: {eq['rule']}.
   Fields compared: {eq['fields']}; mismatches: {eq['mismatches']}; largest return rounding difference {eq['max_abs_return_rounding_diff']:.1e}.
""" + "".join(f"   {e['controller']:<11} train seed {e['train_seed']}  {e['scenario']:<20} seed {e['eval_seed']}  {e['duration_s']:>5.0f} s  return {e['return_clean']:>10}  "
              f"fields {e['fields_compared']}  mismatches {e['mismatches']}\n" for e in eq["episodes"]) + f"""
2. Frozen evidence and aggregates: {doc['final_evidence_checksums_ok']} final evidence checksums OK in the clean package; `mahdrl compare`
   reproduces the frozen 9-controller table; the 26 Dec re-run of all 1,560 evaluation episodes reproduced all 20 aggregate groups
   of FINAL_VALIDATION_100801.json exactly (outputs/mahdrl-final-figures-20261226/aggregate_check.json).
3. Consolidation (25 Dec): 350/350 stored fields bitwise identical, 2,880 step comparisons, 0 mismatches
   (MAHDRL_EQUIVALENCE_VERIFICATION.md).
4. Trained weights unchanged: {ck['loaded_matching']}/{ck['total']} indexed checkpoints load from the extracted package with SHA-256 equal to
   models/MODEL_INDEX.csv; checkpoints in the repository: {c['repo_checkpoints']}.
Scientific calculations, acceptance criteria and website behaviour were not changed by F01-F13 (no file under wardrl/, configs/,
outputs/mahdrl-final-gap0093-20261225/ or outputs/mahdrl-5hz-final-20261225/ was modified: {c['frozen_paths_unchanged']}).
""")
    items = c["items"]
    (FIN / "CLEAN_INSTALL_VERIFICATION.txt").write_text(f"""MAHDRL clean installation verification ({ts})
Package: delivery/final-packages/MAHDRL_Complete_Project.tar.gz, extracted into an empty scratch folder outside the project.

""" + "\n".join(f"{i + 1:>2}. {name:<42} {status:<13} {note}" for i, (name, status, note) in enumerate(items)) + """

Installation note: scripts/setup_linux.sh was not run. It installs the pinned packages with `uv` from the network, and `uv` is not
installed on this laptop. Instead the extracted package was run with the project's existing pinned environment (linked as .venv);
every import resolved inside the extracted folder, and all pinned package versions match requirements.lock.txt except the optional
ns-3 Python bindings (cppyy, cppyy-backend, cppyy-cling, CPyCppyy, ns3), which are not installed and are not needed by the CLI,
the website or the regression suite. A networked install on a fresh machine therefore remains NOT VERIFIED.
Only CachyOS Linux was tested.
""")
    pv = json.loads((L / "package_checks.json").read_text())
    (FIN / "FINAL_PACKAGE_VERIFICATION.txt").write_text(f"MAHDRL final package verification ({ts})\n\n" + "\n".join(
        f"{k}  {v}" for k, v in pv.items()) + "\n")
    print("f12 records written")


def f13(L):
    L = Path(L)
    q = json.loads((FIN / "MASTER_QUEUE.json").read_text())
    tasks = q.get("tasks") or q.get("phases") or q
    pr = subprocess.run(["pdfinfo", str(ROOT / "docs/MAHDRL_Complete_Project_Report.pdf")], capture_output=True, text=True).stdout
    ie = subprocess.run(["pdfinfo", str(ROOT / "docs/MAHDRL_IEEE_Research_Paper.pdf")], capture_output=True, text=True).stdout
    npr, nie = re.search(r"Pages:\s+(\d+)", pr).group(1), re.search(r"Pages:\s+(\d+)", ie).group(1)
    size_report = (PK / "PACKAGE_SIZE_REPORT.txt").read_text()
    reg = (FIN / "FINAL_REGRESSION_REPORT.txt").read_text()
    eqv = (FIN / "FINAL_NUMERICAL_EQUIVALENCE.txt").read_text()
    sums_ok = subprocess.run(["sha256sum", "-c", "--quiet", "SHA256SUMS"], cwd=PK, capture_output=True, text=True).returncode == 0
    if isinstance(tasks, dict):
        tlist = [(k, v.get("status"), v.get("note", ""), v.get("started_at"), v.get("finished_at")) for k, v in tasks.items()]
    else:
        tlist = [(t.get("id"), t.get("status"), t.get("note", ""), t.get("started"), t.get("finished")) for t in tasks]
    lines = "\n".join(f"  {i:<4} {s:<8} {(n or '')[:150]}" for i, s, n, *_ in tlist)
    starts = [x[3] for x in tlist if x[3]]
    import datetime as _dt
    t0 = _dt.datetime.fromisoformat(min(starts)); t1 = _dt.datetime.now(t0.tzinfo)
    mins = int((t1 - t0).total_seconds() // 60); dur = f"{mins // 60} h {mins % 60:02d} min (one interactive session, 26 Dec 2026)"
    text = f"""MAHDRL MASTER HANDOVER
======================
MAHDRL: Multi-Agent Hybrid Deep Reinforcement Learning for RIS-Assisted Energy-Efficient Hospital Monitoring
Written {now()} (Asia/Kolkata). Workflow F01-F13 started {min(starts) if starts else 'n/a'}; total execution {dur}.
This file (delivery/MAHDRL_MASTER_HANDOVER.txt) is authoritative. The copies inside packages A and B were written just before
the final packaging pass, so their queue and size lines can be one step behind this file.

1. RESEARCH STATUS
   The scientific implementation is complete and frozen (no training, no algorithm or result changes in F01-F13).
   One active system: package wardrl/mahdrl (over frozen wardrl/version4), configuration configs/mahdrl/hospital.json, CLI scripts/mahdrl.
   Earlier stages are internal history (archive/, MAHDRL_HISTORICAL_EVIDENCE_INDEX.md, chapter 32 of the technical documentation).

2. QUEUE F01-F13 (delivery/finalization/MASTER_QUEUE.json, MASTER_EXECUTION.log)
{lines}

3. FINAL SCIENTIFIC RESULTS (simulation; combined worst case; 30 unseen seeds 100801-100830)
   Mean return -79.441, rank 1 of 9; vs DQN +0.132 [0.089, 0.176], Holm p = 5.97e-6; all 8 comparisons significant.
   ICU AoI violations 0/900 at 30 s and 0/900 at 300 s; 0 in all 11 scenarios. ICU PDR 99.975% (30 s), 99.970% (300 s).
   Sustained 300 s energy neutrality 110/110, 0 negative of 9,900 observations, 0 J unserved, ledger residual 2.22e-12 J.
   30 s energy neutrality 108.42/110 (min 106) - strict 30 s target NOT MET; constant maximum charging reaches only 108.83.
   Handovers 11.94 and RIS switches 4.24 per 30 s episode; max TX 4 dBm; modelled max RF exposure 0.2018 W/m2.

4. ACCEPTANCE SCORECARD
   Frozen audit (MAHDRL_FINAL_STATUS.csv): 16 PASS, 0 PARTIAL, 0 FAIL, 2 NOT VERIFIED (sustained-energy criterion).
   Reconciled (technical documentation ch. 33): 14 PASS, 1 FAIL (strict 30 s neutrality), 3 NOT VERIFIED
   (ablations on final code, physical bench hardware, Bluetooth SIG qualification).

5. REGRESSION AND EQUIVALENCE
{reg.split(chr(10), 2)[2].strip()}

{eqv.split(chr(10), 2)[2].strip()}

6. WEBSITE
   scripts/start-mahdrl-web.sh -> http://127.0.0.1:8510 (local only). Verified in the repository and from the clean package:
   /, static assets, /api/health, /api/provenance, /api/topology, /api/state, /api/results return 200; reset and step drive an episode.

7. DOCUMENTS (docs/)
   MAHDRL_Complete_Project_Report.docx / .pdf   {npr} pages (limit 12)
   MAHDRL_IEEE_Research_Paper.docx / .pdf       {nie} pages (two-column)
   MAHDRL_TECHNICAL_DOCUMENTATION.md            36 chapters (all former docs/ Markdown merged; originals in archive/Historical_Documentation.tar.gz)
   Kept in docs/ as dependency exceptions: FINAL_RESEARCH_REPORT.md, SMOKE_TEST_REPORT.md, storage-audit/, FAILURE_TRACKER.csv.
   Quality: delivery/finalization/DOCUMENT_QUALITY_REPORT.txt (claims 31/31 match sources; references 16/16 verified).
   Author names, affiliations and e-mail are placeholders to complete.

8. PACKAGES (delivery/final-packages/)
{chr(10).join('   ' + l for l in size_report.splitlines()[2:8])}
   SHA-256: delivery/final-packages/SHA256SUMS ({'all OK' if sums_ok else 'MISMATCH'} at writing). Contents: PACKAGE_MANIFEST.csv, PACKAGE_CONTENTS.txt.
   Earlier frozen archive delivery/dist/MAHDRL-final-20261225.tar.gz kept unchanged.

9. INSTALL AND RUN
   mkdir mahdrl && tar -xzf MAHDRL_Complete_Project.tar.gz -C mahdrl && cd mahdrl/MAHDRL
   scripts/setup_linux.sh                 (needs uv and network; not re-verified on this laptop, see CLEAN_INSTALL_VERIFICATION.txt)
   scripts/mahdrl doctor                  (expects "status": "OK")
   scripts/mahdrl compare
   scripts/mahdrl simulate [--controller C --train-seed T --scenario S --seed N --duration D]
   scripts/start-mahdrl-web.sh
   scripts/mahdrl evaluate --out runs/repro          (full final protocol)
   scripts/run-tests.sh
   Reproduction details: chapter 29 of docs/MAHDRL_TECHNICAL_DOCUMENTATION.md.

10. REMAINING SCIENTIFIC LIMITATIONS
   - Simulation and firmware emulation only; physical bench hardware NOT VERIFIED (no boards, USB serial or power analyser).
   - Custom BLE model; Bluetooth SIG qualification NOT VERIFIED. No regulatory approval claimed.
   - Strict 30 s energy neutrality in the combined worst case not met (108.42/110).
   - RF exposure is modelled, not measured. Ablations ran on earlier code (inference-time only).
   - ICU safety is carried mainly by gateway redundancy, diversity and failover (all nine controllers have 0 ICU violations);
     the learned advantage over DQN is small (0.17% of return).
   - 19 of 26 historical checksum manifests are stale (0 raw data files corrupted).

11. VERDICT
   {'READY FOR PROFESSOR HANDOVER, with the NOT VERIFIED items above disclosed.' if sums_ok else 'NOT READY: package checksums do not verify.'}
   The project is frozen at this point: no further changes to code, results or documents are planned.
"""
    (ROOT / "delivery/MAHDRL_MASTER_HANDOVER.txt").write_text(text)
    print(text[:400])


if __name__ == "__main__":
    {"f12": lambda: f12(sys.argv[2]), "manifests": manifests, "f13": lambda: f13(sys.argv[2] if len(sys.argv) > 2 else ".")}[sys.argv[1]]()
