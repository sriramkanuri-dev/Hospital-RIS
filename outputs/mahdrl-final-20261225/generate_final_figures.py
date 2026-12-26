"""Generate final publication-quality MAHDRL figures (PNG 300 DPI, SVG, PDF, CSV).

Reads strictly verified data from outputs/mahdrl-final-20261225/ and compares
against preserved original task-387 snapshot (outputs/version4-20261225/original_task387_snapshot/).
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

ORIG = ROOT / "outputs/version4-20261225/original_task387_snapshot"
OUT = ROOT / "outputs/mahdrl-final-20261225"
FIG = OUT / "figures"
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


def fig_architecture_and_physics() -> None:
    # 1. Hospital topology
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.set_xlim(0, 12); ax.set_ylim(0, 6); ax.set_aspect("equal")
    ax.set_title("MAHDRL Ward 11 ICU Topology — 10 Beds, Dual 512-Element Passive RIS, Chargers & BLE Gateways")
    ax.set_xlabel("X (m)"); ax.set_ylabel("Y (m)")
    ax.add_patch(mpatches.Rectangle((0.2, 0.2), 11.6, 5.6, fill=False, lw=1.8, ec="#334155"))
    env = HospitalV4Env(scenario="stationary")
    beds = env.channel.base_bed_pos
    ax.scatter(beds[:, 0], beds[:, 1], s=140, c="#2563eb", marker="s", label="Patient Beds (101–110, 5 Hz BLE)", zorder=3)
    for i, (x, y, _) in enumerate(beds):
        ax.text(x, y - 0.38, f"P{101+i}", ha="center", va="top", fontsize=7.5)
    ax.scatter([env.channel.gw_primary[0]], [env.channel.gw_primary[1]], s=180, c="#16a34a", marker="^", label="Primary BLE GW")
    ax.scatter([env.channel.gw_backup[0]], [env.channel.gw_backup[1]], s=180, c="#ea580c", marker="^", label="Backup BLE GW")
    cp = env.channel.charger_pos
    ax.scatter(cp[:, 0], cp[:, 1], s=200, c="#eab308", marker="D", ec="#713f12", label="2.4 GHz RF Chargers (<=4 W EIRP)")
    rc = env.channel.ris_centers
    for p in range(2):
        ax.add_patch(mpatches.Rectangle((rc[p, 0] - 1.0, rc[p, 1] - 0.12), 2.0, 0.24, fc="#7c3aed", ec="#4c1d95"))
        ax.text(rc[p, 0], rc[p, 1] + (0.28 if p == 0 else -0.35), f"RIS Panel {p+1} (512 el, 2-bit)", ha="center", fontsize=7.5, color="#4c1d95")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=4, frameon=True); ax.grid(True, alpha=0.25)
    save_fig(fig, "fig01_hospital_architecture")

    # 2. Rectenna & BLE PER
    p_dbm = np.linspace(-25.0, 5.0, 120)
    p_w = 10.0 ** ((p_dbm - 30.0) / 10.0)
    eff = rectenna_efficiency_from_power_w(p_w) * 100.0
    sinr = np.linspace(0.0, 22.0, 120)
    per = np.array([ble_per_from_sinr_db(float(s)) for s in sinr])
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.2, 3.6))
    ax1.plot(p_dbm, eff, color="#ea580c", lw=2)
    ax1.set_title("Instantaneous ON-Power 2.4 GHz Rectenna Efficiency")
    ax1.set_xlabel("Instantaneous RF Power (dBm)"); ax1.set_ylabel("RF-to-DC Efficiency (%)"); ax1.grid(True, alpha=0.3)
    ax2.semilogy(sinr, np.maximum(per, 1e-6), color="#2563eb", lw=2)
    ax2.set_title("BLE 1M GFSK Packet Error Rate vs SINR (64 B)")
    ax2.set_xlabel("SINR (dB)"); ax2.set_ylabel("PER (log scale)"); ax2.grid(True, alpha=0.3)
    save_fig(fig, "fig02_rectenna_and_ble_per")


def fig_training_and_grads(train_sum: list[dict]) -> None:
    algos = ["dqn", "ddpg", "qmix", "dueling-per-dqn", "mahdrl-ddm-v4"]
    colors = {"dqn": "#64748b", "ddpg": "#ea580c", "qmix": "#16a34a", "dueling-per-dqn": "#2563eb", "mahdrl-ddm-v4": "#7c3aed"}
    fig, ax = plt.subplots(figsize=(8.6, 4.1))
    rows = []
    for algo in algos:
        mats = np.array([r["train_rewards"] for r in train_sum if r["algo"] == algo], dtype=np.float64)
        mean, std = mats.mean(axis=0), mats.std(axis=0)
        k = 10
        ma = np.convolve(mean, np.ones(k) / k, mode="valid")
        ax.plot(np.arange(k, len(mean) + 1), ma, label=algo, color=colors[algo], lw=1.9)
        ax.fill_between(np.arange(1, len(mean) + 1), mean - std, mean + std, color=colors[algo], alpha=0.10)
        for ep in range(len(mean)):
            rows.append({"algo": algo, "episode": ep + 1, "mean_reward": round(float(mean[ep]), 4), "std_reward": round(float(std[ep]), 4)})
    ax.set_xlabel("Training Episode"); ax.set_ylabel("Episode Return (10-ep MA)")
    ax.set_title("Final Optimized Training Convergence (3 Seeds, combined_worst_case)")
    ax.legend(ncol=3); ax.grid(True, alpha=0.3)
    save_fig(fig, "fig03_training_convergence", rows)

    # Pre-clip vs post-clip gradient norms for MAHDRL-DDM
    pre, post, dqn_gn, mix_gn = [], [], [], []
    for s in (0, 1, 2):
        lines = [json.loads(l) for l in (OUT / "trained" / f"final-mahdrl-ddm-v4-s{s}" / "train-log.jsonl").read_text().splitlines()]
        pre.append([x.get("ddpg_critic_grad_norm", 0.0) for x in lines])
        post.append([x.get("ddpg_critic_grad_norm_post_clip", 0.0) for x in lines])
        dqn_gn.append([x.get("dqn_grad_norm", 0.0) for x in lines])
        mix_gn.append([x.get("mixer_grad_norm", 0.0) for x in lines])
    fig, ax = plt.subplots(figsize=(8.6, 3.8))
    ep = np.arange(1, len(pre[0]) + 1)
    ax.plot(ep, np.mean(pre, axis=0), label="DDPG Critic (pre-clip)", color="#dc2626", lw=1.5)
    ax.plot(ep, np.mean(post, axis=0), label="DDPG Critic (post-clip <= 10)", color="#ea580c", lw=1.5, ls="--")
    ax.plot(ep, np.mean(mix_gn, axis=0), label="QMIX Mixer", color="#16a34a", lw=1.5)
    ax.plot(ep, np.mean(dqn_gn, axis=0), label="Dueling PER-DQN", color="#2563eb", lw=1.5)
    ax.set_xlabel("Episode"); ax.set_ylabel("Mean Gradient Norm"); ax.set_title("MAHDRL-DDM Independent Layer Gradient Norms (Huber + 0.1 Reward Scale)")
    ax.legend(ncol=2); ax.grid(True, alpha=0.3)
    save_fig(fig, "fig04_gradient_stability")


def fig_main_eval(eval_data: dict) -> None:
    ctrls = eval_data["controllers"]
    names = list(ctrls.keys())
    x = np.arange(len(names))
    colors = ["#94a3b8", "#475569", "#0891b2", "#eab308", "#64748b", "#ea580c", "#16a34a", "#2563eb", "#7c3aed"]

    # Return + Violation Rate (%)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.0))
    ax1.bar(x, [ctrls[n]["mean_return"] for n in names], yerr=[ctrls[n]["std_return"] for n in names], capsize=3, color=colors)
    ax1.set_xticks(x); ax1.set_xticklabels(names, rotation=32, ha="right"); ax1.set_ylabel("Mean Episode Return")
    ax1.set_title("Independent Eval Return (99001–99030)"); ax1.grid(axis="y", alpha=0.3)
    ax2.bar(x, [ctrls[n]["icu_violation_rate_pct"] for n in names], color=colors)
    ax2.set_xticks(x); ax2.set_xticklabels(names, rotation=32, ha="right"); ax2.set_ylabel("ICU Violation Rate (%)")
    ax2.set_title("ICU AoI > 500 ms Violation Rate"); ax2.grid(axis="y", alpha=0.3)
    rows = [{"controller": n, **ctrls[n]} for n in names]
    save_fig(fig, "fig05_final_controller_comparison", rows)

    # PDR + Neutrality
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.0))
    pdrs = [ctrls[n]["mean_icu_pdr"] * 100.0 for n in names]
    ax1.bar(x, pdrs, color=colors); ax1.axhline(99.9, color="red", ls="--", lw=1.2, label="99.9% target")
    ax1.set_xticks(x); ax1.set_xticklabels(names, rotation=32, ha="right"); ax1.set_ylim(min(94.0, min(pdrs) - 1.0), 100.3)
    ax1.set_ylabel("ICU PDR (%)"); ax1.set_title("ICU Packet Delivery Ratio"); ax1.legend(); ax1.grid(axis="y", alpha=0.3)
    ax2.bar(x, [ctrls[n]["mean_all_neutral"] for n in names], color=colors); ax2.axhline(110.0, color="green", ls="--", lw=1.2, label="110/110 target")
    ax2.set_xticks(x); ax2.set_xticklabels(names, rotation=32, ha="right"); ax2.set_ylabel("Energy-Neutral Patients / 110")
    ax2.set_title("Energy Neutrality (Corrected Rectenna)"); ax2.legend(); ax2.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig06_final_pdr_and_neutrality")

    # Statistical CI forest plot
    st = eval_data["statistical_comparisons"]
    keys = list(st.keys()); y = np.arange(len(keys))
    means = [st[k]["mean_diff"] for k in keys]
    lo = [st[k]["mean_diff"] - st[k]["ci95_low"] for k in keys]
    hi = [st[k]["ci95_high"] - st[k]["mean_diff"] for k in keys]
    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    ax.errorbar(means, y, xerr=[lo, hi], fmt="o", color="#7c3aed", ecolor="#334155", capsize=4, lw=1.5)
    ax.axvline(0.0, color="red", ls="--", lw=1.0)
    ax.set_yticks(y); ax.set_yticklabels([k.replace("mahdrl_vs_", "vs ") for k in keys])
    ax.set_xlabel("Paired Return Difference (MAHDRL-DDM − Baseline), 95% Bootstrap CI")
    ax.set_title("Independent Evaluation Statistical Forest Plot (99001–99030)")
    ax.grid(axis="x", alpha=0.3)
    save_fig(fig, "fig07_statistical_ci", [{"comparison": k, **st[k]} for k in keys])


def fig_rob_abl_and_before_after(eval_new: dict, rob: dict, abl: dict) -> None:
    # Robustness
    scs = list(rob.keys()); x = np.arange(len(scs)); w = 0.20
    fig, ax = plt.subplots(figsize=(11.2, 4.2))
    rows = []
    for i, (ctrl, col) in enumerate([("fixed", "#475569"), ("heuristic", "#0891b2"), ("greedy", "#eab308"), ("mahdrl-ddm-v4", "#7c3aed")]):
        ax.bar(x + (i - 1.5) * w, [rob[sc][ctrl]["mean_return"] for sc in scs], width=w, label=ctrl, color=col)
        for sc in scs:
            rows.append({"scenario": sc, "controller": ctrl, **rob[sc][ctrl]})
    ax.set_xticks(x); ax.set_xticklabels(scs, rotation=28, ha="right"); ax.set_ylabel("Mean Episode Return")
    ax.set_title("Final 11-Scenario Robustness Matrix (Independent Seeds 99001–99030)")
    ax.legend(ncol=4); ax.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig08_final_robustness", rows)

    # Ablation
    names = list(abl.keys()); x = np.arange(len(names))
    cols = ["#7c3aed" if n == "full_mahdrl_ddm_v4" else "#64748b" for n in names]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.8, 4.0))
    ax1.bar(x, [abl[n]["mean_return"] for n in names], color=cols)
    ax1.set_xticks(x); ax1.set_xticklabels(names, rotation=32, ha="right"); ax1.set_ylabel("Mean Return")
    ax1.set_title("Ablation Study — Return"); ax1.grid(axis="y", alpha=0.3)
    ax2.bar(x, [abl[n]["mean_all_neutral"] for n in names], color=cols)
    ax2.set_xticks(x); ax2.set_xticklabels(names, rotation=32, ha="right"); ax2.set_ylabel("Neutral Patients / 110")
    ax2.set_title("Ablation Study — Energy Neutrality"); ax2.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig09_final_ablation", [{"variant": n, **abl[n]} for n in names])

    # Before vs After optimization
    ev_old = json.loads((ORIG / "eval_combined_worst_case_30seeds.json").read_text())
    old_d = ev_old["controllers"]["mahdrl-ddm-v4"]
    new_d = eval_new["controllers"]["mahdrl-ddm-v4"]
    metrics = ["Mean Return\n(higher better)", "ICU PDR\n(%)", "Energy-Neutral\n(/110)", "ICU Viol Rate\n(%, lower better)"]
    old_v = [old_d["mean_return"], old_d["mean_icu_pdr"] * 100.0, old_d["mean_all_neutral"], 100.0 * old_d["icu_violations"] / old_d["icu_pairs"]]
    new_v = [new_d["mean_return"], new_d["mean_icu_pdr"] * 100.0, new_d["mean_all_neutral"], new_d["icu_violation_rate_pct"]]
    fig, axes = plt.subplots(1, 4, figsize=(11.2, 3.2))
    for i, ax in enumerate(axes):
        ax.bar(["Original\n(task-387)", "Optimized\n(final)"], [old_v[i], new_v[i]], color=["#94a3b8", "#7c3aed"])
        ax.set_title(metrics[i], fontsize=8.5); ax.grid(axis="y", alpha=0.3)
    fig.suptitle("MAHDRL-DDM Before vs After Targeted Optimization (98001–98030 vs 99001–99030)", fontsize=10)
    save_fig(fig, "fig10_before_vs_after_optimization", [
        {"metric": m.replace("\n", " "), "original_task387": round(old_v[i], 4), "final_optimized": round(new_v[i], 4)}
        for i, m in enumerate(metrics)
    ])


def main() -> None:
    train_sum = json.loads((OUT / "training_summary.json").read_text())
    eval_new = json.loads((OUT / "eval_combined_worst_case_99001_99030.json").read_text())
    rob = json.loads((OUT / "scenario_robustness_99001_99030.json").read_text())
    abl = json.loads((OUT / "ablation_99001_99030.json").read_text())
    fig_architecture_and_physics()
    fig_training_and_grads(train_sum)
    fig_main_eval(eval_new)
    fig_rob_abl_and_before_after(eval_new, rob, abl)
    print(f"Generated 10 final publication figures (PNG/SVG/PDF/CSV) in {FIG}")


if __name__ == "__main__":
    main()
