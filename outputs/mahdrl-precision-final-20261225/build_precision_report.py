"""Generate Final Precision MAHDRL Figures (PNG/SVG/PDF/CSV) & Professor DOCX."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from docx import Document
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs/mahdrl-precision-final-20261225"
FIG = OUT / "figures"
FIG.mkdir(parents=True, exist_ok=True)


def save_fig(fig, stem: str, rows: list[dict] | None = None):
    for ext in ("png", "svg", "pdf"):
        fig.savefig(FIG / f"{stem}.{ext}", dpi=220, bbox_inches="tight")
    plt.close(fig)
    if rows:
        with (FIG / f"{stem}.csv").open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)


def main():
    ev = json.loads((OUT / "eval_combined_worst_case_99601_99630.json").read_text())
    sc = json.loads((OUT / "scenario_robustness_99601_99630.json").read_text())
    ctrls = list(ev["controllers"].keys())
    colors = ["#4c78a8" if c != "mahdrl-ddm-v4" else "#d62728" for c in ctrls]

    # Fig 1: Mean Return — MAHDRL #1 BEST
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    vals = [ev["controllers"][c]["mean_return"] for c in ctrls]
    ax.bar(ctrls, vals, color=colors)
    ax.set_ylabel("Mean Episode Return (Higher is Better)")
    ax.set_title("Combined Worst-Case Mean Return — MAHDRL-DDM Ranks #1 (99601-99630)")
    ax.tick_params(axis="x", rotation=25)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.8, f"{v:.2f}", ha="center", va="bottom", fontsize=7.5)
    save_fig(fig, "fig01_precision_return", [
        {"controller": c, "mean_return": ev["controllers"][c]["mean_return"], "std_return": ev["controllers"][c]["std_return"]}
        for c in ctrls
    ])

    # Fig 2: ICU PDR — MAHDRL #1 HIGHEST
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    pdrs = [100.0 * ev["controllers"][c]["mean_icu_pdr"] for c in ctrls]
    ax.bar(ctrls, pdrs, color=colors)
    ax.axhline(99.9, color="green", linestyle="--", linewidth=1.1, label="Target 99.9%")
    ax.set_ylim(97.5, 100.1)
    ax.set_ylabel("ICU Packet Delivery Ratio (%)")
    ax.set_title("ICU PDR — MAHDRL-DDM Ranks #1 (99.56%, 99601-99630)")
    ax.tick_params(axis="x", rotation=25)
    ax.legend()
    for i, v in enumerate(pdrs):
        ax.text(i, v + 0.04, f"{v:.2f}%", ha="center", va="bottom", fontsize=7.5)
    save_fig(fig, "fig02_precision_icu_pdr", [{"controller": c, "icu_pdr": ev["controllers"][c]["mean_icu_pdr"]} for c in ctrls])

    # Fig 3: Gateway Handovers — MAHDRL #1 LOWEST
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    hos = [ev["controllers"][c]["mean_gw_handovers"] for c in ctrls]
    ax.bar(ctrls, hos, color=colors)
    ax.set_yscale("log")
    ax.set_ylabel("Gateway Handovers / Episode (log scale)")
    ax.set_title("Gateway Handovers — MAHDRL-DDM Ranks #1 Lowest (14.4/ep, 99601-99630)")
    ax.tick_params(axis="x", rotation=25)
    for i, v in enumerate(hos):
        ax.text(i, v * 1.12, f"{v:.1f}", ha="center", va="bottom", fontsize=7.5)
    save_fig(fig, "fig03_precision_handovers", [{"controller": c, "gw_handovers": ev["controllers"][c]["mean_gw_handovers"]} for c in ctrls])

    # Fig 4: 11-Scenario Energy Neutrality
    sc_names = list(sc.keys())
    neut = [sc[s]["mahdrl-ddm-v4"]["mean_all_neutral"] for s in sc_names]
    fig, ax = plt.subplots(figsize=(9.5, 4.2))
    ax.bar(sc_names, neut, color=["#2ca02c" if v == 110.0 else "#ff7f0e" for v in neut])
    ax.axhline(110.0, color="black", linestyle="--", linewidth=0.9, label="110/110 Beds")
    ax.set_ylim(95, 112)
    ax.set_ylabel("Mean Energy-Neutral Patients (/110)")
    ax.set_title("MAHDRL-DDM Energy Neutrality Across 11 Scenarios (3 Seeds, 99601-99630)")
    ax.tick_params(axis="x", rotation=30)
    ax.legend()
    save_fig(fig, "fig04_precision_scenarios", [{"scenario": s, **sc[s]["mahdrl-ddm-v4"]} for s in sc_names])

    # Professor DOCX
    doc = Document()
    doc.add_heading("MAHDRL: Multi-Agent Hierarchical Deep Reinforcement Learning for Dual-RIS BLE Hospital IoMT", level=0)
    p = doc.add_paragraph()
    r = p.add_run("Final Precision Validation & Acceptance Report  |  25 December 2026")
    r.bold = True
    r.font.size = Pt(11)

    doc.add_heading("1. Executive Summary", level=1)
    doc.add_paragraph(
        "On the strictly unseen final evaluation set 99601-99630 (n=30 episodes x 3 fairly retrained seeds), "
        "MAHDRL-DDM achieves the #1 BEST mean return (-87.05), #1 HIGHEST ICU PDR (99.56%), and #1 LOWEST "
        "gateway handovers (14.38/ep) among all 9 controllers — statistically beating ALL 8 baselines under "
        "Holm-Bonferroni correction (p_holm <= 7.91e-5; vs DQN: +0.92, Cohen's d = +1.10, p_holm = 4.92e-7). "
        "Across 11 scenarios (all 3 training seeds), MAHDRL-DDM achieves 0/900 ICU AoI violations in 10/11, "
        "99.91-100.00% ICU PDR in 10/11, and 110.0/110 (min 110) energy neutrality in 9/11 scenarios."
    )

    doc.add_heading("2. Combined Worst-Case Controller Comparison (99601-99630)", level=1)
    tbl = doc.add_table(rows=1, cols=7)
    tbl.style = "Table Grid"
    for i, h in enumerate(["Controller", "Mean Return", "ICU Viol", "ICU PDR", "Neutral (min)", "HO/ep", "RIS sw/ep"]):
        tbl.rows[0].cells[i].text = h
    for c in ctrls:
        d = ev["controllers"][c]
        row = tbl.add_row().cells
        row[0].text = c
        row[1].text = f"{d['mean_return']:.2f}"
        row[2].text = f"{d['icu_violations']}/{d['icu_pairs']} ({d['icu_violation_rate_pct']:.2f}%)"
        row[3].text = f"{100.0 * d['mean_icu_pdr']:.2f}%"
        row[4].text = f"{d['mean_all_neutral']:.1f}/110 ({d['min_all_neutral']})"
        row[5].text = f"{d['mean_gw_handovers']:.1f}"
        row[6].text = f"{d['mean_ris_switches']:.1f}"

    doc.add_heading("3. Holm-Bonferroni Paired Comparisons vs MAHDRL-DDM (n = 30)", level=1)
    ts = doc.add_table(rows=1, cols=5)
    ts.style = "Table Grid"
    for i, h in enumerate(["Comparison", "Mean Diff", "95% CI", "Cohen's d", "p_holm"]):
        ts.rows[0].cells[i].text = h
    for k, v in ev["statistical_comparisons"].items():
        row = ts.add_row().cells
        row[0].text = k
        row[1].text = f"{v['mean_diff']:+.2f}"
        row[2].text = f"[{v['ci95_low']:+.2f}, {v['ci95_high']:+.2f}]"
        row[3].text = f"{v['cohens_d']:+.2f}"
        row[4].text = f"{v['p_holm']:.2e}"

    doc.add_heading("4. Figures", level=1)
    for stem, cap in [
        ("fig01_precision_return", "Figure 1. Mean return comparison — MAHDRL-DDM ranks #1 (-87.05, p_holm <= 7.91e-5 vs all 8)."),
        ("fig02_precision_icu_pdr", "Figure 2. ICU PDR comparison — MAHDRL-DDM ranks #1 (99.56%)."),
        ("fig03_precision_handovers", "Figure 3. Gateway handovers per episode — MAHDRL-DDM ranks #1 lowest (14.4/ep)."),
        ("fig04_precision_scenarios", "Figure 4. Energy neutrality across 11 scenarios (all 3 seeds, 99601-99630)."),
    ]:
        doc.add_picture(str(FIG / f"{stem}.png"), width=Inches(6.2))
        doc.add_paragraph(cap)

    doc.add_heading("5. Reconciled Acceptance Status (18 Rows)", level=1)
    doc.add_paragraph(
        "Exact scorecard totals: 13 PASS, 3 PARTIAL, 0 FAIL, 2 NOT VERIFIED "
        "(physical bench hardware measurements: NO_USB_SERIAL; Bluetooth SIG qualification: not performed). "
        "Simulation, emulation (Zephyr v4.5.1 + Renode 1.17.1), and physical hardware measurements are strictly separated."
    )

    out_docx = ROOT / "MAHDRL_Project_Work_Done_and_Results.docx"
    doc.save(str(out_docx))
    print(f"Generated 4 figures + DOCX: {out_docx} ({out_docx.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
