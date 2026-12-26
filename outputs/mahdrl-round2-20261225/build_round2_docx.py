"""Generate final unified professor report MAHDRL_Project_Work_Done_and_Results.docx (Round 2)."""
from __future__ import annotations

import json
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
ORIG = ROOT / "outputs/version4-20261225/original_task387_snapshot"
R1 = ROOT / "outputs/mahdrl-round1-20261225"
R2 = ROOT / "outputs/mahdrl-round2-20261225"
FIG = R2 / "figures"
DOCX_OUT = ROOT / "MAHDRL_Project_Work_Done_and_Results.docx"


def add_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.style = "Light Grid Accent 1"
    for j, h in enumerate(headers):
        c = tbl.rows[0].cells[j]; c.text = h
        for p in c.paragraphs:
            for r in p.runs:
                r.bold = True; r.font.size = Pt(8.2)
    for row in rows:
        rc = tbl.add_row().cells
        for j, v in enumerate(row):
            rc[j].text = str(v)
            for p in rc[j].paragraphs:
                for r in p.runs:
                    r.font.size = Pt(7.8)


def add_fig(doc: Document, fname: str, caption: str, width_in: float = 6.2) -> None:
    p = FIG / f"{fname}.png"
    if not p.exists():
        return
    ip = doc.add_paragraph(); ip.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ip.add_run().add_picture(str(p), width=Inches(width_in))
    cp = doc.add_paragraph(caption); cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in cp.runs:
        r.italic = True; r.font.size = Pt(8.3)


def main() -> None:
    ev_orig = json.loads((ORIG / "eval_combined_worst_case_30seeds.json").read_text())
    ev_r1 = json.loads((R1 / "eval_combined_worst_case_99101_99130.json").read_text())
    ev_r2 = json.loads((R2 / "eval_combined_worst_case_99201_99230.json").read_text())
    rob = json.loads((R2 / "scenario_robustness_99201_99230.json").read_text())
    abl = json.loads((R2 / "ablation_99201_99230.json").read_text())
    ctrls = ev_r2["controllers"]
    d0 = ev_orig["controllers"]["mahdrl-ddm-v4"]
    d1 = ev_r1["controllers"]["mahdrl-ddm-v4"]
    d2 = ctrls["mahdrl-ddm-v4"]
    st = ev_r2["statistical_comparisons"]

    doc = Document()
    t = doc.add_heading("MAHDRL: Multi-Agent Hybrid Deep Reinforcement Learning for RIS-Assisted Energy-Efficient Hospital Monitoring", level=0)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    s = doc.add_paragraph("Final Unified Research Report — Round 2 (25 December 2026)\n5-Charger Distributed Infrastructure (<=4 W EIRP, 0.1904 W/m^2 ICNIRP-Compliant) | Physical Bench: NOT VERIFIED")
    s.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_heading("1. Executive Summary", level=1)
    doc.add_paragraph(
        f"MAHDRL unifies a 110-patient (11-ward, 10-ICU-bed) hospital IoMT simulation with passive dual-512 2-bit RIS panels, "
        f"BLE 5.3 sensors (nRF52840-class), compliant 2.4 GHz RF wireless power transfer, an independent double-entry energy ledger, "
        f"and a genuine hierarchical hybrid DQN+DDPG+QMIX controller. Round 2 resolved the 2-charger geometric deficit by deploying "
        f"5 distributed ceiling chargers per ward (each <=4 W EIRP; max aggregate exposure 0.1904 W/m^2, 52.5x below ICNIRP 10 W/m^2) "
        f"and an ICU TX-power margin safeguard (<=+4 dBm). Evaluated on 30 strictly independent final seeds (99201–99230), "
        f"MAHDRL-DDM achieved mean return {d2['mean_return']:.2f}, ICU violation rate {d2['icu_violation_rate_pct']:.2f}% "
        f"({d2['icu_violations']}/{d2['icu_pairs']}), ICU PDR {d2['mean_icu_pdr']*100:.2f}%, energy-neutral patients "
        f"{d2['mean_all_neutral']:.1f}/110, gateway handovers {d2['mean_gw_handovers']:.1f}/ep, and conservation residual "
        f"{d2['max_ledger_residual_j']:.2e} J. Physical bench measurements and Bluetooth SIG qualification remain NOT VERIFIED."
    )

    doc.add_heading("2. Optimization Progression (Original → Round 1 → Round 2)", level=1)
    add_table(doc, ["Metric", "Original (2-ch, 98001–98030)", "Round 1 (2-ch, 99101–99130)", "Round 2 (5-ch, 99201–99230)"], [
        ["Mean Return", f"{d0['mean_return']:.2f}", f"{d1['mean_return']:.2f}", f"{d2['mean_return']:.2f}"],
        ["ICU Violations (>500 ms)", f"{d0['icu_violations']}/{d0['icu_pairs']} ({100*d0['icu_violations']/d0['icu_pairs']:.2f}%)", f"{d1['icu_violations']}/{d1['icu_pairs']} ({d1['icu_violation_rate_pct']:.2f}%)", f"{d2['icu_violations']}/{d2['icu_pairs']} ({d2['icu_violation_rate_pct']:.2f}%)"],
        ["ICU PDR", f"{d0['mean_icu_pdr']*100:.2f}%", f"{d1['mean_icu_pdr']*100:.2f}%", f"{d2['mean_icu_pdr']*100:.2f}%"],
        ["Energy-Neutral (/110)", f"{d0['mean_all_neutral']:.1f}", f"{d1['mean_all_neutral']:.1f}", f"{d2['mean_all_neutral']:.1f}"],
        ["Gateway Handovers / ep", f"{d0['mean_gw_handovers']:.1f}", f"{d1['mean_gw_handovers']:.1f}", f"{d2['mean_gw_handovers']:.1f}"],
    ])
    add_fig(doc, "fig07_optimization_progression", "Figure 7. MAHDRL-DDM verified progression across Original, Round 1, and Round 2.")
    add_fig(doc, "fig01_hospital_5charger_topology", "Figure 1. Ward 11 ICU topology with 5 distributed <=4 W EIRP chargers and dual 512-element passive RIS.")

    doc.add_page_break()
    doc.add_heading("3. Final 9-Controller Comparison (99201–99230, 5-Charger Infrastructure)", level=1)
    add_table(doc, ["Controller", "Return", "ICU Viol", "ICU PDR", "Neutral", "Duty", "HO/ep"],
              [[n, f"{a['mean_return']:.2f}±{a['std_return']:.2f}", f"{a['icu_violations']}/{a['icu_pairs']} ({a['icu_violation_rate_pct']:.2f}%)",
                f"{a['mean_icu_pdr']*100:.2f}%", f"{a['mean_all_neutral']:.1f}/110", f"{a['mean_duty']:.3f}", f"{a['mean_gw_handovers']:.1f}"]
               for n, a in ctrls.items()])
    add_fig(doc, "fig02_final_controller_comparison", "Figure 2. Final Round 2 return and ICU violation rate across all 9 controllers.")
    add_fig(doc, "fig03_final_pdr_and_neutrality", "Figure 3. Final Round 2 ICU PDR and energy-neutral patient count (/110).")

    doc.add_heading("4. Statistical Analysis (Paired Wilcoxon + Holm-Bonferroni)", level=1)
    add_table(doc, ["Comparison", "Mean Diff", "95% CI", "Cohen's d", "p_holm", "Sig (0.05)"],
              [[k.replace("mahdrl_vs_", "vs "), f"{v['mean_diff']:+.2f}", f"[{v['ci95_low']:+.2f}, {v['ci95_high']:+.2f}]", f"{v['cohens_d']:+.2f}", f"{v['p_holm']:.4g}", "YES" if v["significant_005"] else "NO"] for k, v in st.items()])
    add_fig(doc, "fig04_statistical_ci", "Figure 4. Paired return difference forest plot (99201–99230).")

    doc.add_heading("5. Cross-Scenario Robustness (11 Scenarios, 99201–99230)", level=1)
    add_table(doc, ["Scenario", "Fixed", "Heuristic", "Greedy", "MAHDRL-DDM", "DDM Viol", "DDM PDR", "DDM Neut"],
              [[sc, f"{d['fixed']['mean_return']:.2f}", f"{d['heuristic']['mean_return']:.2f}", f"{d['greedy']['mean_return']:.2f}", f"{d['mahdrl-ddm-v4']['mean_return']:.2f}",
                f"{d['mahdrl-ddm-v4']['icu_violations']}/300", f"{d['mahdrl-ddm-v4']['mean_icu_pdr']*100:.2f}%", f"{d['mahdrl-ddm-v4']['mean_all_neutral']:.1f}"] for sc, d in rob.items()])
    add_fig(doc, "fig05_final_robustness", "Figure 5. Cross-scenario robustness across all 11 dynamic hospital scenarios.")

    doc.add_heading("6. Ablation Study (9 Configurations, 99201–99230)", level=1)
    add_table(doc, ["Variant", "Return", "ICU Viol", "ICU PDR", "Neutral"],
              [[k, f"{a['mean_return']:.2f}", f"{a['icu_violations']}/{a['icu_pairs']}", f"{a['mean_icu_pdr']*100:.2f}%", f"{a['mean_all_neutral']:.1f}/110"] for k, a in abl.items()])
    add_fig(doc, "fig06_final_ablation", "Figure 6. Ablation study quantifying each component's contribution.")

    doc.add_heading("7. Firmware, Integrity, Limitations & Reproduction", level=1)
    doc.add_paragraph(
        "Full Zephyr RTOS v4.5.1 + BLE 5.4 Controller builds succeeded for nrf52840dk/nrf52840 and booted inside Renode v1.17.1. "
        "ESP32-C3 and ESP32-C6 Arduino 4.0.0 firmware compiled cleanly. Physical bench hardware measurements and Bluetooth SIG "
        "qualification remain NOT VERIFIED (NO_USB_SERIAL). The 5-charger configuration is explicitly documented as a revised "
        "infrastructure configuration (configs/version4/hospital_v4_5charger.json), preserving original 2-charger results separately."
    )
    doc.add_paragraph("Commands:\n  scripts/mahdrl doctor\n  scripts/mahdrl compare\n  scripts/mahdrl test\n  scripts/mahdrl plot\n  scripts/mahdrl report")
    doc.save(str(DOCX_OUT))
    print(f"Saved Round 2 final professor report: {DOCX_OUT} ({DOCX_OUT.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
