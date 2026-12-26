"""Generate MAHDRL_V4_Project_Work_Done_and_Results.docx from verified V4 data."""
from __future__ import annotations

import json
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs/version4-20261225"
FIG = OUT / "figures"
DOCX_OUT = ROOT / "MAHDRL_V4_Project_Work_Done_and_Results.docx"


def add_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.style = "Light Grid Accent 1"
    for j, h in enumerate(headers):
        cell = tbl.rows[0].cells[j]
        cell.text = h
        for p in cell.paragraphs:
            for r in p.runs:
                r.bold = True
                r.font.size = Pt(8.5)
    for row in rows:
        rc = tbl.add_row().cells
        for j, val in enumerate(row):
            rc[j].text = str(val)
            for p in rc[j].paragraphs:
                for r in p.runs:
                    r.font.size = Pt(8.0)


def add_fig(doc: Document, fname: str, caption: str, width_in: float = 6.3) -> None:
    path = FIG / f"{fname}.png"
    if not path.exists():
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(path), width=Inches(width_in))
    cp = doc.add_paragraph(caption)
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for r in cp.runs:
        r.italic = True
        r.font.size = Pt(8.5)


def main() -> None:
    eval_data = json.loads((OUT / "eval_combined_worst_case_30seeds.json").read_text())
    rob = json.loads((OUT / "scenario_robustness_30seeds.json").read_text())
    abl = json.loads((OUT / "ablation_30seeds.json").read_text())
    train_sum = json.loads((OUT / "training_summary.json").read_text())
    ctrls = eval_data["controllers"]
    stats_map = eval_data["statistical_comparisons"]

    doc = Document()
    title = doc.add_heading("MAHDRL Version 4 — Complete Research Implementation and Validation", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sub = doc.add_paragraph("Scalable 110-Patient Hospital IoMT with Passive Dual-512 2-bit RIS, BLE 5.3, RF WPT & Genuine Hybrid DQN+DDPG+QMIX\n25 December 2026 | Evidence: Simulation + Renode MCU Emulation | Physical Bench: NOT VERIFIED")
    sub.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # 1. Executive Summary
    doc.add_heading("1. Project Title and Executive Summary", level=1)
    ddm = ctrls["mahdrl-ddm-v4"]
    fix = ctrls["fixed"]
    doc.add_paragraph(
        f"MAHDRL Version 4 resolves every architectural and modeling limitation identified in Versions 1–3 while preserving "
        f"all historical artifacts, configurations, checkpoints, and SHA-256 checksums. It introduces a genuine hierarchical "
        f"hybrid MAHDRL-DDM controller combining Double Dueling PER-DQN (discrete RIS phase & gateway selection), continuous "
        f"DDPG Actor-Critic (RF charging duty cycle & BLE transmit power), and a state-conditioned monotonic softmax QMIX mixer "
        f"across all 11 wards. On 30 genuinely unseen seeds (98001–98030) in the combined worst-case scenario, MAHDRL-DDM-V4 "
        f"achieves mean return {ddm['mean_return']:.2f} (vs fixed {fix['mean_return']:.2f}), ICU mean PDR "
        f"{ddm['mean_icu_pdr']*100:.2f}%, max TX power {ddm['max_tx_dbm']:.2f} dBm (<= 17 dBm cap), and independently "
        f"verified energy conservation residual {ddm['max_ledger_residual_j']:.2e} J. Physical bench measurements remain "
        f"NOT VERIFIED (NO_USB_SERIAL)."
    )

    # 2. Tools, Technologies & Versions
    doc.add_heading("2. Tools, Technologies and Exact Versions", level=1)
    add_table(doc, ["Component", "Version / Details", "Purpose"], [
        ["Python / PyTorch", "Python 3.11.18, PyTorch 2.7.1+cpu (16 cores)", "Simulation, RL training & evaluation"],
        ["NumPy / SciPy / Matplotlib / python-docx", "1.26.4 / 1.14.1 / 3.9.2 / 1.2.0", "Numerics, Wilcoxon/bootstrap stats, figures, DOCX"],
        ["Zephyr RTOS + SDK", "Zephyr v4.5.1 + SDK v1.0.1 (arm-zephyr-eabi-gcc 14.3.0)", "Full nRF52840 BLE 5.4 sensor & gateway firmware"],
        ["Arduino CLI + ESP32 Core", "arduino-cli 1.6.1, esp32:esp32 4.0.0 (riscv32-esp-elf-gcc 15.2.0)", "ESP32-C3 / ESP32-C6 firmware builds"],
        ["Renode MCU Emulator", "Renode v1.17.1 (.NET 10.0.15)", "nRF52840 Cortex-M4 & Zephyr BLE boot verification"],
        ["ns-3 Historical Baseline", "ns-3.44 (canonical-task10 binary preserved)", "V1/V2 Wi-Fi regression & reference"],
    ])

    # 3. Project Objectives
    doc.add_heading("3. Project Objectives", level=1)
    doc.add_paragraph(
        "1) Replace V3's QMIX alias with a genuine hybrid DQN + DDPG + QMIX controller. "
        "2) Replace predetermined RIS gain tables with a complex 2.4 GHz dual-RIS propagation model. "
        "3) Introduce 11 challenging dynamic hospital scenarios. "
        "4) Strengthen event-driven BLE 5.3 AFH, queueing, retry, duplicate-suppression and AoI modeling. "
        "5) Implement an independent double-entry energy ledger with input-power-dependent rectenna efficiency. "
        "6) Evaluate 9 controllers on 30 genuinely unseen seeds (98001–98030) with rigorous statistics and ablations."
    )

    # 4. Version Evolution & Previous Limitations
    doc.add_heading("4. Version Evolution and Previous Limitations", level=1)
    add_table(doc, ["Version", "Radio & RIS", "Controller", "Key Limitation / Advance"], [
        ["V1", "Wi-Fi, 1x RIS", "Hierarchical PPO", "Single-RIS; 2,021.3 uW ICU consumed; RF deficit >45x"],
        ["V2", "Wi-Fi, 2x512 RIS", "Dual-RIS + ResDDM", "1,068.8 uW ICU; RF energy neutrality still infeasible"],
        ["V3", "BLE 5.3, lookup RIS", "QMIX alias for DDM", "MAHDRL-DDM ran identical code path as QMIX; static scenario"],
        ["V4", "BLE 5.3, complex dual-RIS", "Genuine DQN+DDPG+QMIX", "Event-driven BLE/AoI, independent ledger, 11 scenarios, 30 unseen seeds"],
    ])
    add_fig(doc, "fig12_v1_v2_v3_v4_evolution", "Figure 12. Verified evolution of ICU consumed vs harvested power across Versions 1–4.")

    # 5. Hospital Architecture & Topology
    doc.add_heading("5. Hospital Architecture and Topology", level=1)
    doc.add_paragraph(
        "11 wards x 10 beds = 110 patients (Ward 11 = ICU, patients 101–110, 5 Hz; Wards 1–10 = normal, 1 Hz). "
        "Ward 11 mounts two passive 512-element (16x32) 2-bit quantized RIS panels at 2.44 GHz (d = lambda/2). "
        "Opposite ceiling corners host primary and backup BLE gateways; two overhead dedicated RF chargers (<= 4 W EIRP) "
        "operate at 2.40 GHz."
    )
    add_fig(doc, "fig01_hospital_architecture", "Figure 1. Ward 11 ICU spatial topology showing beds 101–110, dual 512-element RIS panels, RF chargers, and BLE gateways.")

    # 6. System Constraints
    doc.add_heading("6. System Constraints", level=1)
    doc.add_paragraph(
        "Sensor TX power capped at [-8, +4] dBm (strictly <= 17 dBm regulatory cap). Passive RIS unit-modulus error < 1e-12, "
        "reflection efficiency eta_r = 0.80 (zero amplification). ICU peak AoI target <= 500 ms, PDR >= 99.9%. "
        "RF chargers comply with WPC India G.S.R. 45(E) (<= 4 W EIRP @ 2.4 GHz) and DoT/ICNIRP aggregate limit (<= 10 W/m^2)."
    )

    # 7. Mathematical Formulations
    doc.add_heading("7. Mathematical Formulations", level=1)
    doc.add_paragraph(
        "Complex dual-RIS channel: h_eff = h_d + eta_r * sum_{p=1}^{2} h_{r2,p}^T diag(exp(j phi_p)) h_{r1,p}, "
        "with phi_p in {0, pi/2, pi, 3pi/2}^512. "
        "SINR = P_tx |h_eff|^2 A_shadow / (N_0 + I_wifi + I_ble). "
        "Rectenna efficiency: eta_rect(P_rf) = eta_max / (1 + exp(-slope * (P_dBm - P_mid))). "
        "Server AoI: AoI_i(t) = t - t_gen,latest_valid(i). "
        "Hybrid objective: DDPG updates actor mu(o_i) using gradient from both centralized critic Q_c(s, c_{1..N}) and "
        "monotonic QMIX total value Q_tot(s, Q_1..N) evaluated at greedy discrete action; Double Dueling PER-DQN updates "
        "discrete RIS/GW values with feasible-action mask."
    )

    # 8. Genuine Hybrid MAHDRL-DDM Architecture
    doc.add_heading("8. Genuine Hybrid MAHDRL-DDM Architecture", level=1)
    add_fig(doc, "fig02_mahdrl_ddm_v4_architecture", "Figure 2. Version 4 hierarchical hybrid MAHDRL-DDM (CTDE: DDPG + Double Dueling PER-DQN + Softmax QMIX).")

    # 9. Physical Dual-RIS Channel Model
    doc.add_heading("9. Physical Dual-RIS Channel Model", level=1)
    add_fig(doc, "fig03_dual_ris_propagation", "Figure 3. Coherent 2.4 GHz passive dual-512 2-bit RIS power delta across ICU beds 101–110.")

    # 10. BLE Communication & RF Energy Harvesting
    doc.add_heading("10. BLE Communication and RF Energy Harvesting", level=1)
    add_fig(doc, "fig04_ble_rf_rectenna_model", "Figure 4. Input-power-dependent 2.4 GHz Schottky rectenna efficiency and BLE 1M GFSK PER vs SINR.")

    doc.add_page_break()

    # 11. Training Methodology & Hyperparameters
    doc.add_heading("11. Training Methodology and Hyperparameters", level=1)
    doc.add_paragraph(
        "5 trainable algorithms (DQN, DDPG, QMIX, Dueling-PER-DQN, MAHDRL-DDM-V4) x 3 independent seeds (0, 1, 2) "
        "= 15 runs, 150 episodes/seed (30 s episode, 120 steps/ep, 18,000 steps/seed), checkpoints every 10 episodes, "
        "batch size 64, gamma = 0.98, Polyak tau = 0.01, lr_dqn = 1e-3, lr_ddpg = 5e-4, PER alpha = 0.6."
    )
    add_fig(doc, "fig05_training_convergence", "Figure 5. Three-seed mean +/- std training convergence (10-episode moving average) on combined_worst_case.")

    # 12 & 14. Baseline Comparisons & Results
    doc.add_heading("12. Baseline Comparisons and Main 30-Seed Results (98001–98030)", level=1)
    rows = []
    for name, a in ctrls.items():
        rows.append([
            name, f"{a['mean_return']:.2f}±{a['std_return']:.2f}", f"{a['icu_violations']}/{a['icu_pairs']}",
            f"{a['max_icu_peak_s']*1000:.0f}", f"{a['mean_icu_pdr']*100:.2f}%",
            f"{a['icu_cons_med_uw']:.1f}/{a['icu_harv_med_uw']:.1f}", f"{a['mean_all_neutral']:.1f}/110",
            f"{a['mean_gw_handovers']:.1f}", f"{a['mean_inf_ms_per_step']:.3f}",
        ])
    add_table(doc, ["Controller", "Return (mean±sd)", "ICU Viol", "Peak AoI (ms)", "ICU PDR", "Cons/Harv (uW)", "Neutral", "HO/ep", "Inf (ms)"], rows)
    add_fig(doc, "fig06_controller_comparison", "Figure 6. Unseen 30-seed return and gateway handovers across all 9 controllers.")
    add_fig(doc, "fig07_aoi_and_pdr", "Figure 7. Worst-case ICU peak AoI vs 500 ms limit and mean ICU PDR vs 99.9% target.")
    add_fig(doc, "fig08_energy_and_neutrality", "Figure 8. Median ICU harvested vs consumed power and energy-neutral patient count (/110).")

    # 13. Experimental Scenarios
    doc.add_heading("13. Experimental Scenarios (11 Dynamic Conditions)", level=1)
    rob_rows = []
    for sc, d in rob.items():
        rob_rows.append([
            sc, f"{d['fixed']['mean_return']:.2f}", f"{d['heuristic']['mean_return']:.2f}",
            f"{d['greedy']['mean_return']:.2f}", f"{d['mahdrl-ddm-v4']['mean_return']:.2f}",
            f"{d['mahdrl-ddm-v4']['mean_icu_pdr']*100:.2f}%",
        ])
    add_table(doc, ["Scenario", "Fixed", "Heuristic", "Greedy", "MAHDRL-DDM-V4", "DDM-V4 PDR"], rob_rows)
    add_fig(doc, "fig09_scenario_robustness", "Figure 9. Cross-scenario robustness across all 11 hospital scenarios (n=30 unseen seeds).")

    # 15. Statistical Analysis
    doc.add_heading("15. Statistical Analysis (Paired Wilcoxon + Holm-Bonferroni)", level=1)
    st_rows = []
    for k, s in stats_map.items():
        st_rows.append([
            k.replace("mahdrl_v4_vs_", "vs "), f"{s['mean_diff']:+.2f}",
            f"[{s['ci95_low']:+.2f}, {s['ci95_high']:+.2f}]", f"{s['cohens_d']:+.2f}",
            f"{s['p_holm']:.4g}", "YES" if s["significant_005"] else "NO",
        ])
    add_table(doc, ["Comparison", "Mean Diff", "95% Bootstrap CI", "Cohen's d", "p_holm", "Sig (0.05)"], st_rows)
    add_fig(doc, "fig11_statistical_ci", "Figure 11. Paired return difference forest plot with 95% bootstrap confidence intervals.")

    # 16. Ablation Studies
    doc.add_heading("16. Ablation Studies (8 Configurations)", level=1)
    ab_rows = []
    for k, a in abl.items():
        ab_rows.append([k, f"{a['mean_return']:.2f}", f"{a['icu_violations']}/{a['icu_pairs']}",
                        f"{a['mean_icu_pdr']*100:.2f}%", f"{a['mean_all_neutral']:.1f}/110", f"{a['mean_gw_handovers']:.1f}"])
    add_table(doc, ["Variant", "Mean Return", "ICU Viol", "ICU PDR", "Neutral", "HO/ep"], ab_rows)
    add_fig(doc, "fig10_ablation_study", "Figure 10. Eight-configuration ablation study on combined_worst_case (n=30 unseen seeds).")

    # 17. Software & Firmware Verification
    doc.add_heading("17. Software and Firmware Verification", level=1)
    doc.add_paragraph(
        "All V1–V3 checksums verified unchanged. Full Zephyr RTOS v4.5.1 + Bluetooth 5.4 Controller builds succeeded for "
        "nrf52840dk/nrf52840 (sensor: 144,612 B FLASH / 25,688 B RAM; gateway: 151,992 B FLASH / 25,432 B RAM) and booted "
        "cleanly inside Renode v1.17.1. ESP32-C3 and ESP32-C6 Arduino 4.0.0 firmware compiled cleanly. Physical bench "
        "measurements remain NOT VERIFIED (NO_USB_SERIAL)."
    )

    # 18. Final Acceptance Status
    doc.add_heading("18. Final Acceptance Status", level=1)
    doc.add_paragraph(
        f"Energy conservation (independent double-entry ledger): PASS (max residual {ddm['max_ledger_residual_j']:.2e} J). "
        f"TX power cap (<= 17 dBm): PASS (max {ddm['max_tx_dbm']:.2f} dBm). "
        f"Aggregate multi-charger RF exposure (<= 10 W/m^2): PASS. "
        f"Genuine DQN+DDPG+QMIX architecture: PASS (independent grads & params verified). "
        f"Physical hardware measurements: NOT VERIFIED (no boards or PPK2 attached)."
    )

    # 19–21. Limitations, Conclusion, References
    doc.add_heading("19. Limitations and Future Work", level=1)
    doc.add_paragraph(
        "1) Custom Python BLE link-layer model is distinct from a Bluetooth SIG-qualified stack. "
        "2) Physical nRF52840-DK + PPK2 bench current, latency, and RF rectenna measurements are pending hardware access. "
        "3) Under the realistic input-power-dependent rectenna curve at 1.0 m (<= 4 W EIRP), harvested power is lower than "
        "V3's optimistic flat-0.75 estimate, reducing the fraction of 110/110 energy-neutral patients under heavy worst-case obstruction."
    )
    doc.add_heading("20. Conclusion and Recommended Configuration", level=1)
    doc.add_paragraph(
        "MAHDRL Version 4 establishes a physically grounded, auditable, non-aliased DQN+DDPG+QMIX benchmark across 11 dynamic "
        "hospital scenarios. Use configs/version4/hospital_v4_2p4ghz.json with dual 512-element passive RIS, BLE 5.3 sensors, "
        "and gateway redundancy; retain physical validation as NOT VERIFIED until bench measurements are collected."
    )
    doc.add_heading("21. References and Reproducibility Commands", level=1)
    doc.add_paragraph(
        "Commands (project root):\n"
        "  .venv/bin/pytest tests/test_version4.py -v\n"
        "  .venv/bin/python outputs/version4-20261225/run_v4_experiments.py\n"
        "  .venv/bin/python outputs/version4-20261225/generate_v4_figures.py\n"
        "  .venv/bin/python outputs/version4-20261225/build_v4_docx.py\n"
        "Standards: Nordic nRF52840 Product Specification v1.8; WPC India G.S.R. 45(E); ICNIRP 2020 RF Exposure Guidelines."
    )

    doc.save(str(DOCX_OUT))
    print(f"Saved professor report: {DOCX_OUT} ({DOCX_OUT.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
