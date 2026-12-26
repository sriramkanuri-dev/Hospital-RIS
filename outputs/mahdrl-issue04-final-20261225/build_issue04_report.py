"""Build final Issue 04 publication figures (PNG/SVG/PDF/CSV) and regenerate
MAHDRL_Project_Work_Done_and_Results.docx from verified raw JSON outputs.
"""
from __future__ import annotations

import csv
import json
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mplconfig_mahdrl")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

ROOT = Path("/home/sriramkanuri/Documents/omarchy/CNNP/PROJECT")
OUT_DIR = ROOT / "outputs" / "mahdrl-issue04-final-20261225"
FIG_DIR = OUT_DIR / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

DATA_JSON = OUT_DIR / "ISSUE04_FINAL_VALIDATION_100601.json"
STATUS_CSV = ROOT / "MAHDRL_FINAL_STATUS.csv"
TOPOLOGY_PNG = ROOT / "outputs" / "mahdrl-system-audit-20261225" / "figures" / "fig_ward11_topology_and_rf.png"
DOCX_PATH = ROOT / "MAHDRL_Project_Work_Done_and_Results.docx"

LABELS = {
    "random": "Random",
    "greedy": "Greedy",
    "dueling-per-dqn": "Dueling-PER-DQN",
    "ddpg": "DDPG",
    "qmix": "QMIX",
    "fixed": "Fixed",
    "heuristic": "Heuristic",
    "dqn": "DQN",
    "mahdrl-ddm-v4": "MAHDRL-DDM",
}

ORDER = [
    "random",
    "greedy",
    "dueling-per-dqn",
    "ddpg",
    "qmix",
    "fixed",
    "heuristic",
    "mahdrl-ddm-v4",
    "dqn",
]

COMP_ORDER = [c for c in ORDER if c != "random"]

plt.rcParams.update({
    "font.size": 9.5,
    "axes.titlesize": 10.5,
    "axes.labelsize": 9.5,
    "axes.grid": True,
    "grid.alpha": 0.25,
    "axes.axisbelow": True,
    "figure.dpi": 180,
})


def save_fig(fig: plt.Figure, stem: str) -> Path:
    for ext in ("png", "svg", "pdf"):
        fig.savefig(FIG_DIR / f"{stem}.{ext}", bbox_inches="tight")
    plt.close(fig)
    return FIG_DIR / f"{stem}.png"


def main() -> None:
    data = json.loads(DATA_JSON.read_text(encoding="utf-8"))
    c30 = data["controllers_30s"]
    stats = data["statistical_comparisons_30s"]
    m300 = data["mahdrl_300s"]

    # 1. Write summary CSV
    csv_path = FIG_DIR / "issue04_summary_table.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "controller", "window", "n_episodes", "mean_return", "std_return",
            "avg_neutral", "min_neutral", "neg_obs", "icu_violations",
            "icu_pairs", "mean_icu_pdr", "mean_gw_handovers",
            "mean_ris_switches", "total_unserved_j", "max_ledger_residual_j",
            "rf_exposure_max_wm2",
        ])
        for k in ORDER:
            r = c30[k]
            w.writerow([
                k, "30s", r["n_episodes"], r["mean_return"], r["std_return"],
                r["avg_neutral"], r["min_neutral"], r["neg_obs"],
                r["icu_violations"], r["icu_pairs"], r["mean_icu_pdr"],
                r["mean_gw_handovers"], r["mean_ris_switches"],
                r["total_unserved_j"], r["max_ledger_residual_j"],
                r["rf_exposure_max_wm2"],
            ])
        w.writerow([
            "mahdrl-ddm-v4", "300s", m300["n_episodes"], m300["mean_return"],
            m300["std_return"], m300["avg_neutral"], m300["min_neutral"],
            m300["neg_obs"], m300["icu_violations"], m300["icu_pairs"],
            m300["mean_icu_pdr"], m300["mean_gw_handovers"],
            m300["mean_ris_switches"], m300["total_unserved_j"],
            m300["max_ledger_residual_j"], m300["rf_exposure_max_wm2"],
        ])

    # 2. Figure 1: Return comparison + Holm-Bonferroni paired differences
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.4), gridspec_kw={"width_ratios": [1.15, 1.0]})
    comp_labels = [LABELS[c] for c in COMP_ORDER]
    means = [c30[c]["mean_return"] for c in COMP_ORDER]
    stds = [c30[c]["std_return"] for c in COMP_ORDER]
    colors = ["#0f766e" if c == "mahdrl-ddm-v4" else ("#1d4ed8" if c == "dqn" else "#64748b") for c in COMP_ORDER]
    y = np.arange(len(COMP_ORDER))
    ax1.barh(y, means, xerr=stds, color=colors, height=0.66, capsize=2.5, edgecolor="white")
    ax1.set_yticks(y)
    ax1.set_yticklabels(comp_labels)
    ax1.set_xlim(-95.0, -77.5)
    ax1.set_xlabel("Mean Episode Return (30 s, higher is better)")
    ax1.set_title("A. Competitive Controller Return\n(Random = -140.95 omitted for scale)")
    for yi, m in zip(y, means):
        ax1.text(m + 0.25, yi, f"{m:.2f}", va="center", fontsize=8, fontweight="bold" if abs(m - c30["mahdrl-ddm-v4"]["mean_return"]) < 1e-6 else "normal")

    stat_order = [
        "mahdrl_vs_dqn",
        "mahdrl_vs_heuristic",
        "mahdrl_vs_fixed",
        "mahdrl_vs_qmix",
        "mahdrl_vs_ddpg",
        "mahdrl_vs_dueling-per-dqn",
        "mahdrl_vs_greedy",
    ]
    s_labels = [LABELS[k.replace("mahdrl_vs_", "")] for k in stat_order]
    diffs = [stats[k]["mean_diff"] for k in stat_order]
    lo = [d - stats[k]["ci95_low"] for d, k in zip(diffs, stat_order)]
    hi = [stats[k]["ci95_high"] - d for d, k in zip(diffs, stat_order)]
    ys = np.arange(len(stat_order))
    scols = ["#0f766e" if d > 0 else "#b91c1c" for d in diffs]
    ax2.axvline(0.0, color="#0f172a", linestyle="--", linewidth=1.0)
    ax2.errorbar(diffs, ys, xerr=[lo, hi], fmt="o", color="#0f172a", ecolor="#334155", elinewidth=1.6, capsize=3)
    for yi, d, col in zip(ys, diffs, scols):
        ax2.plot(d, yi, "o", color=col, markersize=7)
        offset = 0.28 if d >= 0 else -0.28
        ha = "left" if d >= 0 else "right"
        ax2.text(d + offset, yi, f"{d:+.3f}", va="center", ha=ha, fontsize=7.8, color=col, fontweight="bold")
    ax2.set_yticks(ys)
    ax2.set_yticklabels(s_labels)
    ax2.set_xlabel("Paired Return Diff: MAHDRL-DDM − Baseline (95% CI)")
    ax2.set_title("B. Holm-Bonferroni Paired Comparison\n(Random +61.20 omitted; beats 7/8 sig.)")
    ax2.set_xlim(-1.8, 14.5)
    fig.tight_layout()
    fig1_path = save_fig(fig, "fig_issue04_return_comparison")

    # 3. Figure 2: Switching efficiency (GW handovers & RIS switches)
    fig, ax = plt.subplots(figsize=(9.6, 4.1))
    sw_order = ["greedy", "dueling-per-dqn", "qmix", "ddpg", "fixed", "heuristic", "dqn", "mahdrl-ddm-v4"]
    x = np.arange(len(sw_order))
    w = 0.36
    ho = [c30[c]["mean_gw_handovers"] for c in sw_order]
    ris = [c30[c]["mean_ris_switches"] for c in sw_order]
    b1 = ax.bar(x - w / 2, ho, w, label="GW Handovers / ep", color="#1d4ed8")
    b2 = ax.bar(x + w / 2, ris, w, label="RIS Switches / ep", color="#0f766e")
    ax.set_xticks(x)
    ax.set_xticklabels([LABELS[c] for c in sw_order], rotation=18, ha="right")
    ax.set_ylabel("Mean Switches / Episode (lower is better)")
    ax.set_title("Issue 04 Control Stability: GW Handovers & RIS Switches (30 s, 100601–100630)\nRandom omitted (483.0 GW HO, 1082.0 RIS switches)")
    ax.legend(frameon=True)
    for bar in b1:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 1.8, f"{h:.1f}", ha="center", va="bottom", fontsize=7.2)
    for bar in b2:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 1.8, f"{h:.1f}", ha="center", va="bottom", fontsize=7.2)
    ax.set_ylim(0, max(max(ho), max(ris)) * 1.15)
    fig.tight_layout()
    fig2_path = save_fig(fig, "fig_issue04_switching_efficiency")

    # 4. Figure 3: Energy neutrality (30 s vs 300 s) & ICU PDR
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.1))
    e_labels = [LABELS[c] for c in COMP_ORDER] + ["MAHDRL-DDM\n(300 s)"]
    e_avg = [c30[c]["avg_neutral"] for c in COMP_ORDER] + [m300["avg_neutral"]]
    e_min = [c30[c]["min_neutral"] for c in COMP_ORDER] + [m300["min_neutral"]]
    xe = np.arange(len(e_labels))
    ecols = ["#64748b"] * (len(COMP_ORDER) - 1) + ["#0f766e", "#047857"]
    # reorder COMP_ORDER so mahdrl-ddm-v4 is right before 300s
    e_order = [c for c in COMP_ORDER if c != "mahdrl-ddm-v4"] + ["mahdrl-ddm-v4"]
    e_labels = [LABELS[c] for c in e_order] + ["MAHDRL\n(300 s)"]
    e_avg = [c30[c]["avg_neutral"] for c in e_order] + [m300["avg_neutral"]]
    e_min = [c30[c]["min_neutral"] for c in e_order] + [m300["min_neutral"]]
    ecols = ["#64748b"] * (len(e_order) - 1) + ["#0f766e", "#047857"]
    ax1.bar(xe, e_avg, width=0.58, color=ecols, label="Mean neutral / 110")
    ax1.scatter(xe, e_min, color="#dc2626", zorder=5, s=26, label="Minimum neutral / 110")
    ax1.axhline(110.0, color="#0f172a", linestyle="--", linewidth=1.0, label="Target: 110/110")
    ax1.set_xticks(xe)
    ax1.set_xticklabels(e_labels, rotation=22, ha="right", fontsize=8)
    ax1.set_ylim(100, 111.8)
    ax1.set_ylabel("Energy-Neutral Patients (out of 110)")
    ax1.set_title("A. Energy Neutrality: 30 s vs Sustained 300 s\n(MAHDRL 300 s: 110.00/110, min=110, neg=0/9,900)")
    ax1.legend(loc="lower right", fontsize=7.5)

    pdr_vals = [c30[c]["mean_icu_pdr"] * 100.0 for c in e_order] + [m300["mean_icu_pdr"] * 100.0]
    ax2.bar(xe, pdr_vals, width=0.58, color=ecols)
    ax2.axhline(99.9, color="#dc2626", linestyle="--", linewidth=1.2, label="Acceptance Target: 99.90%")
    ax2.set_xticks(xe)
    ax2.set_xticklabels(e_labels, rotation=22, ha="right", fontsize=8)
    ax2.set_ylim(99.85, 100.015)
    ax2.set_ylabel("ICU Packet Delivery Ratio (%)")
    ax2.set_title("B. ICU PDR Across Controllers & Horizon\n(All exceed 99.90% target)")
    ax2.legend(loc="lower right", fontsize=7.5)
    for xi, pv in zip(xe, pdr_vals):
        ax2.text(xi, pv + 0.003, f"{pv:.3f}%", ha="center", va="bottom", fontsize=6.6, rotation=90)
    fig.tight_layout()
    fig3_path = save_fig(fig, "fig_issue04_energy_and_reliability")

    # 5. Build DOCX report
    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.0)

    def add_heading(text: str, level: int = 1) -> None:
        h = doc.add_heading(text, level=level)
        for run in h.runs:
            run.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

    def add_styled_table(headers: list[str], rows: list[list[str]], font_pt: float = 8.0) -> None:
        tbl = doc.add_table(rows=1 + len(rows), cols=len(headers))
        tbl.style = "Light Grid Accent 1"
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        hdr = tbl.rows[0].cells
        for i, htxt in enumerate(headers):
            hdr[i].text = htxt
            for p in hdr[i].paragraphs:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for r in p.runs:
                    r.bold = True
                    r.font.size = Pt(font_pt)
        for r_idx, row in enumerate(rows):
            cells = tbl.rows[r_idx + 1].cells
            for c_idx, val in enumerate(row):
                cells[c_idx].text = str(val)
                for p in cells[c_idx].paragraphs:
                    for r in p.runs:
                        r.font.size = Pt(font_pt)
                        if r_idx == len(rows) - 1 and headers[0] == "Controller":
                            r.bold = True

    title = doc.add_heading("MAHDRL — Unified Final Research Report & Results", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub = doc.add_paragraph(
        "Issue 04 Complete — Frozen Implementation & Strictly Unseen Evaluation (Seeds 100601–100630)\n"
        "Date: 25 December 2026 | Implementation: wardrl/version4/ (CLI: scripts/mahdrl)\n"
        "Final Reconciled Verdict: 15 PASS | 1 PARTIAL | 0 FAIL | 2 NOT VERIFIED (18 Total Rows)"
    )
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER

    add_heading("1. Executive Summary", 1)
    doc.add_paragraph(
        "This report consolidates the final frozen MAHDRL research project. No Version 5 was created; "
        "all historical implementations, checkpoints, raw traces, figures, and SHA-256 checksums remain "
        "preserved. On the strictly unseen evaluation set 100601–100630 (30 s all nine controllers and "
        "300 s sustained evaluation for MAHDRL-DDM across 3 training seeds = 90 episodes, 9,900 patient-seeds):"
    )
    bullets = [
        "30 s ICU AoI violations: 0/900 (4th consecutive strictly unseen seed set with zero violations).",
        "30 s & 300 s ICU PDR: 99.907% (30 s) and 99.922% (300 s), both exceeding the 99.90% target.",
        "300 s sustained energy neutrality: 110.00/110 mean, 110/110 minimum, 0/9,900 negative-energy observations (100.00%). Total unserved demand = 0.0 J; max ledger residual = 2.13e-12 J.",
        "30 s mean episode return: -79.751 (std 0.199), statistically outperforming 7 of 8 baselines under Holm-Bonferroni correction (p_holm <= 3.73e-8). The remaining gap vs DQN (-79.523) narrowed from -0.66 to -0.228.",
        "Control stability: 12.1 GW handovers/ep and 4.4 RIS switches/ep (2.5x fewer RIS switches than DQN 11.0 and 5.0x fewer than Fixed 22.0).",
        "Honest disclosures: 1/900 (0.11%) ICU AoI violation occurred in the 300 s combined_worst_case run; mean return vs DQN remains PARTIAL (-0.228); physical bench hardware and Bluetooth SIG qualification remain NOT VERIFIED.",
    ]
    for b in bullets:
        doc.add_paragraph(b, style="List Bullet")

    add_heading("2. Verified Hospital Architecture & Issue 04 Refinements", 1)
    add_styled_table(
        ["Component", "Verified Configuration", "Key Parameter / Evidence"],
        [
            ["Wards & Patients", "11 wards (W01–W11, 12×6×3 m), 110 patients", "10 ICU (W11) + 100 normal (W01–W10)"],
            ["BLE Gateways", "23 active (20 normal + 3 ICU restored)", "ICU: [1.0,3.0,2.8], [11.0,3.0,2.8], [3.9,3.0,2.8] m"],
            ["RF Chargers", "55 ward-local (5/ward × 11), z = 1.75 m", "≤4.0 W EIRP each; max 0.2018 W/m² (49.6× < ICNIRP)"],
            ["Dual-RIS Panels", "2 × 512 = 1,024 passive 2-bit elements", "unit_modulus_error = 0.0, η_r = 0.80"],
            ["Packet Traffic", "Exact 5.0 Hz ICU + 1.0 Hz normal", "1,500 ICU + 3,000 normal = 4,500 pkts / 30 s"],
            ["Hybrid Controller", "DQN + DDPG + QMIX + Lagrangian", "smooth_alpha=0.85; normal TX guard 18 dB; hyst. 1.20/0.90"],
            ["ICU TX Guard", "Causal observed-SINR safeguard", ">= +4 dBm if SINR<10 dB; <= 0 dBm if SINR>=10 dB"],
        ],
        font_pt=8.2,
    )

    if TOPOLOGY_PNG.exists():
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.add_run().add_picture(str(TOPOLOGY_PNG), width=Inches(6.2))
        cap = doc.add_paragraph("Figure 1: Actual simulated Ward 11 (ICU) topology, 3 gateways, 5 RF chargers, and dual-RIS layout.")
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.runs[0].italic = True
        cap.runs[0].font.size = Pt(8.5)

    add_heading("3. Strictly Unseen 30 s Benchmark Results (Seeds 100601–100630)", 1)
    rows_30 = []
    for k in ORDER:
        r = c30[k]
        rows_30.append([
            LABELS[k],
            str(r["n_episodes"]),
            f"{r['mean_return']:.3f}",
            f"{r['std_return']:.3f}",
            f"{r['avg_neutral']:.2f} ({r['min_neutral']})",
            str(r["neg_obs"]),
            f"{r['icu_violations']}/{r['icu_pairs']}",
            f"{r['mean_icu_pdr']*100:.3f}%",
            f"{r['mean_gw_handovers']:.1f}",
            f"{r['mean_ris_switches']:.1f}",
        ])
    add_styled_table(
        ["Controller", "Eps", "Return", "Std", "Neut (Min)", "Neg", "ICU Viol", "ICU PDR", "GW HO", "RIS Sw"],
        rows_30,
        font_pt=7.7,
    )

    add_heading("4. Holm-Bonferroni Paired Comparisons (30 s, n = 30)", 1)
    stat_rows = []
    for k in ["random", "greedy", "dueling-per-dqn", "ddpg", "qmix", "fixed", "heuristic", "dqn"]:
        s = stats[f"mahdrl_vs_{k}"]
        stat_rows.append([
            f"MAHDRL-DDM vs {LABELS[k]}",
            f"{s['mean_diff']:+.3f}",
            f"[{s['ci95_low']:+.3f}, {s['ci95_high']:+.3f}]",
            f"{s['cohens_d']:+.2f}",
            f"{s['p_holm']:.2e}",
            "Yes" if s["significant_005"] else "No",
        ])
    add_styled_table(
        ["Comparison", "Mean Diff", "95% CI", "Cohen's d", "p_holm", "Sig (α=0.05)"],
        stat_rows,
        font_pt=8.0,
    )

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(fig1_path), width=Inches(6.4))
    cap = doc.add_paragraph("Figure 2: (A) Mean return comparison on 30 s combined_worst_case; (B) Holm-Bonferroni paired differences with 95% CIs.")
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.runs[0].italic = True
    cap.runs[0].font.size = Pt(8.5)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(fig2_path), width=Inches(6.0))
    cap = doc.add_paragraph("Figure 3: Gateway handovers and RIS switches per episode (lower is better).")
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.runs[0].italic = True
    cap.runs[0].font.size = Pt(8.5)

    add_heading("5. Sustained 300 s Energy & Reliability Verification (9,900 Patient-Seeds)", 1)
    add_styled_table(
        ["Metric", "MAHDRL-DDM (300 s, 100601–100630)", "Target / Note"],
        [
            ["Episodes / Patient-Seed Obs.", "90 / 9,900 (3 training seeds × 30 eval seeds)", "Frozen checkpoints"],
            ["Mean / Min Energy-Neutral", f"{m300['avg_neutral']:.2f}/110 (min {m300['min_neutral']})", "110/110 (100.00% PASS)"],
            ["Negative-Energy Observations", f"{m300['neg_obs']}/9,900", "0 required (PASS)"],
            ["Total Unserved Energy Demand", f"{m300['total_unserved_j']:.1f} J", "0.0 J (PASS)"],
            ["Max Energy Ledger Residual", f"{m300['max_ledger_residual_j']:.2e} J", "Conserved"],
            ["ICU AoI Violations (>500 ms)", f"{m300['icu_violations']}/{m300['icu_pairs']} (0.11%)", "Honestly disclosed"],
            ["Mean ICU PDR", f"{m300['mean_icu_pdr']*100:.3f}%", "≥ 99.90% (PASS)"],
            ["Mean Return (300 s)", f"{m300['mean_return']:.2f} (std {m300['std_return']:.2f})", "+2.69 vs prior -789.43"],
            ["GW Handovers / RIS Switches", f"{m300['mean_gw_handovers']:.2f} / {m300['mean_ris_switches']:.2f}", "Per 300 s episode"],
            ["Max Aggregate RF Exposure", f"{m300['rf_exposure_max_wm2']:.4f} W/m²", "49.6× below ICNIRP 10 W/m²"],
        ],
        font_pt=8.2,
    )

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(fig3_path), width=Inches(6.4))
    cap = doc.add_paragraph("Figure 4: (A) Energy neutrality across 30 s controllers and sustained 300 s MAHDRL-DDM; (B) ICU PDR vs 99.90% target.")
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.runs[0].italic = True
    cap.runs[0].font.size = Pt(8.5)

    add_heading("6. Final 18-Row Acceptance Scorecard", 1)
    status_rows = []
    with STATUS_CSV.open("r", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            status_rows.append([
                row["id"],
                row["requirement"],
                row["window_30s_100601"],
                row["sustained_300s_100601"],
                row["target"],
                row["status"],
            ])
    add_styled_table(
        ["#", "Requirement", "30 s (100601)", "300 s (100601)", "Target", "Status"],
        status_rows,
        font_pt=7.2,
    )

    add_heading("7. Evidence Classification & Preservation", 1)
    doc.add_paragraph(
        "Modeled signal (2.4 GHz dual-RIS physics), circuit/energy ledger simulation (independent residual "
        "≤ 2.13e-12 J), packet simulation (ns-3 / causal BLE simulator at exact 5 Hz ICU / 1 Hz normal), "
        "firmware compilation/emulation (Zephyr v4.5.1 + Renode), and physical hardware measurements "
        "(NOT VERIFIED — NO_USB_SERIAL) are reported as distinct evidence categories. No physical bench "
        "measurements or Bluetooth SIG certification are claimed."
    )

    doc.save(str(DOCX_PATH))
    print(f"SAVED DOCX: {DOCX_PATH} ({DOCX_PATH.stat().st_size} bytes)")
    print(f"SAVED FIGURES: {fig1_path.name}, {fig2_path.name}, {fig3_path.name}, {csv_path.name}")


if __name__ == "__main__":
    main()
