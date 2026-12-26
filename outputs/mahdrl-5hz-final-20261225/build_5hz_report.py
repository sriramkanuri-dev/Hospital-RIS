"""Generate Final Exact-5-Hz MAHDRL Figures (PNG/SVG/PDF/CSV) & Professor DOCX."""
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
OUT = ROOT / "outputs/mahdrl-5hz-final-20261225"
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
    ev = json.loads((OUT / "eval_combined_worst_case_99801_99830.json").read_text())
    sc = json.loads((OUT / "scenario_robustness_99801_99830.json").read_text())
    ab = json.loads((OUT / "ablation_99801_99830.json").read_text())
    ctrls = list(ev["controllers"].keys())
    colors = ["#4c78a8" if c != "mahdrl-ddm-v4" else "#d62728" for c in ctrls]

    # Fig 1: Exact 5 Hz Mean Return
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    vals = [ev["controllers"][c]["mean_return"] for c in ctrls]
    ax.bar(ctrls, vals, color=colors)
    ax.set_ylabel("Mean Episode Return (Higher is Better)")
    ax.set_title("Exact 5 Hz Combined Worst-Case Mean Return (99801-99830)")
    ax.tick_params(axis="x", rotation=25)
    for i, v in enumerate(vals): ax.text(i, v + 0.8, f"{v:.2f}", ha="center", va="bottom", fontsize=7.5)
    save_fig(fig, "fig01_5hz_return", [{"controller": c, "mean_return": ev["controllers"][c]["mean_return"]} for c in ctrls])

    # Fig 2: Exact 5 Hz ICU Violations
    fig, ax = plt.subplots(figsize=(8.5, 4.2))
    vr = [ev["controllers"][c]["icu_violation_rate_pct"] for c in ctrls]
    ax.bar(ctrls, vr, color=colors)
    ax.set_ylabel("ICU AoI Violation Rate (>500 ms, %)")
    ax.set_title("Exact 5 Hz ICU AoI Violations (99801-99830) — MAHDRL 10/900 vs DQN 28/900")
    ax.tick_params(axis="x", rotation=25)
    for i, v in enumerate(vr): ax.text(i, v + 0.1, f"{v:.2f}%", ha="center", va="bottom", fontsize=7.5)
    save_fig(fig, "fig02_5hz_violations", [{"controller": c, "violations": ev["controllers"][c]["icu_violations"], "rate_pct": ev["controllers"][c]["icu_violation_rate_pct"]} for c in ctrls])

    # Fig 3: 11-Scenario Energy Neutrality (10/11 at 110.0/110 min 110!)
    sc_names = list(sc.keys())
    neut = [sc[s]["mahdrl-ddm-v4"]["mean_all_neutral"] for s in sc_names]
    fig, ax = plt.subplots(figsize=(9.5, 4.2))
    ax.bar(sc_names, neut, color=["#2ca02c" if v == 110.0 else "#ff7f0e" for v in neut])
    ax.axhline(110.0, color="black", linestyle="--", linewidth=0.9, label="110/110 Beds")
    ax.set_ylim(98, 112)
    ax.set_ylabel("Mean Energy-Neutral Patients (/110)")
    ax.set_title("Exact 5 Hz Energy Neutrality Across 11 Scenarios (10/11 at 110/110 min 110)")
    ax.tick_params(axis="x", rotation=30)
    ax.legend()
    save_fig(fig, "fig03_5hz_scenario_neutrality", [{"scenario": s, **sc[s]["mahdrl-ddm-v4"]} for s in sc_names])

    # Fig 4: Exact 5 Hz Ablation Study (energy projection: 106.1 -> 0.0!)
    ab_names = [k for k in ab if k != "no_gateway_redundancy"]
    ab_neut = [ab[k]["mean_all_neutral"] for k in ab_names]
    fig, ax = plt.subplots(figsize=(9.5, 4.2))
    ax.bar(ab_names, ab_neut, color=["#d62728" if k == "full_mahdrl_ddm_v4" else "#4c78a8" for k in ab_names])
    ax.set_ylabel("Mean Energy-Neutral Patients (/110)")
    ax.set_title("Exact 5 Hz Ablation: Removing Energy Projection Drops 106.1 -> 0.0/110")
    ax.tick_params(axis="x", rotation=28)
    save_fig(fig, "fig04_5hz_ablation", [{"ablation": k, **ab[k]} for k in ab])

    # Build final Professor DOCX
    doc = Document()
    doc.add_heading("MAHDRL: Multi-Agent Hierarchical Deep Reinforcement Learning for Dual-RIS BLE Hospital IoMT", level=0)
    p = doc.add_paragraph()
    r = p.add_run("Final Corrected Exact-5-Hz Validation & System Verification Report  |  25 December 2026")
    r.bold = True; r.font.size = Pt(11)

    doc.add_heading("1. Executive Summary & Workload Correction", level=1)
    doc.add_paragraph(
        "During the system engineering audit, a step-discretization defect was identified: int(round(5.0 * 0.25)) = 1 "
        "produced 4.0 Hz effective ICU traffic (120 pkts/30s) instead of 5.0 Hz (150 pkts/30s). This defect has been "
        "fixed via an exact integer-index periodic scheduler over [0, T) preserving dt_s = 0.25 s, yielding exactly "
        "1,500 ICU + 3,000 normal = 4,500 packets per 30 s episode (verified by tests/test_exact_5hz_traffic.py). "
        "Verified runtime infrastructure: 11 wards, 110 patients (10 ICU + 100 normal), 2 passive 512-element 2-bit RIS "
        "panels in Ward 11 (1,024 elements, unit-modulus error = 0.0), 2 BLE gateways/ward with causal warm-standby failover, "
        "and 5 RF chargers/ward x 11 wards = 55 total ward-local chargers (each <= 4.0 W EIRP; max aggregate exposure "
        "0.1904 W/m^2, 52.5x below ICNIRP 10.0 W/m^2). All 5 learning algorithms were fairly retrained (15 runs x 150 ep) "
        "and evaluated on strictly unseen seeds 99801-99830."
    )

    doc.add_heading("2. Final Exact-5-Hz Combined Worst-Case Results (99801-99830)", level=1)
    tbl = doc.add_table(rows=1, cols=7); tbl.style = "Table Grid"
    for i, h in enumerate(["Controller", "Mean Return", "ICU Viol", "ICU PDR", "Neutral (min)", "HO/ep", "RIS sw/ep"]):
        tbl.rows[0].cells[i].text = h
    for c in ctrls:
        d = ev["controllers"][c]; row = tbl.add_row().cells
        row[0].text = c; row[1].text = f"{d['mean_return']:.2f}"
        row[2].text = f"{d['icu_violations']}/{d['icu_pairs']} ({d['icu_violation_rate_pct']:.2f}%)"
        row[3].text = f"{100.0 * d['mean_icu_pdr']:.2f}%"
        row[4].text = f"{d['mean_all_neutral']:.1f}/110 ({d['min_all_neutral']})"
        row[5].text = f"{d['mean_gw_handovers']:.1f}"; row[6].text = f"{d['mean_ris_switches']:.1f}"

    doc.add_heading("3. Eleven-Scenario Robustness at Exact 5 Hz (3 Seeds, n = 900 pairs/scenario)", level=1)
    t2 = doc.add_table(rows=1, cols=5); t2.style = "Table Grid"
    for i, h in enumerate(["Scenario", "Mean Return", "ICU Viol", "ICU PDR", "Neutral (min)"]):
        t2.rows[0].cells[i].text = h
    for s in sc_names:
        d = sc[s]["mahdrl-ddm-v4"]; row = t2.add_row().cells
        row[0].text = s; row[1].text = f"{d['mean_return']:.2f}"
        row[2].text = f"{d['icu_violations']}/{d['icu_pairs']}"
        row[3].text = f"{100.0 * d['mean_icu_pdr']:.2f}%"
        row[4].text = f"{d['mean_all_neutral']:.1f}/110 ({d['min_all_neutral']})"

    doc.add_heading("4. Figures", level=1)
    for stem, cap in [
        ("fig01_5hz_return", "Figure 1. Exact 5 Hz combined worst-case mean return (99801-99830)."),
        ("fig02_5hz_violations", "Figure 2. Exact 5 Hz ICU AoI violation rate (>500 ms) — MAHDRL 10/900 vs DQN 28/900."),
        ("fig03_5hz_scenario_neutrality", "Figure 3. Exact 5 Hz energy neutrality across 11 scenarios (10/11 at 110/110 min 110)."),
        ("fig04_5hz_ablation", "Figure 4. Exact 5 Hz ablation — removing energy projection collapses neutrality 106.1 -> 0.0/110."),
    ]:
        doc.add_picture(str(FIG / f"{stem}.png"), width=Inches(6.2))
        doc.add_paragraph(cap)

    topo_png = ROOT / "outputs/mahdrl-system-audit-20261225/figures/fig_ward11_topology_and_rf.png"
    if topo_png.exists():
        doc.add_picture(str(topo_png), width=Inches(6.2))
        doc.add_paragraph("Figure 5. Coordinate-derived Ward 11 ICU topology and aggregate RF power density map.")

    doc.add_heading("5. Reconciled Acceptance Status & Historical 4 Hz Distinction", level=1)
    doc.add_paragraph(
        "Exact 18-row scorecard (exact 5 Hz, 99801-99830): 12 PASS, 4 PARTIAL, 0 FAIL, 2 NOT VERIFIED "
        "(physical bench hardware: NO_USB_SERIAL; formal Bluetooth SIG qualification: not performed). "
        "Historical 4.0 Hz results (99601-99630: #1 return -87.05, p_holm <= 7.91e-5 vs all 8; 99701-99730: -86.89) "
        "are preserved separately and never mixed with final 5.0 Hz claims."
    )

    out_docx = ROOT / "MAHDRL_Project_Work_Done_and_Results.docx"
    doc.save(str(out_docx))
    print(f"Generated 4 exact-5Hz figures + DOCX: {out_docx} ({out_docx.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
