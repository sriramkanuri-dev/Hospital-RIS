"""Generate unified professor report MAHDRL_Project_Work_Done_and_Results.docx."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
ORIG = ROOT / "outputs/version4-20261225/original_task387_snapshot"
OUT = ROOT / "outputs/mahdrl-final-20261225"
FIG = OUT / "figures"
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
    # Preserve previous professor report before writing unified final report
    prev = ROOT / "archive/MAHDRL_Project_Work_Done_and_Results.pre-final.docx"
    if DOCX_OUT.exists() and not prev.exists():
        prev.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(DOCX_OUT, prev)

    ev_old = json.loads((ORIG / "eval_combined_worst_case_30seeds.json").read_text())
    ev_new = json.loads((OUT / "eval_combined_worst_case_99001_99030.json").read_text())
    rob = json.loads((OUT / "scenario_robustness_99001_99030.json").read_text())
    abl = json.loads((OUT / "ablation_99001_99030.json").read_text())
    ctrls = ev_new["controllers"]
    ddm = ctrls["mahdrl-ddm-v4"]
    old_ddm = ev_old["controllers"]["mahdrl-ddm-v4"]
    st = ev_new["statistical_comparisons"]

    doc = Document()
    t = doc.add_heading("MAHDRL: Multi-Agent Hybrid Deep Reinforcement Learning for RIS-Assisted Energy-Efficient Hospital Monitoring", level=0)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    s = doc.add_paragraph("Unified Final Research Report & Independent Validation (25 December 2026)\nEvidence: Physics-Grounded Simulation + Zephyr v4.5.1/Renode v1.17.1 Emulation | Physical Bench: NOT VERIFIED")
    s.alignment = WD_ALIGN_PARAGRAPH.CENTER

    doc.add_heading("1. Executive Summary", level=1)
    doc.add_paragraph(
        f"MAHDRL is a unified, physics-grounded 110-patient (11-ward, 10-ICU-bed) hospital IoMT monitoring framework combining "
        f"passive dual-512 2-bit RIS panels, BLE 5.3 ultra-low-power sensors (nRF52840-class), compliant 2.4 GHz RF wireless "
        f"power transfer (<= 4 W EIRP), an independent double-entry energy ledger, and a genuine hierarchical hybrid MARL "
        f"controller (Double Dueling PER-DQN + continuous DDPG Actor-Critic + monotonic softmax QMIX mixer). "
        f"Following root-cause diagnosis and targeted physics/control corrections, MAHDRL-DDM evaluated on 30 strictly "
        f"independent test seeds (99001–99030) in combined_worst_case achieved mean return {ddm['mean_return']:.2f} "
        f"(up from {old_ddm['mean_return']:.2f}), ICU violation rate {ddm['icu_violation_rate_pct']:.2f}% "
        f"(from {100*old_ddm['icu_violations']/old_ddm['icu_pairs']:.2f}%), ICU PDR {ddm['mean_icu_pdr']*100:.2f}% "
        f"(from {old_ddm['mean_icu_pdr']*100:.2f}%), and energy-neutral patients {ddm['mean_all_neutral']:.1f}/110 "
        f"(from {old_ddm['mean_all_neutral']:.1f}/110). Physical bench hardware measurements and Bluetooth SIG qualification "
        f"remain NOT VERIFIED."
    )

    doc.add_heading("2. Tools, Technologies and Exact Versions", level=1)
    add_table(doc, ["Component", "Version", "Role"], [
        ["Python / PyTorch", "Python 3.11.18, PyTorch 2.7.1+cpu (16 cores)", "Simulation, MARL training & evaluation"],
        ["NumPy / SciPy / Matplotlib / python-docx", "1.26.4 / 1.14.1 / 3.9.2 / 1.2.0", "Numerics, Wilcoxon/bootstrap stats, figures, DOCX"],
        ["Zephyr RTOS + SDK", "Zephyr v4.5.1 + SDK v1.0.1 (arm-zephyr-eabi-gcc 14.3.0)", "Full nRF52840 BLE 5.4 sensor & gateway firmware"],
        ["Arduino CLI + ESP32 Core", "arduino-cli 1.6.1, esp32:esp32 4.0.0 (riscv32-esp-elf-gcc 15.2.0)", "ESP32-C3 / ESP32-C6 firmware builds"],
        ["Renode MCU Emulator", "Renode v1.17.1 (.NET 10.0.15)", "nRF52840 Cortex-M4 & Zephyr BLE boot verification"],
        ["Unified CLI", "scripts/mahdrl (wardrl/cli.py)", "doctor / simulate / compare / evaluate / train / test / plot / report"],
    ])

    doc.add_heading("3. Hospital Architecture and Physical Constraints", level=1)
    doc.add_paragraph(
        "11 wards x 10 beds = 110 patients (Ward 11 = ICU, patients 101–110, 5 Hz; Wards 1–10 = normal, 1 Hz). "
        "Two passive 512-element (16x32) 2-bit quantized RIS panels operate at 2.44 GHz (unit-modulus error 0.0, eta_r = 0.80). "
        "Sensor TX power stays in [-8, +4] dBm (strictly <= 17 dBm cap). Two dedicated RF chargers per ward operate at "
        "2.40 GHz under WPC India G.S.R. 45(E) (<= 4 W EIRP) and DoT/ICNIRP aggregate exposure (<= 10 W/m^2)."
    )
    add_fig(doc, "fig01_hospital_architecture", "Figure 1. Ward 11 ICU spatial topology.")
    add_fig(doc, "fig02_rectenna_and_ble_per", "Figure 2. Corrected instantaneous ON-power Schottky rectenna efficiency and BLE 1M GFSK PER curve.")

    doc.add_heading("4. Root-Cause Corrections Applied", level=1)
    add_table(doc, ["Root Cause", "Evidence", "Correction"], [
        ["Rectenna evaluated at time-averaged power", "ratio(duty=0.5/1.0)=0.366 instead of 0.500", "Evaluate eta_rect(p_peak) at instantaneous ON-time power (energy_ledger_v4.py)"],
        ["DDPG actor under-drove duty_cycle", "duty=0.534, harv=79.2 uW, neut=38.8/110", "Energy-aware minimum feasible duty projection (mahdrl_ddm_v4.py)"],
        ["Unnormalized DDPG critic MSE", "Pre-clip grad norms 10.33–15.48", "Huber SmoothL1 loss + 0.1 reward scaling + pre/post-clip norm logging"],
        ["BLE correlated retry failures & backlog", "PDR=98.64%, 20/900 ICU violations", "Deadline-aware stale-packet queue cap + AFH retry frequency diversity"],
    ])
    add_fig(doc, "fig10_before_vs_after_optimization", "Figure 10. Before (task-387, 98001–98030) vs After optimization (final, 99001–99030).")

    doc.add_page_break()

    doc.add_heading("5. Training Convergence and Gradient Stability", level=1)
    add_fig(doc, "fig03_training_convergence", "Figure 3. Three-seed training convergence (10-ep moving average) on combined_worst_case.")
    add_fig(doc, "fig04_gradient_stability", "Figure 4. Independent gradient norms across DQN, QMIX mixer, and DDPG critic (pre- and post-clip).")

    doc.add_heading("6. Independent Final Evaluation (Seeds 99001–99030)", level=1)
    rows = []
    for n, a in ctrls.items():
        rows.append([
            n, f"{a['mean_return']:.2f}±{a['std_return']:.2f}", f"{a['icu_violations']}/{a['icu_pairs']} ({a['icu_violation_rate_pct']:.1f}%)",
            f"{a['max_icu_peak_s']*1000:.0f}", f"{a['mean_icu_pdr']*100:.2f}%",
            f"{a['icu_cons_med_uw']:.1f}/{a['icu_harv_med_uw']:.1f}", f"{a['mean_all_neutral']:.1f}/110",
            f"{a['mean_duty']:.3f}", f"{a['mean_gw_handovers']:.1f}",
        ])
    add_table(doc, ["Controller", "Return", "ICU Viol", "Peak (ms)", "ICU PDR", "Cons/Harv (uW)", "Neutral", "Duty", "HO/ep"], rows)
    add_fig(doc, "fig05_final_controller_comparison", "Figure 5. Independent 30-seed mean return and ICU violation rate across all 9 controllers.")
    add_fig(doc, "fig06_final_pdr_and_neutrality", "Figure 6. ICU PDR and energy-neutral patient count (/110) with corrected rectenna model.")

    doc.add_heading("7. Statistical Analysis (Paired Wilcoxon + Holm-Bonferroni)", level=1)
    st_rows = [[k.replace("mahdrl_vs_", "vs "), f"{v['mean_diff']:+.2f}", f"[{v['ci95_low']:+.2f}, {v['ci95_high']:+.2f}]", f"{v['cohens_d']:+.2f}", f"{v['p_holm']:.4g}", "YES" if v["significant_005"] else "NO"] for k, v in st.items()]
    add_table(doc, ["Comparison", "Mean Diff", "95% CI", "Cohen's d", "p_holm", "Sig (0.05)"], st_rows)
    add_fig(doc, "fig07_statistical_ci", "Figure 7. Paired return difference forest plot (>0 favors MAHDRL-DDM).")

    doc.add_heading("8. Robustness Across All 11 Hospital Scenarios", level=1)
    rob_rows = [[sc, f"{d['fixed']['mean_return']:.2f}", f"{d['heuristic']['mean_return']:.2f}", f"{d['greedy']['mean_return']:.2f}", f"{d['mahdrl-ddm-v4']['mean_return']:.2f}", f"{d['mahdrl-ddm-v4']['mean_icu_pdr']*100:.2f}%"] for sc, d in rob.items()]
    add_table(doc, ["Scenario", "Fixed", "Heuristic", "Greedy", "MAHDRL-DDM", "DDM PDR"], rob_rows)
    add_fig(doc, "fig08_final_robustness", "Figure 8. Cross-scenario robustness across all 11 dynamic hospital scenarios.")

    doc.add_heading("9. Ablation Studies (9 Configurations)", level=1)
    ab_rows = [[k, f"{a['mean_return']:.2f}", f"{a['icu_violations']}/{a['icu_pairs']}", f"{a['mean_icu_pdr']*100:.2f}%", f"{a['mean_all_neutral']:.1f}/110", f"{a['mean_gw_handovers']:.1f}"] for k, a in abl.items()]
    add_table(doc, ["Variant", "Return", "ICU Viol", "ICU PDR", "Neutral", "HO/ep"], ab_rows)
    add_fig(doc, "fig09_final_ablation", "Figure 9. Ablation study quantifying each component's contribution.")

    doc.add_heading("10. Software, Firmware, Limitations & Reproduction", level=1)
    doc.add_paragraph(
        "Full Zephyr RTOS v4.5.1 + BLE 5.4 Controller builds succeeded for nrf52840dk/nrf52840 and booted inside Renode v1.17.1; "
        "ESP32-C3 and ESP32-C6 Arduino 4.0.0 firmware compiled cleanly. Physical bench hardware measurements and Bluetooth SIG "
        "qualification remain NOT VERIFIED (NO_USB_SERIAL). Edge-bed patients (P101, P105, P106, P110) remain physically "
        "harvest-limited under sustained combined worst-case obstruction with 2 compliant <= 4 W EIRP chargers."
    )
    doc.add_paragraph(
        "Reproduction:\n  scripts/mahdrl doctor\n  scripts/mahdrl compare\n  scripts/mahdrl test\n  scripts/mahdrl plot\n  scripts/mahdrl report"
    )
    doc.save(str(DOCX_OUT))
    print(f"Saved unified professor report: {DOCX_OUT} ({DOCX_OUT.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
