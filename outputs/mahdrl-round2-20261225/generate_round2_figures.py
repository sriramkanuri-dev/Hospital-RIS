"""Generate final Round 2 MAHDRL figures (PNG 300 DPI, SVG, PDF, CSV)."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from wardrl.version4 import HospitalV4Env, rectenna_efficiency_from_power_w
from wardrl.version4.ble_link_v4 import ble_per_from_sinr_db

ORIG = ROOT / "outputs/version4-20261225/original_task387_snapshot"
R1 = ROOT / "outputs/mahdrl-round1-20261225"
R2 = ROOT / "outputs/mahdrl-round2-20261225"
FIG = R2 / "figures"
FIG.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.size": 9, "axes.titlesize": 10, "axes.labelsize": 9,
    "legend.fontsize": 7.5, "figure.dpi": 150, "savefig.bbox": "tight",
})


def save_fig(fig: plt.Figure, name: str, rows: list[dict] | None = None) -> None:
    for ext in ("png", "svg", "pdf"):
        fig.savefig(FIG / f"{name}.{ext}", dpi=300 if ext == "png" else None)
    plt.close(fig)
    if rows:
        with (FIG / f"{name}.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader(); w.writerows(rows)


def main() -> None:
    ev_orig = json.loads((ORIG / "eval_combined_worst_case_30seeds.json").read_text())
    ev_r1 = json.loads((R1 / "eval_combined_worst_case_99101_99130.json").read_text())
    ev_r2 = json.loads((R2 / "eval_combined_worst_case_99201_99230.json").read_text())
    rob = json.loads((R2 / "scenario_robustness_99201_99230.json").read_text())
    abl = json.loads((R2 / "ablation_99201_99230.json").read_text())

    # 1. Topology with 5 distributed chargers
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.set_xlim(0, 12); ax.set_ylim(0, 6); ax.set_aspect("equal")
    ax.set_title("MAHDRL Ward 11 ICU Topology — 5 Distributed Chargers (<=4 W EIRP), Dual 512-el RIS & BLE Gateways")
    ax.set_xlabel("X (m)"); ax.set_ylabel("Y (m)")
    ax.add_patch(mpatches.Rectangle((0.2, 0.2), 11.6, 5.6, fill=False, lw=1.8, ec="#334155"))
    env = HospitalV4Env(config_path=ROOT / "configs/version4/hospital_v4_5charger.json", scenario="stationary")
    beds = env.channel.base_bed_pos
    ax.scatter(beds[:, 0], beds[:, 1], s=140, c="#2563eb", marker="s", label="Beds 101–110 (5 Hz BLE)", zorder=3)
    for i, (x, y, _) in enumerate(beds):
        ax.text(x, y - 0.38, f"P{101+i}", ha="center", va="top", fontsize=7.5)
    ax.scatter([env.channel.gw_primary[0]], [env.channel.gw_primary[1]], s=180, c="#16a34a", marker="^", label="Primary BLE GW")
    ax.scatter([env.channel.gw_backup[0]], [env.channel.gw_backup[1]], s=180, c="#ea580c", marker="^", label="Backup BLE GW")
    cp = env.channel.charger_pos
    ax.scatter(cp[:, 0], cp[:, 1], s=190, c="#eab308", marker="D", ec="#713f12", label="5 Distributed RF Chargers (<=4 W)")
    for p in range(2):
        rc = env.channel.ris_centers[p]
        ax.add_patch(mpatches.Rectangle((rc[0] - 1.0, rc[1] - 0.12), 2.0, 0.24, fc="#7c3aed", ec="#4c1d95"))
        ax.text(rc[0], rc[1] + (0.28 if p == 0 else -0.35), f"RIS Panel {p+1} (512 el, 2-bit)", ha="center", fontsize=7.5, color="#4c1d95")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=4, frameon=True); ax.grid(True, alpha=0.25)
    save_fig(fig, "fig01_hospital_5charger_topology")

    # 2. Final 9-controller comparison (99201-99230)
    ctrls = ev_r2["controllers"]; names = list(ctrls.keys()); x = np.arange(len(names))
    colors = ["#94a3b8", "#475569", "#0891b2", "#eab308", "#64748b", "#ea580c", "#16a34a", "#2563eb", "#7c3aed"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.0))
    ax1.bar(x, [ctrls[n]["mean_return"] for n in names], yerr=[ctrls[n]["std_return"] for n in names], capsize=3, color=colors)
    ax1.set_xticks(x); ax1.set_xticklabels(names, rotation=32, ha="right"); ax1.set_ylabel("Mean Return")
    ax1.set_title("Round 2 Final Return (99201–99230, 5-Charger)"); ax1.grid(axis="y", alpha=0.3)
    ax2.bar(x, [ctrls[n]["icu_violation_rate_pct"] for n in names], color=colors)
    ax2.set_xticks(x); ax2.set_xticklabels(names, rotation=32, ha="right"); ax2.set_ylabel("ICU Violation Rate (%)")
    ax2.set_title("ICU AoI > 500 ms Violation Rate"); ax2.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig02_final_controller_comparison", [{"controller": n, **ctrls[n]} for n in names])

    # 3. PDR & Energy Neutrality
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.0))
    pdrs = [ctrls[n]["mean_icu_pdr"] * 100.0 for n in names]
    ax1.bar(x, pdrs, color=colors); ax1.axhline(99.9, color="red", ls="--", lw=1.2, label="99.9% target")
    ax1.set_xticks(x); ax1.set_xticklabels(names, rotation=32, ha="right"); ax1.set_ylim(min(97.0, min(pdrs) - 0.5), 100.15)
    ax1.set_ylabel("ICU PDR (%)"); ax1.set_title("ICU Packet Delivery Ratio"); ax1.legend(); ax1.grid(axis="y", alpha=0.3)
    ax2.bar(x, [ctrls[n]["mean_all_neutral"] for n in names], color=colors); ax2.axhline(110.0, color="green", ls="--", lw=1.2, label="110/110 target")
    ax2.set_xticks(x); ax2.set_xticklabels(names, rotation=32, ha="right"); ax2.set_ylabel("Neutral Patients / 110")
    ax2.set_title("Energy Neutrality (5-Charger Distributed)"); ax2.legend(); ax2.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig03_final_pdr_and_neutrality")

    # 4. Statistical CI
    st = ev_r2["statistical_comparisons"]; keys = list(st.keys()); y = np.arange(len(keys))
    means = [st[k]["mean_diff"] for k in keys]
    lo = [st[k]["mean_diff"] - st[k]["ci95_low"] for k in keys]
    hi = [st[k]["ci95_high"] - st[k]["mean_diff"] for k in keys]
    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    ax.errorbar(means, y, xerr=[lo, hi], fmt="o", color="#7c3aed", ecolor="#334155", capsize=4, lw=1.5)
    ax.axvline(0.0, color="red", ls="--", lw=1.0)
    ax.set_yticks(y); ax.set_yticklabels([k.replace("mahdrl_vs_", "vs ") for k in keys])
    ax.set_xlabel("Paired Return Difference (MAHDRL-DDM − Baseline), 95% Bootstrap CI")
    ax.set_title("Round 2 Statistical Forest Plot (99201–99230)")
    ax.grid(axis="x", alpha=0.3)
    save_fig(fig, "fig04_statistical_ci", [{"comparison": k, **st[k]} for k in keys])

    # 5. Robustness (11 Scenarios)
    scs = list(rob.keys()); sx = np.arange(len(scs)); w = 0.20
    fig, ax = plt.subplots(figsize=(11.2, 4.2))
    rrows = []
    for i, (ctrl, col) in enumerate([("fixed", "#475569"), ("heuristic", "#0891b2"), ("greedy", "#eab308"), ("mahdrl-ddm-v4", "#7c3aed")]):
        ax.bar(sx + (i - 1.5) * w, [rob[sc][ctrl]["mean_return"] for sc in scs], width=w, label=ctrl, color=col)
        for sc in scs:
            rrows.append({"scenario": sc, "controller": ctrl, **rob[sc][ctrl]})
    ax.set_xticks(sx); ax.set_xticklabels(scs, rotation=28, ha="right"); ax.set_ylabel("Mean Return")
    ax.set_title("Round 2 Cross-Scenario Robustness (11 Scenarios, 99201–99230)")
    ax.legend(ncol=4); ax.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig05_final_robustness", rrows)

    # 6. Ablation (9 Configs)
    anames = list(abl.keys()); axx = np.arange(len(anames))
    cols = ["#7c3aed" if n == "full_mahdrl_ddm_v4" else "#64748b" for n in anames]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.8, 4.0))
    ax1.bar(axx, [abl[n]["mean_return"] for n in anames], color=cols)
    ax1.set_xticks(axx); ax1.set_xticklabels(anames, rotation=32, ha="right"); ax1.set_ylabel("Mean Return")
    ax1.set_title("Round 2 Ablation — Return"); ax1.grid(axis="y", alpha=0.3)
    ax2.bar(axx, [abl[n]["mean_all_neutral"] for n in anames], color=cols)
    ax2.set_xticks(axx); ax2.set_xticklabels(anames, rotation=32, ha="right"); ax2.set_ylabel("Neutral Patients / 110")
    ax2.set_title("Round 2 Ablation — Energy Neutrality"); ax2.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig06_final_ablation", [{"variant": n, **abl[n]} for n in anames])

    # 7. Progression: Original (task-387) -> Round 1 (2-charger) -> Round 2 (5-charger + TX guard)
    d0 = ev_orig["controllers"]["mahdrl-ddm-v4"]
    d1 = ev_r1["controllers"]["mahdrl-ddm-v4"]
    d2 = ev_r2["controllers"]["mahdrl-ddm-v4"]
    stages = ["Original\n(2-ch, t387)", "Round 1\n(2-ch, fixed)", "Round 2\n(5-ch + guard)"]
    panels = [
        ("Mean Return", [d0["mean_return"], d1["mean_return"], d2["mean_return"]]),
        ("ICU Viol Rate (%)", [100.0 * d0["icu_violations"] / d0["icu_pairs"], d1["icu_violation_rate_pct"], d2["icu_violation_rate_pct"]]),
        ("ICU PDR (%)", [d0["mean_icu_pdr"] * 100.0, d1["mean_icu_pdr"] * 100.0, d2["mean_icu_pdr"] * 100.0]),
        ("Energy-Neutral (/110)", [d0["mean_all_neutral"], d1["mean_all_neutral"], d2["mean_all_neutral"]]),
    ]
    fig, axes = plt.subplots(1, 4, figsize=(11.4, 3.2))
    for i, ax in enumerate(axes):
        ax.bar(stages, panels[i][1], color=["#94a3b8", "#3b82f6", "#7c3aed"])
        ax.set_title(panels[i][0], fontsize=8.8); ax.grid(axis="y", alpha=0.3)
    fig.suptitle("MAHDRL-DDM Final Progression Across Independent Test Sets", fontsize=10)
    save_fig(fig, "fig07_optimization_progression", [
        {"metric": panels[i][0], "original_task387": round(panels[i][1][0], 4), "round1": round(panels[i][1][1], 4), "round2_final": round(panels[i][1][2], 4)}
        for i in range(4)
    ])
    print(f"Generated 7 final Round 2 publication figures (PNG/SVG/PDF/CSV) in {FIG}")


if __name__ == "__main__":
    main()
