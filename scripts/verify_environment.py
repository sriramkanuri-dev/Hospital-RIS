#!/usr/bin/env python3
"""Check that this machine can reproduce the Hospital-RIS / MAHDRL results.

  python scripts/verify_environment.py            # human-readable report
  python scripts/verify_environment.py --json report.json
  python scripts/verify_environment.py --strict   # non-zero exit on any warning

Read-only: it imports packages and parses files but writes nothing unless --json is given.
"""
from __future__ import annotations

import argparse
import importlib.metadata as md
import json
import platform
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from reproduction_catalog import EXPERIMENTS  # noqa: E402

ESSENTIAL_INPUTS = sorted({p for e in EXPERIMENTS for p in e.get("inputs", []) if not p.endswith("/")} | {
    "pyproject.toml", "requirements.lock.txt", "configs/hospital_v2_selected.json", "configs/hospital_v2.json",
    "configs/hospital_100_historical.json", "configs/synthetic_v0.yaml", "configs/synthetic_v0_stress.yaml",
    "configs/splits.yaml", "wardrl/hospital/data/rectenna-5p8ghz.csv", "validation/hospital-ns3.cc",
    "NS-3 Simulation/src/cpp/hospital-ns3.cc", "NS-3 Simulation/config/hospital_v2_selected.json",
    "NS-3 Simulation/scripts/build_ns3.sh", "NS-3 Simulation/scripts/build_recovery_library.py",
    "NS-3 Simulation/scripts/setup_ns3_vendor.sh", "NS-3 Simulation/vendor/patches/ns-3.44-hospital.patch",
    "NS-3 Simulation/vendor/ns-3.44.sha256", "MAHDRL Training/configs/training-10000.json",
})
# Outputs of earlier steps rather than repository inputs.
GENERATED = {"outputs/final-research/remaining-issues-resolution/task9-icu-mbb-20261220T233936Z/E_all-97303.patients.jsonl"}
IMPORTS = ["numpy", "scipy", "matplotlib", "yaml", "pydantic", "pandas", "pyarrow", "duckdb", "gymnasium",
           "pettingzoo", "torch", "fastapi", "uvicorn", "httpx", "pytest", "docx", "wardrl"]
TOOLS = {"g++": "ns-3 C++ build", "cmake": "ns-3 configure", "tmux": "detached training", "git": "cloning",
         "ngspice": "rectenna re-calibration (optional)", "uv": "Linux environment setup"}


def lock_pins() -> dict[str, str]:
    pins = {}
    path = ROOT / "requirements.lock.txt"
    if path.exists():
        for line in path.read_text().splitlines():
            if "==" in line and not line.startswith("#"):
                name, version = line.split("==", 1)
                pins[name.strip().lower().replace("_", "-")] = version.strip()
    return pins


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", type=Path)
    ap.add_argument("--strict", action="store_true")
    args = ap.parse_args()
    errors, warnings, info = [], [], {}

    info["platform"] = f"{platform.system()} {platform.release()} {platform.machine()}"
    info["python"] = sys.version.split()[0]
    if sys.version_info[:2] != (3, 11):
        errors.append(f"Python 3.11 is required (pyproject requires >=3.11,<3.12); found {info['python']}")

    for name in IMPORTS:
        try:
            __import__(name)
        except Exception as error:  # noqa: BLE001
            (warnings if name in ("docx", "wardrl") else errors).append(f"import {name} failed: {error}")

    pins, drift = lock_pins(), []
    for name, version in pins.items():
        try:
            installed = md.version(name)
        except md.PackageNotFoundError:
            if name not in ("ns3", "cppyy", "cppyy-backend", "cppyy-cling", "cpycppyy"):
                drift.append(f"{name} missing (lock {version})")
            continue
        if installed != version:
            drift.append(f"{name} {installed} != lock {version}")
    if drift:
        warnings.append(f"{len(drift)} package(s) differ from requirements.lock.txt: " + "; ".join(drift[:12]))
    info["package_drift"] = drift

    try:
        import torch
        info["torch"] = torch.__version__
        info["torch_cuda"] = bool(torch.cuda.is_available())
        info["torch_rocm"] = getattr(torch.version, "hip", None)
        info["torch_threads"] = torch.get_num_threads()
    except Exception:  # noqa: BLE001
        pass

    info["tools"] = {tool: bool(shutil.which(tool)) for tool in TOOLS}
    for tool, purpose in TOOLS.items():
        if not info["tools"][tool] and tool != "ngspice":
            warnings.append(f"{tool} not found ({purpose})")

    ns3bin = ROOT / "NS-3 Simulation/build/hospital-ns3"
    wheelbin = ROOT / "runs/ns3/hospital-ns3"
    info["ns3_persistent_binary"] = ns3bin.is_file()
    info["ns3_wheel_binary"] = wheelbin.is_file()
    if not ns3bin.is_file():
        warnings.append("NS-3 Simulation/build/hospital-ns3 absent: run setup_ns3_vendor.sh + build_ns3.sh (Linux)")

    missing = [p for p in ESSENTIAL_INPUTS if p not in GENERATED and not (ROOT / p).exists()]
    if missing:
        errors.append("missing essential inputs: " + ", ".join(missing))
    info["essential_inputs_checked"] = len(ESSENTIAL_INPUTS) - len(GENERATED & set(ESSENTIAL_INPUTS))

    bad_configs = []
    for path in sorted((ROOT / "configs").glob("*")) + sorted((ROOT / "NS-3 Simulation/config").rglob("*.json")):
        try:
            if path.suffix == ".json":
                json.loads(path.read_text())
            elif path.suffix in (".yaml", ".yml"):
                import yaml
                yaml.safe_load(path.read_text())
        except Exception as error:  # noqa: BLE001
            bad_configs.append(f"{path.relative_to(ROOT)}: {error}")
    if bad_configs:
        errors.append("unparseable configs: " + "; ".join(bad_configs))

    for title, items in (("ERROR", errors), ("WARN", warnings)):
        for item in items:
            print(f"[{title}] {item}")
    for key, value in info.items():
        if key != "package_drift":
            print(f"[INFO] {key}: {value}")
    verdict = "FAIL" if errors else ("PASS with warnings" if warnings else "PASS")
    print(f"\nEnvironment: {verdict}")
    if args.json:
        args.json.write_text(json.dumps(dict(verdict=verdict, errors=errors, warnings=warnings, info=info), indent=2))
    return 1 if errors or (args.strict and warnings) else 0


if __name__ == "__main__":
    raise SystemExit(main())
