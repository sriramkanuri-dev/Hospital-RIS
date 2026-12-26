"""Generate 12 publication-quality Version 4 figures (PNG 300 DPI, SVG, PDF, CSV).

Plots ONLY verified Version 4 outputs (and verified historical V1-V3 summaries).
No fabricated data, no decorative branding.
"""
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

OUT = ROOT / "outputs/version4-20261225"
FIG = OUT / "figures"
FIG.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.size": 9,
    "axes.titlesize": 10,
    "axes.labelsize": 9,
    "legend.fontsize": 7.5,
    "figure.dpi": 150,
    "savefig.bbox": "tight",
})


def save_fig(fig: plt.Figure, name: str, rows: list[dict] | None = None) -> None:
    for ext in ("png", "svg", "pdf"):
        fig.savefig(FIG / f"{name}.{ext}", dpi=300 if ext == "png" else None)
    plt.close(fig)
    if rows:
        csv_path = FIG / f"{name}.csv"
        with csv_path.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)


def fig01_hospital_architecture() -> None:
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.set_xlim(0, 12); ax.set_ylim(0, 6); ax.set_aspect("equal")
    ax.set_title("Ward 11 ICU Topology — 10 Beds, Dual 512-Element Passive RIS, Chargers & BLE Gateways")
    ax.set_xlabel("Ward X position (m)"); ax.set_ylabel("Ward Y position (m)")
    ax.add_patch(mpatches.Rectangle((0.2, 0.2), 11.6, 5.6, fill=False, lw=1.8, ec="#334155"))
    env = HospitalV4Env(scenario="stationary")
    beds = env.channel.base_bed_pos
    ax.scatter(beds[:, 0], beds[:, 1], s=140, c="#2563eb", marker="s", label="Patient Beds (101–110, 5 Hz BLE)", zorder=3)
    for i, (x, y, _) in enumerate(beds):
        ax.text(x, y - 0.38, f"P{101+i}", ha="center", va="top", fontsize=7.5)
    # Gateways
    ax.scatter([env.channel.gw_primary[0]], [env.channel.gw_primary[1]], s=180, c="#16a34a", marker="^", label="Primary BLE GW")
    ax.scatter([env.channel.gw_backup[0]], [env.channel.gw_backup[1]], s=180, c="#ea580c", marker="^", label="Backup BLE GW")
    # RF chargers
    cp = env.channel.charger_pos
    ax.scatter(cp[:, 0], cp[:, 1], s=200, c="#eab308", marker="D", ec="#713f12", label="2.4 GHz RF Chargers (<=4 W EIRP)")
    # Dual RIS panels
    rc = env.channel.ris_centers
    for p in range(2):
        ax.add_patch(mpatches.Rectangle((rc[p, 0] - 1.0, rc[p, 1] - 0.12), 2.0, 0.24, fc="#7c3aed", ec="#4c1d95"))
        ax.text(rc[p, 0], rc[p, 1] + (0.28 if p == 0 else -0.35), f"RIS Panel {p+1} (512 el, 2-bit)", ha="center", fontsize=7.5, color="#4c1d95")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=4, frameon=True)
    ax.grid(True, alpha=0.25)
    rows = [{"bed": f"P{101+i}", "x_m": round(float(beds[i, 0]), 2), "y_m": round(float(beds[i, 1]), 2), "z_m": 0.9} for i in range(10)]
    save_fig(fig, "fig01_hospital_architecture", rows)


def fig02_architecture_diagram() -> None:
    fig, ax = plt.subplots(figsize=(9.5, 4.4))
    ax.set_xlim(0, 10); ax.set_ylim(0, 5); ax.axis("off")
    ax.set_title("Genuine Hybrid Hierarchical MAHDRL-DDM (Version 4) — DQN + DDPG + QMIX Coordination")

    def box(x, y, w, h, text, fc, ec="#1e293b"):
        ax.add_patch(mpatches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.08", fc=fc, ec=ec, lw=1.4))
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=8.2)

    box(0.3, 2.0, 1.8, 1.2, "Ward Obs o_i\n(16-D local)\n+ Action Mask", "#e2e8f0")
    box(2.7, 3.0, 2.2, 1.15, "DDPG Actor mu(o_i)\nContinuous (duty, P_tx)\nPolyak Target", "#fef3c7", "#92400e")
    box(2.7, 0.95, 2.2, 1.35, "Double Dueling DQN\nQ_i(o_i, d_i, c_i)\nRIS (5) x GW (2)\nMasked + PER", "#dbeafe", "#1e3a8a")
    box(5.6, 3.0, 1.9, 1.15, "DDPG Critic\nQ_c(s, c_1..N)\nCentralized", "#fde68a", "#92400e")
    box(5.6, 0.95, 1.9, 1.35, "Softmax QMIX\nMixer Q_tot(s, Q_1..N)\nMonotonic Weights", "#ede9fe", "#5b21b6")
    box(8.1, 1.8, 1.6, 1.6, "Hospital V4 Env\nDual-RIS 2.4 GHz\nBLE 5.3 + AFH\nIndep. Ledger", "#dcfce7", "#166534")

    arrows = [
        ((2.1, 2.8), (2.7, 3.55)),
        ((2.1, 2.3), (2.7, 1.65)),
        ((3.8, 3.0), (3.8, 2.3)),
        ((4.9, 3.55), (5.6, 3.55)),
        ((4.9, 1.65), (5.6, 1.65)),
        ((7.5, 3.55), (8.1, 2.9)),
        ((7.5, 1.65), (8.1, 2.3)),
    ]
    for (x1, y1), (x2, y2) in arrows:
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", lw=1.4, color="#334155"))
    ax.text(5.0, 0.3, "CTDE: Centralized Critic & QMIX Mixer during training | Decentralized per-ward Actor & Dueling-DQN at execution", ha="center", fontsize=8, style="italic", color="#475569")
    save_fig(fig, "fig02_mahdrl_ddm_v4_architecture")


def fig03_dual_ris_propagation() -> None:
    env = HospitalV4Env(scenario="stationary", dual_ris=True)
    env.reset(seed=98001)
    beds = np.arange(1, 11)
    rows = []
    fig, ax = plt.subplots(figsize=(8.5, 4.0))
    for code, lbl, col in [(0, "Code 0 (Neutral 0 rad)", "#64748b"), (1, "Code 1 (West->Pri)", "#2563eb"),
                           (2, "Code 2 (Center->Pri)", "#16a34a"), (3, "Code 3 (East->Pri)", "#dc2626"),
                           (4, "Code 4 (Split->Bak)", "#7c3aed")]:
        gains = []
        for b in range(10):
            pos = env.channel.base_bed_pos[b]
            to_bak = (code == 4)
            rx, g = env.channel._comm_link(env.icu_ward, code, 0.0, to_bak, np.zeros(10), fading_scale=0.0)
            gains.append(float(g[b]))
            rows.append({"code": code, "bed": f"P{101+b}", "ris_delta_db": round(float(g[b]), 4)})
        ax.plot(beds, gains, marker="o", label=lbl, color=col)
    ax.axhline(0.0, color="k", ls="--", lw=0.8)
    ax.set_xticks(beds); ax.set_xticklabels([f"P{100+b}" for b in beds])
    ax.set_ylabel("Coherent Dual-RIS Power Delta vs Direct (dB)")
    ax.set_title("Analytical 2.4 GHz Passive Dual-512 2-bit RIS Channel Gain Across ICU Beds")
    ax.legend(ncol=3, loc="best"); ax.grid(True, alpha=0.3)
    save_fig(fig, "fig03_dual_ris_propagation", rows)


def fig04_ble_rf_rectenna_model() -> None:
    p_dbm = np.linspace(-25.0, 5.0, 120)
    p_w = 10.0 ** ((p_dbm - 30.0) / 10.0)
    eff = rectenna_efficiency_from_power_w(p_w) * 100.0
    sinr = np.linspace(0.0, 22.0, 120)
    per = np.array([ble_per_from_sinr_db(float(s)) for s in sinr])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 3.6))
    ax1.plot(p_dbm, eff, color="#ea580c", lw=2)
    ax1.set_title("Input-Power-Dependent 2.4 GHz Rectenna Efficiency")
    ax1.set_xlabel("Incident RF Power (dBm)"); ax1.set_ylabel("RF-to-DC Efficiency (%)")
    ax1.grid(True, alpha=0.3)

    ax2.semilogy(sinr, np.maximum(per, 1e-6), color="#2563eb", lw=2)
    ax2.set_title("BLE 1M GFSK Packet Error Rate vs SINR (64 B)")
    ax2.set_xlabel("SINR (dB)"); ax2.set_ylabel("PER (log scale)")
    ax2.grid(True, alpha=0.3)
    rows = [{"p_dbm": round(float(p_dbm[i]), 2), "rectenna_eff_pct": round(float(eff[i]), 2),
             "sinr_db": round(float(sinr[i]), 2), "ble_per": float(per[i])} for i in range(len(p_dbm))]
    save_fig(fig, "fig04_ble_rf_rectenna_model", rows)


def fig05_training_convergence(train_sum: list[dict]) -> None:
    algos = ["dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm-v4"]
    colors = {"dqn": "#64748b", "ddpg": "#ea580c", "qmix": "#16a34a", "dueling-per-dqn": "#2563eb", "mahdrl-ddm-v4": "#7c3aed"}
    fig, ax = plt.subplots(figsize=(8.6, 4.2))
    rows = []
    for algo in algos:
        mats = np.array([r["train_rewards"] for r in train_sum if r["algo"] == algo], dtype=np.float64)
        mean = mats.mean(axis=0)
        std = mats.std(axis=0)
        # 10-ep moving average
        k = 10
        ma = np.convolve(mean, np.ones(k) / k, mode="valid")
        x = np.arange(k, len(mean) + 1)
        ax.plot(x, ma, label=algo, color=colors[algo], lw=1.9)
        ax.fill_between(np.arange(1, len(mean) + 1), mean - std, mean + std, color=colors[algo], alpha=0.10)
        for ep in range(len(mean)):
            rows.append({"algo": algo, "episode": ep + 1, "mean_reward": round(float(mean[ep]), 4), "std_reward": round(float(std[ep]), 4)})
    ax.set_xlabel("Training Episode"); ax.set_ylabel("Episode Return (10-ep MA)")
    ax.set_title("Version 4 Training Convergence (3 Seeds Each, combined_worst_case Scenario)")
    ax.legend(ncol=3); ax.grid(True, alpha=0.3)
    save_fig(fig, "fig05_training_convergence", rows)


def fig06_07_08_eval_charts(eval_data: dict) -> None:
    ctrls = eval_data["controllers"]
    names = list(ctrls.keys())
    x = np.arange(len(names))
    colors = ["#94a3b8", "#475569", "#0891b2", "#eab308", "#64748b", "#ea580c", "#16a34a", "#2563eb", "#7c3aed"]

    # fig06: Return & Handovers
    rets = [ctrls[n]["mean_return"] for n in names]
    stds = [ctrls[n]["std_return"] for n in names]
    hos = [ctrls[n]["mean_gw_handovers"] for n in names]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0))
    ax1.bar(x, rets, yerr=stds, capsize=3, color=colors)
    ax1.set_xticks(x); ax1.set_xticklabels(names, rotation=32, ha="right")
    ax1.set_ylabel("Mean Episode Return"); ax1.set_title("Unseen 30-Seed Return (98001–98030)"); ax1.grid(axis="y", alpha=0.3)
    ax2.bar(x, hos, color=colors)
    ax2.set_xticks(x); ax2.set_xticklabels(names, rotation=32, ha="right")
    ax2.set_ylabel("Mean Gateway Handovers / Ep"); ax2.set_title("Gateway Handovers (combined_worst_case)"); ax2.grid(axis="y", alpha=0.3)
    rows = [{"controller": n, **ctrls[n]} for n in names]
    save_fig(fig, "fig06_controller_comparison", rows)

    # fig07: ICU Peak AoI & PDR
    peaks = [ctrls[n]["max_icu_peak_s"] * 1000.0 for n in names]
    pdrs = [ctrls[n]["mean_icu_pdr"] * 100.0 for n in names]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0))
    ax1.bar(x, peaks, color=colors)
    ax1.axhline(500.0, color="red", ls="--", lw=1.2, label="500 ms limit")
    ax1.set_xticks(x); ax1.set_xticklabels(names, rotation=32, ha="right")
    ax1.set_ylabel("Max ICU Peak AoI (ms)"); ax1.set_title("Worst-Case ICU Peak AoI"); ax1.legend(); ax1.grid(axis="y", alpha=0.3)
    ax2.bar(x, pdrs, color=colors)
    ax2.axhline(99.9, color="red", ls="--", lw=1.2, label="99.9% target")
    ax2.set_xticks(x); ax2.set_xticklabels(names, rotation=32, ha="right")
    ax2.set_ylabel("Mean ICU PDR (%)"); ax2.set_ylim(min(90.0, min(pdrs) - 2.0), 100.5)
    ax2.set_title("ICU Packet Delivery Ratio"); ax2.legend(); ax2.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig07_aoi_and_pdr")

    # fig08: Harvested vs Consumed & Neutral Patients
    cons = [ctrls[n]["icu_cons_med_uw"] for n in names]
    harv = [ctrls[n]["icu_harv_med_uw"] for n in names]
    neut = [ctrls[n]["mean_all_neutral"] for n in names]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0))
    w = 0.36
    ax1.bar(x - w / 2, cons, width=w, label="ICU Consumed (median µW)", color="#dc2626")
    ax1.bar(x + w / 2, harv, width=w, label="ICU Harvested (median µW)", color="#16a34a")
    ax1.set_xticks(x); ax1.set_xticklabels(names, rotation=32, ha="right")
    ax1.set_ylabel("Power (µW)"); ax1.set_title("Harvested vs Consumed Power"); ax1.legend(); ax1.grid(axis="y", alpha=0.3)
    ax2.bar(x, neut, color=colors)
    ax2.axhline(110.0, color="green", ls="--", lw=1.2, label="110/110 target")
    ax2.set_xticks(x); ax2.set_xticklabels(names, rotation=32, ha="right")
    ax2.set_ylabel("Energy-Neutral Patients / 110"); ax2.set_title("Energy-Neutrality Count"); ax2.legend(); ax2.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig08_energy_and_neutrality")


def fig09_scenario_robustness(rob: dict) -> None:
    scs = list(rob.keys())
    x = np.arange(len(scs))
    w = 0.20
    fig, ax = plt.subplots(figsize=(11.2, 4.3))
    rows = []
    for i, (ctrl, col) in enumerate([("fixed", "#475569"), ("heuristic", "#0891b2"), ("greedy", "#eab308"), ("mahdrl-ddm-v4", "#7c3aed")]):
        vals = [rob[sc][ctrl]["mean_return"] for sc in scs]
        ax.bar(x + (i - 1.5) * w, vals, width=w, label=ctrl, color=col)
        for sc in scs:
            rows.append({"scenario": sc, "controller": ctrl, "mean_return": rob[sc][ctrl]["mean_return"],
                         "icu_pdr": rob[sc][ctrl]["mean_icu_pdr"], "icu_violations": rob[sc][ctrl]["icu_violations"]})
    ax.set_xticks(x); ax.set_xticklabels(scs, rotation=28, ha="right")
    ax.set_ylabel("Mean Episode Return (n=30 seeds)")
    ax.set_title("Cross-Scenario Robustness Across All 11 Hospital Scenarios (Unseen Seeds 98001–98030)")
    ax.legend(ncol=4); ax.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig09_scenario_robustness", rows)


def fig10_ablation(abl: dict) -> None:
    names = list(abl.keys())
    x = np.arange(len(names))
    rets = [abl[n]["mean_return"] for n in names]
    pdrs = [abl[n]["mean_icu_pdr"] * 100.0 for n in names]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.0))
    cols = ["#7c3aed" if n == "full_mahdrl_ddm_v4" else "#64748b" for n in names]
    ax1.bar(x, rets, color=cols)
    ax1.set_xticks(x); ax1.set_xticklabels(names, rotation=30, ha="right")
    ax1.set_ylabel("Mean Return"); ax1.set_title("Ablation Study — Return (n=30 seeds)"); ax1.grid(axis="y", alpha=0.3)
    ax2.bar(x, pdrs, color=cols)
    ax2.set_xticks(x); ax2.set_xticklabels(names, rotation=30, ha="right")
    ax2.set_ylabel("Mean ICU PDR (%)"); ax2.set_title("Ablation Study — ICU PDR"); ax2.grid(axis="y", alpha=0.3)
    rows = [{"variant": n, **abl[n]} for n in names]
    save_fig(fig, "fig10_ablation_study", rows)


def fig11_statistical_ci(eval_data: dict) -> None:
    st = eval_data["statistical_comparisons"]
    keys = list(st.keys())
    means = [st[k]["mean_diff"] for k in keys]
    lo = [st[k]["mean_diff"] - st[k]["ci95_low"] for k in keys]
    hi = [st[k]["ci95_high"] - st[k]["mean_diff"] for k in keys]
    y = np.arange(len(keys))
    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    ax.errorbar(means, y, xerr=[lo, hi], fmt="o", color="#7c3aed", ecolor="#334155", capsize=4, lw=1.5)
    ax.axvline(0.0, color="red", ls="--", lw=1.0)
    ax.set_yticks(y); ax.set_yticklabels([k.replace("mahdrl_v4_vs_", "vs ") for k in keys])
    ax.set_xlabel("Paired Return Difference (MAHDRL-DDM-V4 − Baseline) with 95% Bootstrap CI")
    ax.set_title("Statistical Comparison on Unseen Seeds 98001–98030 (>0 favors MAHDRL-DDM-V4)")
    ax.grid(axis="x", alpha=0.3)
    rows = [{"comparison": k, **st[k]} for k in keys]
    save_fig(fig, "fig11_statistical_ci", rows)


def fig12_version_evolution(eval_data: dict) -> None:
    v3_path = ROOT / "outputs/version3-20261225/v3_summary_30seeds.json"
    v3 = json.loads(v3_path.read_text()) if v3_path.exists() else {}
    v3_ddm_cons = 208.93
    v4_ddm = eval_data["controllers"]["mahdrl-ddm-v4"]
    versions = ["V1\n(Wi-Fi 1×RIS)", "V2\n(Wi-Fi 2×512 RIS)", "V3\n(BLE Lookup RIS)", "V4\n(BLE Complex RIS)"]
    cons_uw = [2021.3, 1068.8, v3_ddm_cons, v4_ddm["icu_cons_med_uw"]]
    harv_uw = [44.7, 44.7, 482.82, v4_ddm["icu_harv_med_uw"]]
    fig, ax = plt.subplots(figsize=(8.2, 4.0))
    x = np.arange(len(versions)); w = 0.34
    ax.bar(x - w / 2, cons_uw, width=w, label="ICU Median Consumed (µW)", color="#dc2626")
    ax.bar(x + w / 2, harv_uw, width=w, label="ICU Median Harvested (µW)", color="#16a34a")
    ax.set_yscale("log")
    ax.set_xticks(x); ax.set_xticklabels(versions)
    ax.set_ylabel("Power (µW, log scale)")
    ax.set_title("Evolution Across Versions 1–4 (V4 Uses Realistic Power-Dependent Rectenna Curve)")
    ax.legend(); ax.grid(axis="y", alpha=0.3)
    rows = [{"version": versions[i].replace("\n", " "), "icu_cons_uw": cons_uw[i], "icu_harv_uw": harv_uw[i]} for i in range(4)]
    save_fig(fig, "fig12_v1_v2_v3_v4_evolution", rows)


def main() -> None:
    train_sum = json.loads((OUT / "training_summary.json").read_text())
    eval_data = json.loads((OUT / "eval_combined_worst_case_30seeds.json").read_text())
    rob = json.loads((OUT / "scenario_robustness_30seeds.json").read_text())
    abl = json.loads((OUT / "ablation_30seeds.json").read_text())

    fig01_hospital_architecture()
    fig02_architecture_diagram()
    fig03_dual_ris_propagation()
    fig04_ble_rf_rectenna_model()
    fig05_training_convergence(train_sum)
    fig06_07_08_eval_charts(eval_data)
    fig09_scenario_robustness(rob)
    fig10_ablation(abl)
    fig11_statistical_ci(eval_data)
    fig12_version_evolution(eval_data)
    print(f"Generated 12 publication figures (PNG/SVG/PDF/CSV) in {FIG}")


if __name__ == "__main__":
    main()
