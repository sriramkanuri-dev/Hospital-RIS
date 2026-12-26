# MAHDRL IEEE Manuscript Evidence Index (for Claude)

All paths are relative to `/home/sriramkanuri/Documents/omarchy/CNNP/PROJECT`.

## Publication Figures (`outputs/v2-publication-figures-20261224/`, each in `.png` 300 DPI, `.svg`, `.pdf`, `.csv`)
1. `fig1_training_rewards.*` — V1 & V2 episode rewards + 10-ep moving averages.
2. `fig2_dqn_stability.*` — DQN hard-target vs Polyak `τ=0.005` convergence (`901–903`).
3. `fig3_trained_vs_untrained.*` — Trained vs untrained greedy returns (`901–903`).
4. `fig4_v1_vs_v2_comparison.*` — V1 PPO, V1 DDM, V1+Class 3, V2 `dual256`, V2 `dual512`+post-assoc.
5. `fig5_rf_harvesting_redesign.*` — 4-arm Ward 11 RF harvesting redesign vs `2,021.3 µW` median consumed.
6. `fig6_real_separate_losses.*` — Real logged separate losses (`QMIX` legacy vs softmax, `DDM` critic & actor, `DQN` TD).
7. `fig7_multiseed_reward_variability.*` — 3-seed mean ± std V2 `dual512` training curves.
8. `fig8_esp32c3_energy.*` — Datasheet-based ESP32-C3 3-mode secondary-radio energy (log scale).
9. `fig9_fresh_97322_97324_comparison.*` — Complete 3-seed × 3-eval-seed native ns-3.44 comparison (`97322–97324`).
10. `fig10_transfer_gap_and_coverage_mask.*` — No-Penalty → Penalty (`0.02`) → Joint Dual-RIS Coverage Mask (`-75 dBm`) on `97322–97327`.
11. `fig11_residual_mahdrl_architecture.*` — Safety-constrained Residual MAHDRL-DDM architecture diagram.
12. `fig12_residual_ablation_97328_97330.*` — Complete A–H ablation comparison on fresh unseen `97328–97330`.
13. `fig13_final30_preregistered_97331_97360.*` — Pre-registered **270-episode, 30-seed (`97331–97360`)** comparison & violation rates.
14. `fig14_rf_energy_redesign_and_alternatives.*` — Complete A–I RF charging redesign & alternative energy study (110 patients).
15. `fig15_v3_training_curves.*` — Version 3 (`2.4 GHz` BLE 5.3 + RF WPT) 3-seed training curves (`DQN`, `QMIX`, `DDPG`, `MAHDRL-DDM`).
16. `fig16_v2_vs_v3_energy_neutrality.*` — Version 2 Wi-Fi vs Version 3 ULP BLE 5.3 / 802.15.4 / Hybrid energy neutrality comparison.
- Reconciled `fig7_multiseed_reward_variability_reconciled.*` — Strictly 150 unique episodes (`0..149`) for all 3-seed V2 training curves + `v2-ddm-pen`.

## Primary Data Tables & JSON Evidence
- Audit & CSV: `MAHDRL_FINAL_ACCEPTANCE_AUDIT.md`, `MAHDRL_FINAL_STATUS.csv`, `VERSION_1_VS_VERSION_2_COMPARISON.csv`.
- Handover: `VERSION_2_FINAL_RESEARCH_HANDOVER.md`, `VERSION_2_ARCHITECTURE.md`, `VERSION_2_IMPLEMENTATION_REPORT.md`, `VERSION_2_VALIDATION_REPORT.md`, `VERSION_2_TRAINING_REPORT.md`.
- Pre-registered 30-seed evaluation (`97331–97360`, 270 episodes, `H1–H4` Holm-Bonferroni): `outputs/v2-final30-20261225/{preregistered_protocol,final30_statistics}.json`.
- Adaptive coverage & Double Dueling PER DQN: `wardrl/hospital/{adaptive_coverage,dueling_dqn}.py`, `tests/test_{adaptive_coverage,dueling_dqn}.py`, `outputs/v2-adaptive-20261225/`.
- Safety-constrained Residual MAHDRL-DDM & A–H ablations (`97328–97330`): `outputs/v2-residual-20261225/ablation-stats-97328-97330.json`, `wardrl/hospital/residual_mahdrl.py`.
- Regression logs: `outputs/v2-final30-20261225/{python-tests,ns3-tests,cpp-dual-sta}.log` (**285/285 Python, 177/177 ns-3, 8/8 C++**).
- Hardware verification & Zephyr BLE (`PHYSICAL_HARDWARE_VERIFICATION/`): `FINAL_HARDWARE_VERIFICATION_REPORT.md`, `BUILD_SHA256SUMS` (`10/10 OK`), `SHA256SUMS` (`7/7 OK`), full Zephyr `v4.5.1` BLE sensor/gateway builds (`builds/zephyr_{sensor,gateway}/zephyr/zephyr.elf`), Renode `v1.17.1` traces (`emulation/nrf52840/{uart0_trace,zephyr_sensor_uart,zephyr_gateway_uart,timer0_diag_uart}.txt`), `bench/bench_validate.py`. Physical bench measurements remain **`NOT VERIFIED` (`NO_USB_SERIAL`)**.
- Unified Final MAHDRL (Round 1 preserved, `outputs/mahdrl-round1-20261225/`, 2-charger): `eval_combined_worst_case_99101_99130.json` (`n=30` seeds), `scenario_robustness_99101_99130.json`, `ablation_99101_99130.json`, `figures/fig01–fig09.*`, `SHA256SUMS`.
- **Unified Final MAHDRL (Round 2 preserved, `outputs/mahdrl-round2-20261225/`, 5-charger ICNIRP-compliant layout `configs/version4/hospital_v4_5charger.json`):** `eval_combined_worst_case_99201_99230.json`, `scenario_robustness_99201_99230.json`, `ablation_99201_99230.json`, `figures/` (`7` publication figures in PNG/SVG/PDF/CSV), `MAHDRL_Project_Work_Done_and_Results.docx` (`883.0 KB`), `SHA256SUMS` (`7/7 OK`).
- **Final Targeted Correction (preserved, `outputs/mahdrl-final-corr-20261225/`, strictly unseen `99301–99330`):** `eval_combined_worst_case_99301_99330.json`, `scenario_robustness_99301_99330.json`, `SHA256SUMS` (`6/6 OK`).
- **Strict Final Gate (preserved, `outputs/mahdrl-final-gate-20261225/`, `99401–99430`):** `eval_combined_worst_case_99401_99430.json`, `scenario_robustness_99401_99430.json`, `SHA256SUMS` (`8/8 OK`).
- **Final Constrained Hybrid (preserved, `outputs/mahdrl-constrained-final-20261225/`, 15 fair retraining runs + `99501–99530`):** `eval_combined_worst_case_99501_99530.json` (`1/900` viol, `99.58%` PDR, `106.9/110` neut), `ablation_99501_99530.json` (10 ablations), `ROOT_CAUSE_REPORT.md`, `SHA256SUMS` (`11/11 OK`).
- **Final Precision Validation (frozen, `outputs/mahdrl-precision-final-20261225/`, strictly unseen `99601–99630`):** `eval_combined_worst_case_99601_99630.json` (`mahdrl-ddm-v4` **#1 BEST `-87.05`**, **`p_holm ≤ 7.91e-5` vs ALL 8 baselines**, **#1 PDR `99.56%`**, **#1 HO `14.38/ep`**), `scenario_robustness_99601_99630.json`, `SHA256SUMS` (`10/10 OK`).
- **Complete System Engineering Audit (historical 4 Hz, `outputs/mahdrl-system-audit-20261225/`, `99701–99730`):** `eval_combined_worst_case_99701_99730.json` (`#1 BEST -86.89`), `figures/fig_ward11_topology_and_rf.*`, `MAHDRL_COMPLETE_SYSTEM_VERIFICATION.md`, `MAHDRL_{COMPONENT_INVENTORY,WARD_VERIFICATION,PATIENT_VERIFICATION}.csv`, `SHA256SUMS` (`13/13 OK`).
- **Exact-5-Hz Validation (preserved, `outputs/mahdrl-5hz-final-20261225/`, 15 fair retraining runs + `99801–99830`):** `eval_combined_worst_case_99801_99830.json`, `ablation_99801_99830.json` (`without_energy_projection`: `106.1 → 0.0/110`), `SHA256SUMS` (`10/10 OK`).
- **Issue 04 Final — Reward, Hysteresis & `110/110` Sustained Neutrality (preserved, `outputs/mahdrl-issue04-final-20261225/`, `100601–100630`):** `ISSUE04_FINAL_VALIDATION_100601.json` (`300 s`: `110.00/110`, `min=110`, `neg=0/9,900`, `1/900` viol, `99.922%` PDR; `30 s`: `ret=-79.751`, `0/900` viol, `99.907%` PDR, `ho=12.1`, `ris=4.4`), `SHA256SUMS` (`13/13 OK`).
- **Final Precision Correction (preserved, `outputs/mahdrl-final-precision-20261225/`, `100701–100730`):** `FINAL_PRECISION_VALIDATION_100701.json` (`300 s`: `0/900` viol, `99.975%` PDR, `110.00/110`; `30 s`: `ret=-79.671`, `-0.093` vs `dqn`, `0/9,900` viol across `11/11` scenarios), `SHA256SUMS` (`16/16 OK`).
- **Final Acceptance — `16 PASS / 0 PARTIAL / 0 FAIL / 2 NOT VERIFIED` (frozen, `outputs/mahdrl-final-gap0093-20261225/`, strictly unseen `100801–100830`):** `FINAL_VALIDATION_100801.json` (**`30 s`: `#1 BEST -79.441` (`p_holm ≤ 5.97e-6` vs ALL `8/8` baselines, `+0.132` vs `dqn`), `0/900` viol in ALL `11/11` scenarios (`0/9,900`), `99.975%–100.000%` PDR, `110.00/110` in `10/11` scenarios, `11.9` HO, `4.2` RIS**; **`300 s`: `0/900` viol, `99.970%` PDR, `110.00/110`, `min = 110`, `neg = 0/9,900` (`100.00%`), `ret = -783.71`, `unserved = 0.0`, `residual = 2.22e-12 J`, `rf = 0.2018 W/m²` (`49.6×` below ICNIRP)**), `DECOMP_100701.json`, `tests/test_normal_ward_fade_margin.py`, `figures/`, `MAHDRL_Project_Work_Done_and_Results.docx`, `MAHDRL_FINAL_ACCEPTANCE_AUDIT.md`, `MAHDRL_FINAL_STATUS.csv`. Original `task-387` snapshot preserved in `outputs/version4-20261225/original_task387_snapshot/`.
