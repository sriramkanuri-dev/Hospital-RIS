"""Build docs/MAHDRL_Complete_Project_Report.docx (at most 12 pages, mostly figures and tables).

Numbers come from the frozen final JSON, the re-run episodes.csv (aggregates equal to the frozen JSON),
the training logs, models/MODEL_INDEX.csv and the verification records named in the text.
Run:  .venv/bin/python -I delivery/finalization/build_professor_report_docx.py
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from docx_common import Doc  # noqa: E402

FIG = ROOT / "figures"
FINAL = json.loads((ROOT / "outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json").read_text())
VER = json.loads((ROOT / "delivery/finalization/verification_facts.json").read_text())
C30, ST, M3, ROB = FINAL["controllers_30s"], FINAL["statistical_comparisons_30s"], FINAL["mahdrl_300s"], FINAL["robustness_11_scenarios_30s"]
M = C30["mahdrl-ddm-v4"]
NAME = {"mahdrl-ddm-v4": "MAHDRL-DDM", "dqn": "DQN", "fixed": "Fixed rule", "heuristic": "Heuristic", "qmix": "QMIX", "ddpg": "DDPG",
        "dueling-per-dqn": "Dueling-PER-DQN", "greedy": "Greedy", "random": "Random"}

D = Doc(body_size=11, margins=0.75)
S = 9  # caption size

# ================================================================ page 1: overview
t = D.d.add_paragraph(style="Title"); t.add_run("MAHDRL: Multi-Agent Hybrid Deep Reinforcement Learning for RIS-Assisted Energy-Efficient Hospital Monitoring")
D.p("Complete project report  ·  26 December 2026  ·  [AUTHORS]  ·  simulation and firmware-emulation study", size=9.5, color=D.d.styles["Normal"].font.color.rgb, after=6)
D.h("1. Project overview", 1)
D.p("Keep a hospital's wireless patient sensors fresh, reliable and battery-neutral with a learned controller, under staff movement, "
    "interference, gateway failure and charger obstruction.", bold_prefix="Research objective. ")
D.p("110 wearable BLE sensors in 11 wards send vital signs to ceiling gateways. ICU readings must reach the server within 0.5 s "
    "(Age of Information, AoI), and the sensors live on RF-harvested energy. Fixed rules either waste energy (always charge, "
    "always transmit at full power) or lose freshness when links fade.", bold_prefix="Problem. ")
D.p("One agent per ward chooses, every 0.25 s, the RIS phase code and gateway (discrete, DQN) and the charger duty cycle and "
    "sensor TX power (continuous, DDPG). A QMIX mixer and Lagrange multipliers couple the 11 agents during training. "
    "Deterministic safeguards keep energy-balance and ICU link margins at run time.", bold_prefix="Proposed solution. ")
D.h("Main contributions", 2)
D.bullets([
    ("Hospital model: ", "11 wards, 110 patients (10 ICU at 5 Hz, 100 normal at 1 Hz), 23 BLE gateways, 55 RF chargers, two passive 512-element RIS panels, per-patient energy ledger."),
    ("Hybrid controller: ", "masked Double Dueling DQN + DDPG actor-critic + QMIX softmax mixer, trained with centralised training and decentralised execution."),
    ("Evaluation: ", "9 controllers, 30 unseen seeds, 11 scenarios, 30 s and 300 s horizons, paired Holm-corrected tests; per-episode re-run equal to the frozen results."),
    ("Engineering: ", "one canonical package (wardrl/mahdrl), CLI, local website, firmware builds with Renode emulation, regression tests."),
])
D.table("Final achievements (combined worst case, seeds 100801-100830, simulation).", ["Measure", "MAHDRL-DDM", "Note"], [
    ["Rank by mean return (9 controllers)", "1st, -79.441", f"+0.132 over DQN (p_Holm = {ST['mahdrl_vs_dqn']['p_holm']:.2e}); all 8 differences significant"],
    ["ICU AoI violations (peak > 0.5 s)", "0/900 at 30 s; 0/900 at 300 s", "all 9 controllers also have 0 at 30 s"],
    ["ICU packet delivery ratio", "99.975% (30 s); 99.970% (300 s)", "target >= 99.9%"],
    ["Energy-neutral patients", "108.42/110 (30 s); 110/110 (300 s)", "30 s strict target not met; physical bound 108.83/110"],
    ["Unserved energy; ledger residual", "0.0 J; <= 2.22e-12 J", "energy causality enforced"],
    ["Gateway handovers / RIS switches per 30 s", "11.94 / 4.24", "fixed rule 22.00 / 22.00"],
    ["Max modelled RF exposure", "0.2018 W/m2", "ICNIRP public limit 10 W/m2 (model, not measured)"],
], [2.3, 2.1, 2.7], size=8.5, caption_size=S)

# ================================================================ page 2: tools
D.h("2. Tools and technologies", 1).paragraph_format.page_break_before = True
rows = [
    ["CachyOS Linux (Arch-based)", "kernel 7.3.9-1-cachyos", "Development and test OS", "All work", "Only OS tested"],
    ["Python", "3.11.18", "Simulator, controllers, training, evaluation", "wardrl/, scripts/mahdrl", "345/345 tests pass"],
    ["PyTorch (CPU)", "2.7.1+cpu", "DQN, DDPG, QMIX and hybrid networks", "wardrl/version4/mahdrl_ddm_v4.py", "22/22 checkpoints load"],
    ["NumPy / SciPy / pandas", "1.26.4 / 1.14.1 / 2.2.3", "Channel, BLE, energy models; Wilcoxon tests", "wardrl/version4, wardrl/mahdrl/statistics.py", "Final statistics reproduced"],
    ["Gymnasium", "1.0.0", "Multi-agent environment interface", "env_v4.HospitalV4Env", "Regression tests"],
    ["Matplotlib", "3.9.2", "Research figures", "figures/, make_figures.py", "All figures inspected"],
    ["pytest", "8.3.3", "Regression testing", "tests/ (345 tests)", "Full suite run"],
    ["FastAPI / Uvicorn / HTML-CSS-JS", "0.166.0 / 0.56.0 / -", "Local website and floor-plan animation", "wardrl/mahdrl/web_api.py, web/", "4 web tests; pages and API return 200"],
    ["ns-3", "3.44 (patched)", "Packet-level simulation; BLE cross-check", "NS-3 Simulation/", "Historical build checksums 17/17"],
    ["C++ (C++17 / C++20)", "g++ 16.2.1", "Standalone BLE model (C++17); ns-3 programs (C++20)", "ble_ll_v3.cpp; NS-3 Simulation/src", "Three-way cross-check"],
    ["CMake / Ninja", "3.31.6 / 1.11.1 (1.13.2 system)", "ns-3 and Zephyr builds", "build scripts", "Builds succeed"],
    ["Zephyr RTOS + SDK", "4.5.1 + SDK 1.0.1 (gcc 14.3.0)", "nRF52840 BLE sensor and gateway firmware", "PHYSICAL_HARDWARE_VERIFICATION/zephyr_apps", "Builds; boots in Renode"],
    ["Renode", "1.17.1", "Virtual nRF52840", "emulation/", "9/9 ELF boots; Zephyr boots"],
    ["Arduino CLI + ESP32 core", "1.6.1 + esp32 4.0.0", "ESP32-C3 / C6 firmware", "hardware/, firmware/", "4 targets build"],
    ["Git", "2.98.0", "Local version control", "repository", "No pushes"],
    ["python-docx / LibreOffice", "1.2.0 / 26.8.3.1", "Word documents and PDF rendering", "delivery/finalization/build_*_docx.py", "Pages rendered and checked"],
    ["Claude Code / Google Antigravity", "2.1.357 / not recorded", "AI assistance for development and documentation", "Whole project", "Results come from project code and data"],
]
D.table("Tools actually used; versions read from the environment (delivery/finalization/TOOLS_AND_VERSIONS.csv). Only CachyOS Linux was tested.",
        ["Tool", "Version", "Purpose", "Implementation", "Verification"], rows, [1.45, 1.35, 1.7, 1.55, 1.05], size=7.8, bold_first=True, caption_size=S)

# ================================================================ page 3: architecture
D.h("3. Hospital architecture", 1).paragraph_format.page_break_before = True
D.figure(FIG / "fig01_hospital_topology.png", "Hospital topology.",
         "(a) The 11 wards and their equipment; (b) the ICU ward drawn from the configured coordinates: 10 beds, 3 gateways on the "
         "ceiling (z = 2.8 m), 5 chargers (z = 1.75 m, 4 W EIRP), and the two RIS panels on the north and south walls.", width=7.0, size=S)
D.table("Configured topology and traffic (configs/mahdrl/hospital.json).", ["Element", "Value"], [
    ["Wards / beds", "11 wards x 10 beds = 110 patients (ward 11 = ICU, patients 101-110)"],
    ["Traffic", "ICU 5 Hz (1,500 packets per 30 s), normal 1 Hz (3,000 per 30 s), 64-byte BLE packets, 1 Mb/s PHY"],
    ["Gateways", "2 per normal ward (primary, backup) + 3 in the ICU (adds an auxiliary gateway) = 23"],
    ["RF charging", "5 chargers per ward = 55; 2.40 GHz, 4 W EIRP each; rectenna max 72%, PMU 90%; duty 0.10-0.90"],
    ["RIS", "2 passive panels (16 x 32 = 512 elements each) in the ICU; 2-bit phases; reflection efficiency 0.80; 5-code codebook"],
    ["Sensor radio", "nRF52840-class BLE, TX -8 to +4 dBm (regulatory cap 17 dBm), 3 retries, 50 ms connection interval"],
    ["Battery", "50 J capacity, starts full, 1 uW leakage; every joule is booked in an independent ledger"],
], [1.4, 5.7], size=8.5, caption_size=S)
D.p("Communication runs at 2.44 GHz BLE, charging at 2.40 GHz from separate chargers. In the ICU, reception diversity takes "
    "the best of the three gateways; when a gateway goes down, the link layer fails over at once without waiting for the agent.")

# ================================================================ page 4: algorithm
D.h("4. MAHDRL algorithm architecture", 1).paragraph_format.page_break_before = True
D.figure(FIG / "fig02_mahdrl_architecture.png", "Hybrid controller.",
         "Green and orange boxes are learned; yellow boxes are fixed rules applied after the networks; violet parts exist only during training.", width=7.0, size=S)
D.h("Essential equations (as implemented)", 2)
eqs = [
    "Received power:  P_rx = P_tx |h_d + η_r Σ_p Σ_n g_pn e^{jθ_pn} h_pn|² · 10^{-(L_sh+L_or+L_blk)/10},   θ_pn ∈ {0, π/2, π, 3π/2}",
    "SINR:  γ = P_rx / (k T B F + I),    BLE PER = 1 − (1 − ½ e^{−γ/2})^{8·64}",
    "AoI at the server:  A_i(t) = t − u_i(t),  u_i = generation time of the newest delivered packet;  ICU violation if max_t A_i > 0.5 s",
    "Harvested energy per step:  E_i = η_PMU · η_rect(P_peak) · P_peak · d_w · Δt,  η_rect = 0.72 / (1 + e^{−0.35 (P_dBm + 8)})",
    "Battery:  B_i ← min(B_i + E_i, 50 J) − (E_tx + E_retry + E_rx + E_idle + E_sleep + E_MCU+AFE + E_leak)",
    "Reward:  r = −(0.5 Ā + 1.5 Ā_ICU + 2 N_viol + 0.8 f_drop + 0.08 N_HO + 0.02 N_RIS + 0.35 mean[(C−H)+/500 µW] + 0.02 p̂_tx)",
    "DQN (double, mixed):  y = r + γ Q_tot^−(s', Q_i^−(o'_i, μ^−(o'_i), argmax_a Q_i(o'_i, μ^−(o'_i), a)))",
    "QMIX:  Q_tot = w₂(s)ᵀ ELU(W₁(s)ᵀ Q + b₁(s)) + b₂(s),  W₁, w₂ = softmax(·) ≥ 0  (monotone in every Q_i)",
    "DDPG actor:  max  0.5 Q_c(s, μ(o)) + 0.5 · 0.1 · Q_tot(s, Q_i(o_i, μ(o_i)));  critic on reward × 0.1;  λ ← clip(λ + 0.02 c̄, 0, 5)",
    "Energy projection:  d_w ≥ min(0.90, C_w / (0.40 · H_w / d_w,prev)),  smoothed with α = 0.85",
]
for e in eqs:
    D.eq(e, size=8.6, after=1)
D.table("Training hyperparameters (wardrl/version4/mahdrl_ddm_v4.py, outputs/mahdrl-5hz-final-20261225/run_5hz_final.py).",
        ["Item", "Value", "Item", "Value"], [
    ["Networks", "MLP 64-64 (ReLU), one-hot agent id", "Discount γ / Polyak τ", "0.98 / 0.01"],
    ["DQN learning rate", "1e-3 (Adam), Huber loss", "DDPG actor / critic lr", "5e-4 / 1e-3"],
    ["Replay buffer", "20,000; PER α = 0.6, β = 0.4", "Batch size", "64, one update per step"],
    ["Exploration", "ε: 1.0 → 0.05 over 40% of steps; Gaussian action noise", "Gradient clip", "10 (all networks)"],
    ["Mixer embedding", "32", "Lagrange lr / max", "0.02 / 5"],
    ["Episodes / step", "150 x 30 s = 18,000 steps, dt = 0.25 s", "Training seeds", "0, 1, 2 (combined worst case)"],
], [1.45, 2.1, 1.45, 2.1], size=8, caption_size=S)
D.p("Learned: RIS code, gateway, duty and TX power proposals. Not learned: masking of failed gateways, the energy-balance duty floor, "
    "ICU TX floor/cap by observed SINR (≥ +4 dBm below 10 dB, ≤ 0 dBm when healthy), the normal-ward fade margin, switching "
    "hysteresis at execution, and link-layer failover in the environment.")

# ================================================================ page 5: training
D.h("5. Model training results", 1).paragraph_format.page_break_before = True
D.figure(FIG / "fig03_training_reward.png", "Training reward.",
         "All learned controllers rise from about -140 to a plateau within ~70 episodes. MAHDRL-DDM has the lowest training reward (-92.7, last 20 episodes), "
         "collected with exploration on; it ranks first only in greedy evaluation (Section 6).", size=S)
D.figure(FIG / "fig04_training_losses.png", "Training losses.",
         "Critic and TD losses fall after exploration ends; the actor loss is -Q. Scales differ by design (Huber on rewards x 0.1 vs. MSE on raw rewards).", size=S)
D.figure(FIG / "fig05_training_stability.png", "Training stability (MAHDRL-DDM).",
         "All gradient norms stay below the clip of 10 (mixer max 5.3). The energy multiplier reaches its cap of 5 by episode 53; the ICU multiplier peaks at 1.4 and ends near 0.8.", size=S)
D.p(f"Each run took {VER['train_min_s']:.0f}-{VER['train_max_s']:.0f} s on the laptop CPU (15 runs); all 22 checkpoints load.", size=9.5)

# ================================================================ page 6: controller comparison
D.h("6. Controller comparison", 1).paragraph_format.page_break_before = True
D.figure(FIG / "fig06_controller_comparison.png", "Nine controllers, 30 s combined worst case.",
         "(a) MAHDRL-DDM has the best mean return (-79.441), ahead of DQN (-79.574); (b) its advantage over every baseline is positive and significant "
         "after Holm correction, but over DQN it is small (+0.132, 0.17%).", size=S)
rows = []
for k in sorted(C30, key=lambda x: -C30[x]["mean_return"]):
    v = C30[k]
    s = ST.get("mahdrl_vs_" + k)
    rows.append([NAME[k], f"{v['mean_return']:.3f} ± {v['std_return']:.3f}", f"{v['icu_violations']}/{v['icu_pairs']}", f"{100 * v['mean_icu_pdr']:.3f}",
                 f"{v['avg_neutral']:.2f} ({v['min_neutral']})", f"{v['mean_gw_handovers']:.2f}", f"{v['mean_ris_switches']:.2f}",
                 "-" if s is None else f"+{s['mean_diff']:.3f} [{s['ci95_low']:.3f}, {s['ci95_high']:.3f}]", "-" if s is None else f"{s['p_holm']:.2e}"])
D.table("Performance of all nine controllers (seeds 100801-100830; learned controllers: 3 training seeds x 30 = 90 episodes, rules: 30).",
        ["Controller", "Return (mean ± sd)", "ICU viol.", "ICU PDR %", "Neutral (min)", "HO", "RIS sw", "MAHDRL - X [95% CI]", "p_Holm"],
        rows, [1.05, 1.0, 0.6, 0.6, 0.75, 0.45, 0.5, 1.35, 0.7], size=7.5, bold_first=True, caption_size=S)
D.p("Paired Wilcoxon signed-rank tests over the 30 evaluation seeds (learned controllers averaged over training seeds first), "
    "Holm-Bonferroni across the 8 comparisons, bootstrap 95% CIs. ICU AoI does not separate the controllers: all have 0 violations.")

# ================================================================ page 7: communication
D.h("7. Communication and patient safety", 1).paragraph_format.page_break_before = True
D.figure(FIG / "fig07_communication_30s.png", "Freshness and reliability, 30 s.",
         "Mean AoI is about 0.93 s for every controller (normal wards send once per second). The worst ICU peak is 0.50 s for all controllers, "
         "exactly at but not above the limit. MAHDRL-DDM loses 0.025% of ICU packets and retransmits 3.6% of BLE transmissions.", size=S)
D.figure(FIG / "fig08_communication_30s_300s.png", "MAHDRL-DDM at 30 s and 300 s.",
         "ICU peak AoI never exceeds 0.5 s at either horizon (0/900 each). ICU PDR is 99.975% at 30 s and 99.970% at 300 s; all-patient PDR stays near 99.4%.", size=S)
D.table("ICU safety summary, MAHDRL-DDM, combined worst case.", ["Horizon", "Episodes", "ICU violations", "ICU PDR", "ICU retransmissions"], [
    ["30 s", "90", "0/900", "99.975%", f"{VER['icu_retx_30s_pct']:.2f}% of ICU transmissions"],
    ["300 s", "90", "0/900", "99.970%", f"{VER['icu_retx_300s_pct']:.2f}% of ICU transmissions"],
], [1.0, 1.0, 1.4, 1.3, 2.4], size=8.5, caption_size=S)

# ================================================================ page 8: RIS and gateways
D.h("8. RIS and gateway performance", 1).paragraph_format.page_break_before = True
D.figure(FIG / "fig09_ris_gateway.png", "Switching and diversity.",
         "(a, b) 11.94 handovers and 4.24 RIS switches per 30 s episode (DQN: 11.00 RIS switches); QMIX has fewer handovers (11.20), the heuristic fewer "
         "RIS switches (1.93). (c) Historical ablation: without gateway redundancy ICU PDR falls from 99.6% to 78.6% and every ICU patient-episode violates.", size=S)
D.figure(FIG / "fig10_sinr_failover_trace.png", "Channel and decisions, seed 100801, 30 s.",
         "(a) Most links sit at 20-45 dB SINR; (b) the worst ICU bed drops below 0 dB in deep fades; (c) the ICU agent moves to the backup gateway at 10.5 s, "
         f"when the primary goes down (10.5-18 s), and keeps RIS code 2. In this episode {VER['trace_failover']} failover events occurred.", size=S)

# ================================================================ page 9: energy
D.h("9. RF energy harvesting", 1).paragraph_format.page_break_before = True
D.figure(FIG / "fig11_energy_harvesting.png", "Energy per patient (MAHDRL-DDM, seed 100801).",
         f"(a) Incident RF {VER['inc_min_uw']:.0f}-{VER['inc_max_uw']:.0f} uW while chargers are on; harvested {VER['harv_min_uw']:.0f}-{VER['harv_max_uw']:.0f} uW after duty, rectenna and PMU, "
         f"against {VER['cons_min_uw']:.0f}-{VER['cons_max_uw']:.0f} uW used ({VER['neutral_trace_30s']}/110 positive in this 30 s episode). "
         "(b) Over 300 s every patient ends positive. (c) Batteries stay within 4 mJ of full.", size=S)
D.figure(FIG / "fig12_energy_neutrality_exposure.png", "Neutrality and exposure.",
         "(a) At 30 s MAHDRL-DDM keeps 108.42 of 110 patients neutral, slightly below DQN and the fixed rule (108.63). (b) Over 300 s all 110 are neutral in every episode "
         "(0 negative of 9,900). (c) Modelled exposure is 0.20 W/m2, about 50x below the ICNIRP public limit.", size=S)

# ================================================================ page 10: robustness and ablation
D.h("10. Robustness and ablation", 1).paragraph_format.page_break_before = True
D.figure(FIG / "fig13_robustness.png", "All 11 scenarios (MAHDRL-DDM, 30 s, 900 patient-episodes each).",
         "No ICU violations in any scenario; ICU PDR 99.975-100%. In the 10 single-disturbance scenarios every patient is energy-neutral; only the combined worst case falls short (108.42).", size=S)
D.figure(FIG / "fig14_ablation.png", "Ablation (historical, training seed 0, seeds 99801-99830).",
         "Gateway redundancy and energy projection matter most (return -534.5 and -88.8 without them); QMIX and the Lagrangian act only in training, "
         "so removing them at inference changes nothing. Run on earlier code (full model then 2/300 ICU violations): indicative only.", size=S)
D.figure(FIG / "fig15_independent_simulation_crosscheck.png", "Three independent BLE implementations (earlier stage C model).",
         "Native ns-3.44, standalone C++17 and Python agree on consumption (232.05 uW) and peak ICU AoI (0.16 s); retransmissions and harvest differ by under 9% and 2%.", width=6.4, size=S)

# ================================================================ page 11: verification
D.h("11. Verification and final results", 1).paragraph_format.page_break_before = True
D.figure(FIG / "fig16_website_playback.jpg", "Local website (127.0.0.1:8510) replaying the frozen MAHDRL-DDM episode.",
         "Ward tiles show live gateway, RIS code and duty per ward; dots are patients coloured by energy and AoI state.", width=3.0, size=S)
D.table("Verification performed (26 December 2026).", ["Check", "Result", "Record"], [
    ["Regression tests (full suite)", VER["tests"], "delivery/finalization/FINAL_REGRESSION_REPORT.txt"],
    ["Numerical equivalence", "1,560 re-run episodes: aggregates equal to the frozen JSON in all 20 groups", "outputs/mahdrl-final-figures-20261226/aggregate_check.json"],
    ["Consolidation equivalence", "350/350 fields bitwise; 2,880 steps, 0 mismatches", "outputs/mahdrl-consolidation-20261225/post/"],
    ["Checkpoints", "22/22 load (15 final, 7 historical PPO)", "models/MODEL_INDEX.csv"],
    ["Final evidence checksums", "16/16 OK", "outputs/mahdrl-final-gap0093-20261225/SHA256SUMS"],
    ["Firmware", "6 targets build; Zephyr sensor and gateway boot in Renode 1.17.1", "PHYSICAL_HARDWARE_VERIFICATION/"],
    ["Website", "/, static assets and 4 API endpoints return 200", "delivery/finalization/PROJECT_ORGANIZATION_REPORT.txt"],
], [1.6, 3.2, 2.3], size=7.8, caption_size=S)
st_rows = list(csv.DictReader(open(ROOT / "MAHDRL_FINAL_STATUS.csv")))
note = {"16": "PASS for 300 s; strict 30 s target not met (108.42/110)", "1": "ablations are historical"}
D.table("Final acceptance scorecard (frozen MAHDRL_FINAL_STATUS.csv: 16 PASS, 0 PARTIAL, 0 FAIL, 2 NOT VERIFIED).",
        ["#", "Requirement", "Achieved", "Status"],
        [[r["id"], r["requirement"], r["sustained_300s_100801"] if r["id"] in ("16",) else r["window_30s_100801"],
          r["status"] + (f" ({note[r['id']]})" if r["id"] in note else "")] for r in st_rows],
        [0.32, 2.6, 2.5, 1.58], size=6.8, caption_size=S, spacer=False)

# ================================================================ page 12: not verified + conclusion
D.h("12. Not verified results and conclusion", 1).paragraph_format.page_break_before = True
D.table("Items that are not verified, and why.", ["Item", "Status", "Why not verified", "Verified instead", "Needed for full verification"], [
    ["Physical bench hardware", "NOT VERIFIED", "No boards, USB serial link or power analyser were available (NO_USB_SERIAL)",
     "6 firmware targets compile; Zephyr sensor and gateway boot in Renode; host C++17 logic emulation (300 trials, 299 received)",
     "nRF52840 / ESP32 boards, PPK2 power measurements, radio range tests"],
    ["Bluetooth SIG qualification", "NOT VERIFIED", "The BLE link layer is a custom simulation model; no qualification was attempted",
     "Model cross-checked in ns-3.44, C++17 and Python (stage C model)", "Qualified stack and formal SIG listing"],
    ["Strict 30 s energy neutrality, combined worst case", "NOT MET", "108.42/110 (min 106; 142 negative of 9,900); even constant maximum charging gives 108.83/110",
     "Sustained 300 s: 110/110, 0 negative of 9,900, 0 J unserved", "More charger power or coverage at the worst beds, or a longer accounting window"],
    ["RF exposure", "MODELLED", "Computed from charger EIRP and distance in the simulator", "Max 0.2018 W/m2 in all scenarios",
     "Field-probe measurement in a real ward"],
    ["Ablations on final code", "NOT VERIFIED", "Ablations ran before later code changes and switch components only at inference",
     "10 historical ablations (Figure 14)", "Retrain each ablated variant on the final code"],
    ["Historical checksum manifests", "STALE (19 of 26)", "Later approved stages changed shared reports and sources those manifests also hashed",
     "Re-verified 26 Dec: 0 raw data files corrupted; 1 stage-local Markdown report rewritten after hashing; 2 snapshot binaries absent",
     "Hash only stage-local files in future manifests"],
], [1.15, 0.85, 1.75, 1.85, 1.5], size=7.5, bold_first=True, caption_size=S)
D.h("Conclusion", 2)
D.p("The final MAHDRL-DDM controller, with its deterministic safeguards, keeps every ICU reading fresh (0 violations in all 11 scenarios and at 300 s), "
    "delivers more than 99.97% of ICU packets, and keeps all 110 patients energy-neutral over 300 s with zero unserved energy. It has the best mean return of "
    "nine controllers, significantly but narrowly ahead of DQN. Much of the safety comes from gateway redundancy, reception diversity and the energy projection, "
    "not from learning alone. The strict 30 s neutrality target is not met in the combined worst case, and physical hardware and Bluetooth qualification remain "
    "to be done. Recommended configuration: configs/mahdrl/hospital.json with the frozen checkpoints in outputs/mahdrl-5hz-final-20261225/trained/.")
D.p("Run:  scripts/mahdrl doctor  ·  scripts/mahdrl compare  ·  scripts/start-mahdrl-web.sh  ·  scripts/run-tests.sh   (install: docs/MAHDRL_TECHNICAL_DOCUMENTATION.md, chapter 5)", size=8.5)
D.page_numbers("MAHDRL complete project report  ·  page ")
out = ROOT / "docs/MAHDRL_Complete_Project_Report.docx"
D.save(out)
print("saved", out)
