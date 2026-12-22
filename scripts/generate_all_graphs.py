#!/usr/bin/env python3
"""Generate figures from a reproduction run using the project's own plotting scripts.

  python scripts/generate_all_graphs.py --run reproduction-outputs/<stamp>             # dry run
  python scripts/generate_all_graphs.py --run reproduction-outputs/<stamp> --execute
  python scripts/generate_all_graphs.py --run reproduction-outputs/<stamp> --only final-figures --execute

Figures are written inside the run directory. Preserved results under
outputs/ and NS-3 Simulation/{results,graphs} are refused as targets.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from reproduction_catalog import GRAPHS, by_id  # noqa: E402
from reproduce_all_results import is_protected  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", type=Path, required=True, help="reproduction output directory")
    ap.add_argument("--only", nargs="+", choices=[g["id"] for g in GRAPHS])
    ap.add_argument("--execute", action="store_true", help="run the commands (default: dry run)")
    args = ap.parse_args()

    run = (args.run if args.run.is_absolute() else ROOT / args.run).resolve()
    if is_protected(run):
        print(f"REFUSED: {run} is a protected research-output directory.", file=sys.stderr)
        return 2
    if not run.is_dir():
        print(f"run directory not found: {run}", file=sys.stderr)
        return 2
    values = {"PY": sys.executable, "OUTROOT": str(run), "ROOT": str(ROOT)}
    failures = 0
    for graph in GRAPHS:
        if args.only and graph["id"] not in args.only:
            continue
        cmd = []
        for item in graph["cmd"]:
            for key, value in values.items():
                item = item.replace("{" + key + "}", value)
            cmd.append(item)
        missing = [n for n in graph.get("needs", []) if not (run / by_id(n)["outdir"]).is_dir()]
        print(f"== {graph['id']}: {graph['title']}\n   $ {subprocess.list2cmdline(cmd)}")
        if missing:
            print(f"   note: inputs from {', '.join(missing)} may be absent; the script reports what it skips")
        if not args.execute:
            continue
        log = run / f"graphs-{graph['id']}.log"
        with log.open("w", encoding="utf-8") as handle:
            code = subprocess.run(cmd, cwd=ROOT, stdout=handle, stderr=subprocess.STDOUT,
                                  env=dict(os.environ, MPLBACKEND="Agg")).returncode
        print(f"   {'PASS' if code == 0 else f'FAIL (exit {code})'}; log {log}")
        failures += code != 0
    if not args.execute:
        print("\nDry run only. Add --execute to generate figures.")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
