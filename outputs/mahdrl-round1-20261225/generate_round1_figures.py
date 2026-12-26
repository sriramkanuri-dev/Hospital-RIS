"""Generate final Round 1 MAHDRL figures (PNG 300 DPI, SVG, PDF, CSV)."""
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
FINAL_PREV = ROOT / "outputs/mahdrl-final-20261225"
FIG = R1 / "figures"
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
    ev_t463 = json.loads((FINAL_PREV / "eval_combined_worst_case_99001_99030.json").read_text())
    ev_r1 = json.loads((R1 / "eval_combined_worst_case_99101_99130.json").read_text())
    rob = json.loads((R1 / "scenario_robustness_99101_99130.json").read_text())
    abl = json.loads((R1 / "ablation_99101_99130.json").read_text())

    # 1. Ward 11 ICU Topology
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
    for p in range(2):
        rc = env.channel.ris_centers[p]
        ax.add_patch(mpatches.Rectangle((rc[0] - 1.0, rc[1] - 0.12), 2.0, 0.24, fc="#7c3aed", ec="#4c1d95"))
        ax.text(rc[0], rc[1] + (0.28 if p == 0 else -0.35), f"RIS Panel {p+1} (512 el, 2-bit)", ha="center", fontsize=7.5, color="#4c1d95")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=4, frameon=True); ax.grid(True, alpha=0.25)
    save_fig(fig, "fig01_hospital_architecture")

    # 2. Instantaneous Rectenna & BLE PER
    p_dbm = np.linspace(-25.0, 5.0, 120)
    eff = rectenna_efficiency_from_power_w(10.0 ** ((p_dbm - 30.0) / 10.0)) * 100.0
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

    # 3. Round 1 MAHDRL-DDM Training & Gradient Stability
    rews, pre, post, dqn_gn, mix_gn = [], [], [], [], []
    for s in (0, 1, 2):
        lines = [json.loads(l) for l in (R1 / "trained" / f"round1-mahdrl-ddm-v4-s{s}" / "train-log.jsonl").read_text().splitlines()]
        rews.append([x["reward"] for x in lines])
        pre.append([x.get("ddpg_critic_grad_norm", 0.0) for x in lines])
        post.append([x.get("ddpg_critic_grad_norm_post_clip", 0.0) for x in lines])
        dqn_gn.append([x.get("dqn_grad_norm", 0.0) for x in lines])
        mix_gn.append([x.get("mixer_grad_norm", 0.0) for x in lines])
    ep = np.arange(1, len(pre[0]) + 1)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 3.8))
    rm = np.mean(rews, axis=0); rs = np.std(rews, axis=0)
    k = 10; ma = np.convolve(rm, np.ones(k) / k, mode="valid")
    ax1.plot(np.arange(k, len(rm) + 1), ma, color="#7c3aed", lw=2, label="MAHDRL-DDM (10-ep MA)")
    ax1.fill_between(ep, rm - rs, rm + rs, color="#7c3aed", alpha=0.14)
    ax1.set_title("Round 1 Training Convergence (3 Seeds)"); ax1.set_xlabel("Episode"); ax1.set_ylabel("Return"); ax1.legend(); ax1.grid(True, alpha=0.3)
    ax2.plot(ep, np.mean(pre, axis=0), color="#dc2626", lw=1.4, label="DDPG Critic (pre-clip)")
    ax2.plot(ep, np.mean(post, axis=0), color="#ea580c", lw=1.4, ls="--", label="DDPG Critic (post-clip <=10)")
    ax2.plot(ep, np.mean(mix_gn, axis=0), color="#16a34a", lw=1.4, label="QMIX Mixer")
    ax2.plot(ep, np.mean(dqn_gn, axis=0), color="#2563eb", lw=1.4, label="Dueling PER-DQN")
    ax2.set_title("Independent Layer Gradient Norms"); ax2.set_xlabel("Episode"); ax2.set_ylabel("Grad Norm"); ax2.legend(ncol=2); ax2.grid(True, alpha=0.3)
    save_fig(fig, "fig03_round1_training_and_grads")

    # 4. Final 9-Controller Comparison (99101-99130)
    ctrls = ev_r1["controllers"]; names = list(ctrls.keys()); x = np.arange(len(names))
    colors = ["#94a3b8", "#475569", "#0891b2", "#eab308", "#64748b", "#ea580c", "#16a34a", "#2563eb", "#7c3aed"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.0))
    ax1.bar(x, [ctrls[n]["mean_return"] for n in names], yerr=[ctrls[n]["std_return"] for n in names], capsize=3, color=colors)
    ax1.set_xticks(x); ax1.set_xticklabels(names, rotation=32, ha="right"); ax1.set_ylabel("Mean Return")
    ax1.set_title("Final Eval Return (99101–99130)"); ax1.grid(axis="y", alpha=0.3)
    ax2.bar(x, [ctrls[n]["icu_violation_rate_pct"] for n in names], color=colors)
    ax2.set_xticks(x); ax2.set_xticklabels(names, rotation=32, ha="right"); ax2.set_ylabel("ICU Violation Rate (%)")
    ax2.set_title("ICU AoI > 500 ms Violation Rate (MAHDRL-DDM = 0.56%)"); ax2.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig04_final_controller_comparison", [{"controller": n, **ctrls[n]} for n in names])

    # 5. PDR & Energy Neutrality
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.0))
    pdrs = [ctrls[n]["mean_icu_pdr"] * 100.0 for n in names]
    ax1.bar(x, pdrs, color=colors); ax1.axhline(99.9, color="red", ls="--", lw=1.2, label="99.9% target")
    ax1.set_xticks(x); ax1.set_xticklabels(names, rotation=32, ha="right"); ax1.set_ylim(96.5, 100.2)
    ax1.set_ylabel("ICU PDR (%)"); ax1.set_title("ICU PDR (MAHDRL-DDM #1 = 99.11%)"); ax1.legend(); ax1.grid(axis="y", alpha=0.3)
    ax2.bar(x, [ctrls[n]["mean_all_neutral"] for n in names], color=colors); ax2.axhline(110.0, color="green", ls="--", lw=1.2, label="110/110 target")
    ax2.set_xticks(x); ax2.set_xticklabels(names, rotation=32, ha="right"); ax2.set_ylabel("Neutral Patients / 110")
    ax2.set_title("Energy Neutrality (99101–99130)"); ax2.legend(); ax2.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig05_final_pdr_and_neutrality")

    # 6. Statistical Forest Plot
    st = ev_r1["statistical_comparisons"]; keys = list(st.keys()); y = np.arange(len(keys))
    means = [st[k]["mean_diff"] for k in keys]
    lo = [st[k]["mean_diff"] - st[k]["ci95_low"] for k in keys]
    hi = [st[k]["ci95_high"] - st[k]["mean_diff"] for k in keys]
    fig, ax = plt.subplots(figsize=(8.6, 4.0))
    ax.errorbar(means, y, xerr=[lo, hi], fmt="o", color="#7c3aed", ecolor="#334155", capsize=4, lw=1.5)
    ax.axvline(0.0, color="red", ls="--", lw=1.0)
    ax.set_yticks(y); ax.set_yticklabels([k.replace("mahdrl_vs_", "vs ") for k in keys])
    ax.set_xlabel("Paired Return Difference (MAHDRL-DDM − Baseline), 95% Bootstrap CI")
    ax.set_title("Statistical Comparison on Fresh Independent Seeds 99101–99130")
    ax.grid(axis="x", alpha=0.3)
    save_fig(fig, "fig06_statistical_ci", [{"comparison": k, **st[k]} for k in keys])

    # 7. Robustness (11 Scenarios)
    scs = list(rob.keys()); sx = np.arange(len(scs)); w = 0.20
    fig, ax = plt.subplots(figsize=(11.2, 4.2))
    rrows = []
    for i, (ctrl, col) in enumerate([("fixed", "#475569"), ("heuristic", "#0891b2"), ("greedy", "#eab308"), ("mahdrl-ddm-v4", "#7c3aed")]):
        ax.bar(sx + (i - 1.5) * w, [rob[sc][ctrl]["mean_return"] for sc in scs], width=w, label=ctrl, color=col)
        for sc in scs:
            rrows.append({"scenario": sc, "controller": ctrl, **rob[sc][ctrl]})
    ax.set_xticks(sx); ax.set_xticklabels(scs, rotation=28, ha="right"); ax.set_ylabel("Mean Return")
    ax.set_title("Cross-Scenario Robustness Across All 11 Hospital Scenarios (99101–99130)")
    ax.legend(ncol=4); ax.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig07_final_robustness", rrows)

    # 8. Ablation (9 Configs)
    anames = list(abl.keys()); axx = np.arange(len(anames))
    cols = ["#7c3aed" if n == "full_mahdrl_ddm_v4" else "#64748b" for n in anames]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.8, 4.0))
    ax1.bar(axx, [abl[n]["mean_return"] for n in anames], color=cols)
    ax1.set_xticks(axx); ax1.set_xticklabels(anames, rotation=32, ha="right"); ax1.set_ylabel("Mean Return")
    ax1.set_title("Ablation Study — Return"); ax1.grid(axis="y", alpha=0.3)
    ax2.bar(axx, [abl[n]["mean_all_neutral"] for n in anames], color=cols)
    ax2.set_xticks(axx); ax2.set_xticklabels(anames, rotation=32, ha="right"); ax2.set_ylabel("Neutral Patients / 110")
    ax2.set_title("Ablation Study — Energy Neutrality"); ax2.grid(axis="y", alpha=0.3)
    save_fig(fig, "fig08_final_ablation", [{"variant": n, **abl[n]} for n in anames])

    # 9. Three-Stage Evolution: Original (task-387) -> task-463 -> Round 1 Final
    d0 = ev_orig["controllers"]["mahdrl-ddm-v4"]
    d1 = ev_t463["controllers"]["mahdrl-ddm-v4"]
    d2 = ev_r1["controllers"]["mahdrl-ddm-v4"]
    stages = ["Original\n(task-387)", "Fixes\n(task-463)", "Round 1\n(Final)"]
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
    fig.suptitle("MAHDRL-DDM Optimization Progression Across Independent Test Sets", fontsize=10)
    save_fig(fig, "fig09_optimization_progression", [
        {"metric": panels[i][0], "task_387": round(panels[i][1][0], 4), "task_463": round(panels[i][1][1], 4), "round1_final": round(panels[i][1][2], 4)}
        for i in range(4)
    ])
    print(f"Generated 9 final publication figures (PNG/SVG/PDF/CSV) in {FIG}")


if __name__ == "__main__":
    main()
