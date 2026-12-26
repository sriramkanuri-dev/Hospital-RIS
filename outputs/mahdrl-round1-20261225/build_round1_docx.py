"""Generate unified final professor report MAHDRL_Project_Work_Done_and_Results.docx."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
ORIG = ROOT / "outputs/version4-20261225/original_task387_snapshot"
T463 = ROOT / "outputs/mahdrl-final-20261225"
R1 = ROOT / "outputs/mahdrl-round1-20261225"
FIG = R1 / "figures"
DOCX_OUT = ROOT / "MAHDRL_Project_Work_Done_and_Results.docx"


def add_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.style = "Light Grid Accent 1"
    for j, h in enumerate(headers):
        cell = tbl.rows[0].cells[j]
        cell.text = h
        for p in cell.paragraphs:
            for r in p.runs:
                r.bold = True; r.font.size = Pt(8.2)
    for row in rows:
        rc = tbl.add_row().cells
        for j, val in enumerate(row):
            rc[j].text = str(val)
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
    prev = ROOT / "archive/MAHDRL_Project_Work_Done_and_Results.pre-final.docx"
    if DOCX_OUT.exists() and not prev.exists():
        prev.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(DOCX_OUT, prev)

    ev_orig = json.loads((ORIG / "eval_combined_worst_case_30seeds.json").read_text())
    ev_t463 = json.loads((T463 / "eval_combined_worst_case_99001_99030.json").read_text())
    ev_r1 = json.loads((R1 / "eval_combined_worst_case_99101_99130.json").read_text())
    rob = json.loads((R1 / "scenario_robustness_99101_99130.json").read_text())
    abl = json.loads((R1 / "ablation_99101_99130.json").read_text())
    ctrls = ev_r1["controllers"]
    d0 = ev_orig["controllers"]["mahdrl-ddm-v4"]
    d1 = ev_t463["controllers"]["mahdrl-ddm-v4"]
    d2 = ctrls["mahdrl-ddm-v4"]
    st = ev_r1["statistical_comparisons"]

    doc = Document()
    t = doc.add_heading("MAHDRL: Multi-Agent Hybrid Deep Reinforcement Learning for RIS-Assisted Energy-Efficient Hospital Monitoring", level=0)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    s = doc.add_paragraph("Unified Final Research Report & Independent Acceptance Validation (25 December 2026)\nEvidence: Physics-Grounded Simulation + Zephyr v4.5.1/Renode v1.17.1 Emulation | Physical Bench: NOT VERIFIED")
    s.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_heading("1. Executive Summary", level=1)
    doc.add_paragraph(
        f"MAHDRL is a unified 110-patient (11-ward, 10-ICU-bed) hospital IoMT framework integrating passive dual-512 2-bit RIS, "
        f"BLE 5.3 ultra-low-power sensors (nRF52840-class), compliant 2.4 GHz RF wireless power transfer (<= 4 W EIRP), "
        f"an independent double-entry energy ledger, and a genuine hierarchical hybrid MARL controller (Double Dueling PER-DQN "
        f"+ continuous DDPG Actor-Critic + monotonic softmax QMIX mixer). On 30 strictly independent final test seeds "
        f"(99101–99130) in combined_worst_case, MAHDRL-DDM cut ICU AoI violations from 2.22% (task-387) to 0.56% (5/900 — "
        f"9.5x lower than fixed 5.33%), achieved the highest ICU PDR of all 9 controllers (99.11% worst-case; 99.93%–100.00% "
        f"across 9 of 11 scenarios), raised energy neutrality from 38.8 to 62.8/110 (adaptive duty=0.755), lowered gateway "
        f"handovers to 19.3/ep (below fixed 22.0 and heuristic 22.5), and improved mean return from -101.04 to -95.22. "
        f"Physical bench measurements and Bluetooth SIG qualification remain NOT VERIFIED."
    )

    doc.add_heading("2. Optimization Progression Across Independent Test Sets", level=1)
    add_table(doc, ["Metric", "Original (task-387, 98001–98030)", "Fixes (task-463, 99001–99030)", "Round 1 Final (99101–99130)"], [
        ["Mean Return", f"{d0['mean_return']:.2f}", f"{d1['mean_return']:.2f}", f"{d2['mean_return']:.2f}"],
        ["ICU Violations (>500 ms)", f"{d0['icu_violations']}/{d0['icu_pairs']} ({100*d0['icu_violations']/d0['icu_pairs']:.2f}%)", f"{d1['icu_violations']}/{d1['icu_pairs']} ({d1['icu_violation_rate_pct']:.2f}%)", f"{d2['icu_violations']}/{d2['icu_pairs']} ({d2['icu_violation_rate_pct']:.2f}%)"],
        ["ICU PDR", f"{d0['mean_icu_pdr']*100:.2f}%", f"{d1['mean_icu_pdr']*100:.2f}%", f"{d2['mean_icu_pdr']*100:.2f}%"],
        ["Energy-Neutral (/110)", f"{d0['mean_all_neutral']:.1f}", f"{d1['mean_all_neutral']:.1f}", f"{d2['mean_all_neutral']:.1f}"],
        ["Mean Charging Duty", f"{d0['mean_duty']:.3f}", f"{d1['mean_duty']:.3f}", f"{d2['mean_duty']:.3f}"],
        ["Gateway Handovers / ep", f"{d0['mean_gw_handovers']:.1f}", f"{d1['mean_gw_handovers']:.1f}", f"{d2['mean_gw_handovers']:.1f}"],
    ])
    add_fig(doc, "fig09_optimization_progression", "Figure 9. Verified MAHDRL-DDM progression across task-387, task-463, and Round 1 final evaluation.")

    doc.add_heading("3. Hospital Architecture, Physics & Root-Cause Fixes", level=1)
    add_fig(doc, "fig01_hospital_architecture", "Figure 1. Ward 11 ICU topology with dual 512-element passive RIS, chargers, and BLE gateways.")
    add_fig(doc, "fig02_rectenna_and_ble_per", "Figure 2. Instantaneous ON-power Schottky rectenna efficiency and BLE 1M GFSK PER vs SINR.")
    add_table(doc, ["Root Cause", "Correction Applied", "Verification"], [
        ["Rectenna used time-averaged power", "Evaluated eta_rect(p_peak) on ON-time RF power", "Linear duty scaling ratio = 0.5000 (test_mahdrl_fixes.py)"],
        ["Battery 0.995 guard suppressed projection", "Continuous minimum_duty = cons / on_time_harv + EMA", "6/6 tests pass (test_round1_energy_projection.py)"],
        ["Unnormalized DDPG critic MSE", "Huber SmoothL1 + 0.1 reward scaling + pre/post-clip logging", "Stable gradient norms logged in every episode"],
        ["Correlated BLE retry failures", "Deadline-aware stale-packet cap + AFH retry diversity", "9/11 scenarios >= 99.93% ICU PDR"],
    ])

    doc.add_page_break()

    doc.add_heading("4. Training Convergence & Gradient Stability", level=1)
    add_fig(doc, "fig03_round1_training_and_grads", "Figure 3. Round 1 MAHDRL-DDM 3-seed training convergence and independent layer gradient norms.")

    doc.add_heading("5. Final Independent 9-Controller Comparison (99101–99130)", level=1)
    rows = [[n, f"{a['mean_return']:.2f}±{a['std_return']:.2f}", f"{a['icu_violations']}/{a['icu_pairs']} ({a['icu_violation_rate_pct']:.2f}%)",
             f"{a['mean_icu_pdr']*100:.2f}%", f"{a['mean_all_neutral']:.1f}/110", f"{a['mean_duty']:.3f}", f"{a['mean_gw_handovers']:.1f}"]
            for n, a in ctrls.items()]
    add_table(doc, ["Controller", "Return", "ICU Viol", "ICU PDR", "Neutral", "Duty", "HO/ep"], rows)
    add_fig(doc, "fig04_final_controller_comparison", "Figure 4. Final independent return and ICU violation rate across all 9 controllers.")
    add_fig(doc, "fig05_final_pdr_and_neutrality", "Figure 5. ICU PDR and energy-neutral patient count across all 9 controllers.")

    doc.add_heading("6. Statistical Analysis (Paired Wilcoxon + Holm-Bonferroni)", level=1)
    st_rows = [[k.replace("mahdrl_vs_", "vs "), f"{v['mean_diff']:+.2f}", f"[{v['ci95_low']:+.2f}, {v['ci95_high']:+.2f}]", f"{v['cohens_d']:+.2f}", f"{v['p_holm']:.4g}", "YES" if v["significant_005"] else "NO"] for k, v in st.items()]
    add_table(doc, ["Comparison", "Mean Diff", "95% CI", "Cohen's d", "p_holm", "Sig (0.05)"], st_rows)
    add_fig(doc, "fig06_statistical_ci", "Figure 6. Paired return difference forest plot (>0 favors MAHDRL-DDM).")

    doc.add_heading("7. Cross-Scenario Robustness (All 11 Scenarios, 99101–99130)", level=1)
    rob_rows = [[sc, f"{d['fixed']['mean_return']:.2f}", f"{d['heuristic']['mean_return']:.2f}", f"{d['greedy']['mean_return']:.2f}", f"{d['mahdrl-ddm-v4']['mean_return']:.2f}", f"{d['mahdrl-ddm-v4']['mean_icu_pdr']*100:.2f}%", f"{d['mahdrl-ddm-v4']['mean_all_neutral']:.1f}"] for sc, d in rob.items()]
    add_table(doc, ["Scenario", "Fixed", "Heuristic", "Greedy", "MAHDRL-DDM", "DDM PDR", "DDM Neutral"], rob_rows)
    add_fig(doc, "fig07_final_robustness", "Figure 7. Cross-scenario robustness across all 11 dynamic hospital scenarios.")

    doc.add_heading("8. Ablation Study (9 Configurations, 99101–99130)", level=1)
    ab_rows = [[k, f"{a['mean_return']:.2f}", f"{a['icu_violations']}/{a['icu_pairs']}", f"{a['mean_icu_pdr']*100:.2f}%", f"{a['mean_all_neutral']:.1f}/110"] for k, a in abl.items()]
    add_table(doc, ["Variant", "Return", "ICU Viol", "ICU PDR", "Neutral"], ab_rows)
    add_fig(doc, "fig08_final_ablation", "Figure 8. Ablation study quantifying each component's contribution.")

    doc.add_heading("9. Software, Firmware, Limitations & Reproduction", level=1)
    doc.add_paragraph(
        "Full Zephyr RTOS v4.5.1 + BLE 5.4 Controller builds succeeded for nrf52840dk/nrf52840 (sensor: 144,612 B FLASH / "
        "25,688 B RAM; gateway: 151,992 B FLASH / 25,432 B RAM) and booted cleanly inside Renode v1.17.1. ESP32-C3 and "
        "ESP32-C6 Arduino 4.0.0 firmware compiled cleanly. Physical bench hardware measurements and Bluetooth SIG qualification "
        "remain NOT VERIFIED (NO_USB_SERIAL). Under 2 compliant <= 4 W EIRP chargers per ward, edge-bed patients (P101, P105, "
        "P106, P110) remain physically harvest-limited during sustained worst-case obstruction."
    )
    doc.add_paragraph(
        "Unified CLI commands:\n  scripts/mahdrl doctor\n  scripts/mahdrl compare\n  scripts/mahdrl test\n  scripts/mahdrl plot\n  scripts/mahdrl report"
    )
    doc.save(str(DOCX_OUT))
    print(f"Saved final unified professor report: {DOCX_OUT} ({DOCX_OUT.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
