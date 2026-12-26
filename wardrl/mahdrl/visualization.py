"""Figures from a validation JSON (the frozen final one or a new evaluation).

Writes PNG and SVG into a caller-chosen folder; frozen evidence folders are refused.
The frozen publication figures in ``outputs/mahdrl-final-gap0093-20261225/figures``
remain the reference and are never regenerated in place.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .config import ROOT  # noqa: E402
from .evaluation import assert_writable_output  # noqa: E402

FROZEN_VALIDATION = ROOT / "outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json"
LABELS = {"random": "Random", "fixed": "Fixed", "heuristic": "Heuristic", "greedy": "Greedy", "dqn": "DQN",
          "ddpg": "DDPG", "qmix": "QMIX", "dueling-per-dqn": "Dueling-PER-DQN",
          "mahdrl-ddm": "MAHDRL-DDM", "mahdrl-ddm-v4": "MAHDRL-DDM"}


def _save(fig, out: Path, stem: str) -> list[Path]:
    paths = []
    for ext in ("png", "svg"):
        p = out / f"{stem}.{ext}"
        fig.savefig(p, bbox_inches="tight", dpi=160)
        paths.append(p)
    plt.close(fig)
    return paths


def plot_validation(validation_json: str | Path = FROZEN_VALIDATION, out_dir: str | Path = "mahdrl-figures") -> list[Path]:
    out = assert_writable_output(Path(out_dir))
    out.mkdir(parents=True, exist_ok=True)
    data = json.loads(Path(validation_json).read_text())
    c30 = data["controllers_30s"]
    names = sorted(c30, key=lambda k: c30[k]["mean_return"])
    written: list[Path] = []

    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.barh([LABELS.get(n, n) for n in names], [c30[n]["mean_return"] for n in names],
            xerr=[c30[n]["std_return"] for n in names], color="#64748b", capsize=2)
    ax.set_xlabel("Mean episode return, 30 s combined worst case (higher is better)")
    ax.set_title(f"Controller return, seeds {data['eval_seeds']}")
    written += _save(fig, out, "return_by_controller")

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
    a1.barh([LABELS.get(n, n) for n in names], [c30[n]["mean_gw_handovers"] for n in names], color="#1d4ed8")
    a1.set_xlabel("Gateway handovers per episode")
    a2.barh([LABELS.get(n, n) for n in names], [c30[n]["mean_ris_switches"] for n in names], color="#0f766e")
    a2.set_xlabel("RIS code switches per episode")
    fig.suptitle("Switching, 30 s combined worst case")
    written += _save(fig, out, "switching_by_controller")

    rob = data.get("robustness_11_scenarios_30s")
    if rob:
        sc = list(rob)
        fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
        a1.barh(sc, [rob[s]["mean_icu_pdr"] * 100 for s in sc], color="#047857")
        a1.set_xlim(99.0, 100.05)
        a1.set_xlabel("ICU packet delivery ratio (%)")
        a2.barh(sc, [rob[s]["avg_neutral"] for s in sc], color="#b45309")
        a2.set_xlim(100, 110.5)
        a2.set_xlabel("Energy-neutral patients (of 110), 30 s window")
        fig.suptitle("MAHDRL-DDM across the 11 robustness scenarios")
        written += _save(fig, out, "robustness_scenarios")
    return written
