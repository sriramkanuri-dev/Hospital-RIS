#!/usr/bin/env python3
"""Reproduce Hospital-RIS / MAHDRL experiments into a separate output directory.

Default is a dry run that only prints the plan. Nothing is ever written into
outputs/, NS-3 Simulation/results/ or NS-3 Simulation/graphs/.

Examples (from the repository root):
  python scripts/reproduce_all_results.py --list
  python scripts/reproduce_all_results.py                        # dry run of every experiment
  python scripts/reproduce_all_results.py --mode smoke --only tests-project energy-analysis
  python scripts/reproduce_all_results.py --mode full --group icu --output-dir reproduction-outputs/icu
  python scripts/reproduce_all_results.py --mode full --only final-training --resume --output-dir reproduction-outputs/train
  python scripts/reproduce_all_results.py --mode full --only ablation --seeds 911 912
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from reproduction_catalog import EXPERIMENTS, T9DIR  # noqa: E402

PROTECTED = [ROOT / "outputs", ROOT / "NS-3 Simulation" / "results", ROOT / "NS-3 Simulation" / "graphs",
             ROOT / "runs"]
NS3BIN = ROOT / "NS-3 Simulation" / "build" / "hospital-ns3"
WHEELBIN = ROOT / "runs" / "ns3" / "hospital-ns3"


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def is_protected(path: Path) -> bool:
    path = path.resolve()
    return any(path == p.resolve() or p.resolve() in path.parents for p in PROTECTED)


def check_requirement(req: str) -> str | None:
    """Return None when satisfied, else the reason it is not."""
    if req == "python":
        return None if sys.version_info[:2] == (3, 11) else f"Python 3.11 required, found {sys.version.split()[0]}"
    if req == "ns3-binary":
        return None if NS3BIN.is_file() else (f"missing {NS3BIN.relative_to(ROOT)}; run NS-3 Simulation/scripts/"
                                              "setup_ns3_vendor.sh then build_ns3.sh (Linux)")
    if req == "wheel-binary":
        return None if WHEELBIN.is_file() else "missing runs/ns3/hospital-ns3; run scripts/build-ns3.sh (Linux, ns3 wheel)"
    if req == "ns3-mbb-binary":
        vendor = ROOT / "NS-3 Simulation" / "vendor" / "ns-3.44-src" / "build" / "lib"
        return None if vendor.is_dir() and shutil.which("g++") else "needs patched ns-3 libraries and g++ (Linux)"
    if req == "task9-traces":
        return None if (ROOT / T9DIR / "E_all-97303.patients.jsonl").exists() else \
            "Task 9 raw traces are generated data (not in Git); run task9-arm-E first or restore locally"
    if req == "joint-checkpoints":
        return None if (ROOT / "outputs/final-research/training-joint/joint-s331/best.pt").exists() else \
            "joint checkpoints absent; run train-joint first"
    if req == "long":
        return None
    if req == "linux":
        return None if sys.platform.startswith("linux") else "Linux only (fcntl/resource modules, tmux)"
    return f"unknown requirement {req}"


def substitute(items: list[str], values: dict[str, str]) -> list[str]:
    out = []
    for item in items:
        for key, value in values.items():
            item = item.replace("{" + key + "}", value)
        out.append(item)
    return out


def override_seeds(cmd: list[str], flag: str, seeds: list[str]) -> list[str]:
    if flag not in cmd:
        return cmd + [flag, *seeds]
    i = cmd.index(flag) + 1
    j = i
    while j < len(cmd) and not cmd[j].startswith("--"):
        j += 1
    return cmd[:i] + seeds + cmd[j:]


def build_commands(exp: dict, mode: str, values: dict[str, str], seeds: list[str] | None) -> list[list[str]]:
    if "base" in exp:  # persistent ns-3 arms: one command per seed
        seed_list = seeds or (exp["smoke_seeds"] if mode == "smoke" else exp["seed_list"])
        duration = exp["smoke_duration"] if mode == "smoke" else exp["duration"]
        cmds = []
        for seed in seed_list:
            v = dict(values, SEED=str(seed), ARM=exp["arm"], DURATION=duration)
            cmds.append(substitute(exp["base"] + exp.get("add", []), v))
        return cmds
    template = exp.get("smoke") if mode == "smoke" else exp.get("full")
    if template is None:
        return []
    cmd = substitute(template, values)
    if seeds and exp.get("seed_flag"):
        cmd = override_seeds(cmd, exp["seed_flag"], [str(s) for s in seeds])
    return [cmd]


def prepare(exp: dict, out: Path, values: dict[str, str], dry: bool, resume: bool) -> None:
    kind = exp.get("prepare")
    if kind == "mahdrl_campaign":
        target = out / "campaign.json"
        if target.exists():
            return
        raw = json.loads((ROOT / "MAHDRL Training/configs/training-10000.json").read_text())
        raw["output_directory"] = str(out)
        if not dry:
            target.write_text(json.dumps(raw, indent=2) + "\n")
    elif kind == "build_mbb":
        binary = Path(values["OUTROOT"]) / "build" / "hospital-ns3-mbb"
        if binary.exists():
            return
        nsroot = ROOT / "NS-3 Simulation"
        lib = nsroot / "build" / "recovery-library-v2" / "lib"
        nsb = nsroot / "vendor" / "ns-3.44-src" / "build"
        cmd = ["g++", "-std=c++20", "-O2", "-Wall", "-Wextra", "-Wno-unused-parameter", f"-I{nsb}/include",
               str(ROOT / T9DIR / "hospital-ns3-mbb.cc"), f"-L{lib}", f"-L{nsb}/lib", f"-Wl,-rpath,{lib}",
               f"-Wl,-rpath,{nsb}/lib", f"-Wl,-rpath-link,{nsb}/lib",
               *[f"-lns3.44-{m}-optimized" for m in ("applications", "wifi", "bridge", "csma", "internet",
                                                     "propagation", "mobility", "network", "core")],
               "-o", str(binary)]
        print("    prepare:", " ".join(cmd))
        if not dry:
            binary.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(cmd, check=True)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=("dry-run", "smoke", "full"), default="dry-run")
    ap.add_argument("--only", nargs="+", metavar="ID", help="experiment ids (see --list)")
    ap.add_argument("--group", nargs="+", help="experiment groups (tests, energy, network, ris, coexistence, "
                                               "algorithms, training, icu, ns3, task8, task9, task10)")
    ap.add_argument("--exclude", nargs="+", default=[], metavar="ID")
    ap.add_argument("--output-dir", type=Path, help="default: reproduction-outputs/<UTC timestamp>")
    ap.add_argument("--seeds", nargs="+", help="override the experiment's seed list where supported")
    ap.add_argument("--resume", action="store_true", help="reuse an output directory; skip completed "
                                                         "experiments and resume supported trainers")
    ap.add_argument("--include-long", action="store_true", help="include multi-hour training/outage runs")
    ap.add_argument("--continue-on-error", action="store_true")
    ap.add_argument("--timeout-hours", type=float, default=None)
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    if args.list:
        for e in EXPERIMENTS:
            print(f"{e['id']:32} {e['group']:12} {e['status']:14} {e['title']}")
        return 0

    selected = [e for e in EXPERIMENTS
                if (not args.only or e["id"] in args.only)
                and (not args.group or e["group"] in args.group)
                and e["id"] not in args.exclude]
    unknown = set(args.only or []) - {e["id"] for e in EXPERIMENTS}
    if unknown:
        ap.error(f"unknown experiment id(s): {', '.join(sorted(unknown))}")
    if not args.only and not args.include_long:
        selected = [e for e in selected if "long" not in e["requires"]]

    outroot = (args.output_dir or ROOT / "reproduction-outputs" / now())
    outroot = (outroot if outroot.is_absolute() else ROOT / outroot).resolve()
    if is_protected(outroot):
        print(f"REFUSED: {outroot} is inside a protected research-output directory.", file=sys.stderr)
        return 2
    dry = args.mode == "dry-run"
    values = {"PY": sys.executable, "ROOT": str(ROOT), "OUTROOT": str(outroot), "SEP": os.pathsep,
              "NS3BIN": str(NS3BIN), "WHEELBIN": str(WHEELBIN), "T9DIR": str(ROOT / T9DIR)}
    if not dry:
        outroot.mkdir(parents=True, exist_ok=True)
    print(f"mode={args.mode} output={outroot} experiments={len(selected)}")

    summary = {"started_utc": now(), "mode": args.mode, "output": str(outroot), "python": sys.version,
               "seeds_override": args.seeds, "results": []}
    failures = 0
    for exp in selected:
        out = outroot / exp["outdir"]
        record = {"id": exp["id"], "status_class": exp["status"], "output": str(out)}
        status_file = out / "reproduction-status.json"
        print(f"\n== {exp['id']}  [{exp['status']}]  {exp['title']}")
        if exp.get("in_place_only"):
            record.update(result="SKIPPED", reason="script writes only inside outputs/; run manually in a clean clone")
            print("   SKIPPED:", record["reason"])
            summary["results"].append(record); continue
        reasons = [r for r in (check_requirement(q) for q in exp["requires"]) if r]
        missing = [p for p in exp.get("inputs", []) if not (ROOT / p).exists()]
        if missing:
            reasons.append("missing inputs: " + ", ".join(missing))
        exp_values = dict(values, OUT=str(out))
        cmds = build_commands(exp, "smoke" if args.mode == "smoke" else "full", exp_values, args.seeds)
        if not cmds and args.mode == "smoke":
            record.update(result="SKIPPED", reason="no smoke variant; run with --mode full")
            print("   SKIPPED:", record["reason"]); summary["results"].append(record); continue
        if not cmds:
            reasons.append("no command")
        if status_file.exists() and json.loads(status_file.read_text()).get("result") == "PASS" and args.resume:
            record.update(result="SKIPPED", reason="already completed (resume)")
            print("   already completed; skipping"); summary["results"].append(record); continue
        if out.exists() and any(out.iterdir()) and not args.resume and not dry:
            reasons.append(f"{out} is not empty; use a new --output-dir or --resume")
        for cmd in cmds:
            print("   $", subprocess.list2cmdline(cmd))
        if reasons:
            record.update(result="SKIPPED" if dry else "BLOCKED", reason="; ".join(reasons))
            print("   NOT RUNNABLE:", record["reason"])
            if not dry:
                failures += 1
            summary["results"].append(record); continue
        if dry:
            record["result"] = "PLANNED"; summary["results"].append(record); continue

        out.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, OMP_NUM_THREADS=os.environ.get("OMP_NUM_THREADS", "6"),
                   OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", PYTHONUNBUFFERED="1",
                   INTEGRATION_LOG=str(out / "integration-tests.log"),
                   RESUME="--resume" if args.resume and exp.get("resume_env") else "")
        for key, value in exp.get("env", {}).items():
            value = substitute([value], exp_values)[0]
            env[key] = value + (os.pathsep + env[key] if key == "PYTHONPATH" and env.get(key) else "")
        started = time.time()
        result = "PASS"
        try:
            prepare(exp, out, exp_values, dry, args.resume)
            with (out / "stdout.log").open("a", encoding="utf-8") as log:
                for cmd in cmds:
                    if args.resume and exp.get("resume_flag") and "--resume" not in cmd and \
                            any(out.rglob("latest.pt")):
                        cmd = cmd + [exp["resume_flag"]]
                    log.write(f"\n$ {subprocess.list2cmdline(cmd)}\n"); log.flush()
                    proc = subprocess.run(cmd, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                                          timeout=args.timeout_hours * 3600 if args.timeout_hours else None)
                    if proc.returncode:
                        result = f"FAIL (exit {proc.returncode})"; break
        except Exception as error:  # noqa: BLE001 - report every failure
            result = f"FAIL ({type(error).__name__}: {error})"
        record.update(result=result, seconds=round(time.time() - started, 1),
                      commands=[subprocess.list2cmdline(c) for c in cmds], log=str(out / "stdout.log"))
        produced = [p for p in out.rglob("*") if p.is_file() and p.name not in ("stdout.log",)]
        record["files"] = len(produced)
        status_file.write_text(json.dumps(record, indent=2) + "\n")
        print(f"   {result} in {record['seconds']} s; {len(produced)} files; log {out / 'stdout.log'}")
        summary["results"].append(record)
        if result != "PASS":
            failures += 1
            if not args.continue_on_error:
                break

    summary["finished_utc"] = now()
    counts: dict[str, int] = {}
    for r in summary["results"]:
        counts[r["result"].split()[0]] = counts.get(r["result"].split()[0], 0) + 1
    summary["counts"] = counts
    print("\nSummary:", counts)
    if not dry:
        (outroot / "reproduction-summary.json").write_text(json.dumps(summary, indent=2) + "\n")
        bad = [r for r in summary["results"] if r["result"] not in ("PASS", "PLANNED", "SKIPPED")]
        (outroot / "FAILURES.md").write_text("# Reproduction failures\n\n" + (
            "\n".join(f"- **{r['id']}**: {r['result']} {r.get('reason', '')} (log: {r.get('log', '-')})" for r in bad)
            or "None.") + "\n")
        print("Summary file:", outroot / "reproduction-summary.json")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
