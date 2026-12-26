"""MAHDRL command-line interface (one active system; no version selection needed).

    mahdrl doctor                       check environment, topology, checkpoints, checksums
    mahdrl simulate [--controller C] [--train-seed N] [--scenario S] [--seed N] [--duration S]
    mahdrl evaluate --out DIR [--workers N] [--seeds A-B] [--controllers C,...] [--no-300s] [--no-robustness]
    mahdrl compare [--input JSON]       print the controller table (default: frozen final results)
    mahdrl train --algo A --seed N --out DIR [--episodes N] | --dry-run
    mahdrl test [pytest args]           run the regression suite
    mahdrl plot --out DIR [--input JSON]
    mahdrl report --out DIR [--input JSON]

Run through ``scripts/mahdrl``. Outputs go only to folders you name; the frozen evidence
folders and checkpoints are refused as output targets.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FINAL_OUT = ROOT / "outputs/mahdrl-final-gap0093-20261225"
FROZEN_VALIDATION = FINAL_OUT / "FINAL_VALIDATION_100801.json"


def _verify_sums(sums_file: Path) -> tuple[int, list[str]]:
    ok, bad = 0, []
    for line in sums_file.read_text().splitlines():
        if not line.strip():
            continue
        digest, rel = line.split(maxsplit=1)
        path = ROOT / rel.strip()
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
            ok += 1
        else:
            bad.append(rel.strip())
    return ok, bad


def cmd_doctor(_args: argparse.Namespace) -> int:
    import torch

    from wardrl.mahdrl import CANONICAL_CONFIG, HospitalEnv, verify_topology
    from wardrl.mahdrl.checkpoints import LEARNED, TRAIN_SEEDS, checkpoint_path
    from wardrl.mahdrl.config import FROZEN_SOURCE_CONFIG, load_config, physics_view

    env = HospitalEnv(episode_duration_s=30.0)
    topo = verify_topology(env)
    cfg_same = physics_view(load_config(CANONICAL_CONFIG)) == physics_view(load_config(FROZEN_SOURCE_CONFIG))
    missing = [str(checkpoint_path(a, s).relative_to(ROOT)) for a in LEARNED for s in TRAIN_SEEDS
               if not checkpoint_path(a, s).exists()]
    sums_ok, sums_bad = _verify_sums(FINAL_OUT / "SHA256SUMS")
    hw_status = "NOT VERIFIED"
    hw_py = ROOT / "PHYSICAL_HARDWARE_VERIFICATION/bench/bench_validate.py"
    if hw_py.exists():
        p = subprocess.run([sys.executable, str(hw_py), "--detect"], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            try:
                hw_status = json.loads(p.stdout)["detection"]["status"]
            except (ValueError, KeyError):
                pass
    report = {
        "project": "MAHDRL",
        "python": sys.version.split()[0],
        "torch": torch.__version__,
        "cuda_available": bool(torch.cuda.is_available()),
        "config": str(CANONICAL_CONFIG.relative_to(ROOT)),
        "config_matches_final_evaluated_config": cfg_same,
        "wards": topo["measured"]["wards"],
        "patients": topo["measured"]["patients"],
        "topology": topo["measured"],
        "topology_ok": topo["ok"],
        "unit_modulus_error": float(env.channel.unit_modulus_error),
        "final_checkpoints_present": f"{len(LEARNED) * len(TRAIN_SEEDS) - len(missing)}/{len(LEARNED) * len(TRAIN_SEEDS)}",
        "final_evidence_checksums_ok": f"{sums_ok}/{sums_ok + len(sums_bad)}",
        "physical_hardware_status": hw_status,
    }
    if missing:
        report["missing_checkpoints"] = missing
    if sums_bad:
        report["checksum_mismatches"] = sums_bad
    healthy = bool(topo["ok"] and cfg_same and not missing and not sums_bad and env.channel.unit_modulus_error == 0.0)
    report["status"] = "OK" if healthy else "PROBLEMS FOUND"
    print(json.dumps(report, indent=2))
    return 0 if healthy else 1


def cmd_simulate(args: argparse.Namespace) -> int:
    from wardrl.mahdrl.evaluation import run_episode

    s = run_episode(args.controller, args.train_seed, args.seed, args.duration, args.scenario)
    s["return"] = round(s["return"], 4)
    print(json.dumps(s, indent=2, default=float))
    return 0


def _parse_seeds(text: str) -> list[int]:
    if "-" in text:
        a, b = text.split("-", 1)
        return list(range(int(a), int(b) + 1))
    return [int(x) for x in text.split(",") if x]


def cmd_evaluate(args: argparse.Namespace) -> int:
    from wardrl.mahdrl.evaluation import run_final_validation

    ctrls = args.controllers.split(",") if args.controllers else None
    res = run_final_validation(args.out, _parse_seeds(args.seeds), args.workers,
                               include_300s=not args.no_300s, include_robustness=not args.no_robustness,
                               controllers=ctrls)
    print(f"wrote {Path(args.out) / 'FINAL_VALIDATION.json'} ({res['elapsed_s']} s)")
    return _print_table(res, Path(args.out) / "FINAL_VALIDATION.json")


def _print_table(data: dict, source: Path) -> int:
    print(f"Source: {source} | Seeds: {data['eval_seeds']}")
    print(f"{'Controller':18s} {'Return':>9s} {'ICU viol':>10s} {'ICU PDR':>9s} {'Neutral':>11s} {'HO/ep':>7s} {'RIS sw/ep':>9s}")
    for name, c in data["controllers_30s"].items():
        label = "mahdrl-ddm" if name == "mahdrl-ddm-v4" else name
        print(f"{label:18s} {c['mean_return']:9.3f} {c['icu_violations']:4d}/{c['icu_pairs']:<5d} {c['mean_icu_pdr']:9.6f} "
              f"{c['avg_neutral']:7.2f}/110 {c['mean_gw_handovers']:7.2f} {c['mean_ris_switches']:9.2f}")
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    path = Path(args.input)
    return _print_table(json.loads(path.read_text()), path)


def cmd_train(args: argparse.Namespace) -> int:
    from wardrl.mahdrl import training

    if args.dry_run:
        print(json.dumps(training.plan(episodes=args.episodes), indent=2))
        return 0
    if not (args.algo and args.out is not None and args.seed is not None):
        print("mahdrl train needs --algo, --seed and --out (or --dry-run)", file=sys.stderr)
        return 2
    print(json.dumps(training.train(args.algo, args.seed, args.out, episodes=args.episodes), indent=2))
    return 0


def cmd_test(args: argparse.Namespace) -> int:
    return subprocess.run([str(ROOT / "scripts/run-tests.sh"), *args.pytest_args], check=False).returncode


def cmd_plot(args: argparse.Namespace) -> int:
    from wardrl.mahdrl.visualization import plot_validation

    for p in plot_validation(args.input, args.out):
        print(p)
    return 0


def cmd_report(args: argparse.Namespace) -> int:
    from wardrl.mahdrl import TITLE
    from wardrl.mahdrl.evaluation import assert_writable_output

    out = assert_writable_output(Path(args.out))
    out.mkdir(parents=True, exist_ok=True)
    data = json.loads(Path(args.input).read_text())
    lines = [f"# {TITLE}", "", f"Results from `{args.input}` (evaluation seeds {data['eval_seeds']}).", "",
             "## 30 s combined worst case", "",
             "| Controller | Mean return | Std | ICU AoI violations | ICU PDR | Energy-neutral (of 110) | Handovers/ep | RIS switches/ep |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for name, c in data["controllers_30s"].items():
        label = "MAHDRL-DDM" if name.startswith("mahdrl") else name
        lines.append(f"| {label} | {c['mean_return']:.3f} | {c['std_return']:.3f} | {c['icu_violations']}/{c['icu_pairs']} | "
                     f"{c['mean_icu_pdr'] * 100:.3f}% | {c['avg_neutral']:.2f} (min {c['min_neutral']}) | "
                     f"{c['mean_gw_handovers']:.2f} | {c['mean_ris_switches']:.2f} |")
    comps = data.get("statistical_comparisons_30s")
    if comps:
        lines += ["", "## Paired comparisons (Holm-Bonferroni)", "",
                  "| Comparison | Mean diff | 95% CI | Cohen's d | p (Holm) | Significant |", "|---|---:|---|---:|---:|---|"]
        for k, v in comps.items():
            lines.append(f"| {k} | {v['mean_diff']:+.3f} | [{v['ci95_low']:+.3f}, {v['ci95_high']:+.3f}] | "
                         f"{v['cohens_d']:+.2f} | {v['p_holm']:.2e} | {v['significant_005']} |")
    m300 = data.get("mahdrl_300s")
    if m300:
        lines += ["", "## MAHDRL-DDM, 300 s combined worst case", "",
                  f"Return {m300['mean_return']:.3f}; ICU AoI violations {m300['icu_violations']}/{m300['icu_pairs']}; "
                  f"ICU PDR {m300['mean_icu_pdr'] * 100:.3f}%; energy-neutral {m300['avg_neutral']:.2f}/110 (min {m300['min_neutral']})."]
    rob = data.get("robustness_11_scenarios_30s")
    if rob:
        lines += ["", "## MAHDRL-DDM robustness, 30 s", "", "| Scenario | ICU AoI violations | ICU PDR | Energy-neutral (of 110) |",
                  "|---|---:|---:|---:|"]
        for sc, v in rob.items():
            lines.append(f"| {sc} | {v['icu_violations']}/{v['icu_pairs']} | {v['mean_icu_pdr'] * 100:.3f}% | "
                         f"{v['avg_neutral']:.2f} (min {v['min_neutral']}) |")
    lines += ["", "Simulation results only. Physical hardware measurement and Bluetooth SIG qualification are not verified.",
              "The strict 30 s energy-neutrality target (110/110 in every 30 s window) is not met in the combined worst case.", ""]
    path = out / "RESULTS_REPORT.md"
    path.write_text("\n".join(lines))
    print(path)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="mahdrl", description="MAHDRL research command-line interface")
    sub = ap.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="Check environment, topology, checkpoints and evidence checksums").set_defaults(func=cmd_doctor)

    p = sub.add_parser("simulate", help="Run one deterministic evaluation episode with a frozen controller")
    p.add_argument("--controller", default="mahdrl-ddm")
    p.add_argument("--train-seed", type=int, default=0)
    p.add_argument("--scenario", default="combined_worst_case")
    p.add_argument("--seed", type=int, default=100801)
    p.add_argument("--duration", type=float, default=30.0)
    p.set_defaults(func=cmd_simulate)

    p = sub.add_parser("evaluate", help="Run the final evaluation protocol into a new folder")
    p.add_argument("--out", required=True)
    p.add_argument("--workers", type=int, default=12)
    p.add_argument("--seeds", default="100801-100830")
    p.add_argument("--controllers", default="")
    p.add_argument("--no-300s", action="store_true")
    p.add_argument("--no-robustness", action="store_true")
    p.set_defaults(func=cmd_evaluate)

    p = sub.add_parser("compare", help="Print the controller comparison table")
    p.add_argument("--input", default=str(FROZEN_VALIDATION))
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("train", help="Train one learned controller into a new folder (or --dry-run)")
    p.add_argument("--algo")
    p.add_argument("--seed", type=int)
    p.add_argument("--out")
    p.add_argument("--episodes", type=int, default=150)
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_train)

    p = sub.add_parser("test", help="Run the Python regression suite (extra args go to pytest)")
    p.add_argument("pytest_args", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_test)

    p = sub.add_parser("plot", help="Draw figures from a validation JSON into a new folder")
    p.add_argument("--input", default=str(FROZEN_VALIDATION))
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_plot)

    p = sub.add_parser("report", help="Write a Markdown results report from a validation JSON")
    p.add_argument("--input", default=str(FROZEN_VALIDATION))
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_report)

    args = ap.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
