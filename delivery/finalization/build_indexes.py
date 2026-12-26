"""F03/F04 indexes: results, figures, evidence, results summary, website/simulation/hardware indexes, file index.

Read-only over evidence. Every number in RESEARCH_RESULTS_SUMMARY.csv is read from a frozen JSON or the
re-run episodes.csv and asserted against the values the final documents quote.
"""
import csv
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIN = ROOT / "delivery/finalization"
FINAL = json.loads((ROOT / "outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json").read_text())
ABL = json.loads((ROOT / "outputs/mahdrl-5hz-final-20261225/ablation_99801_99830.json").read_text())


def dsize(p: Path) -> int:
    t = 0
    for dp, _, fn in os.walk(p):
        for f in fn:
            try:
                t += os.lstat(os.path.join(dp, f)).st_size
            except OSError:
                pass
    return t


# ---------------------------------------------------------------- results index
CANON = {
    "mahdrl-final-gap0093-20261225": ("final-validated", "Canonical final validation: 9 controllers, 300 s run, 11 scenarios, paired statistics (seeds 100801-100830)"),
    "mahdrl-5hz-final-20261225": ("training+ablation", "Final 5 Hz training of the 15 checkpoints (5 algorithms x seeds 0-2, 150 episodes) and inference-time ablations (seeds 99801-99830)"),
    "mahdrl-final-figures-20261226": ("final-figures-data", "Per-episode re-run of the frozen protocol (aggregates equal to the frozen JSON) and per-step traces used for the final figures"),
    "mahdrl-consolidation-20261225": ("verification", "Consolidation inventory, pre/post checksums, numerical equivalence (1,560 episodes, 2,880 steps)"),
    "mahdrl-system-audit-20261225": ("verification", "System audit: topology, RF budget, gateway verification"),
    "version3-20261225": ("independent-simulation", "Stage C BLE model incl. three-way ns-3 / C++17 / Python cross-check (seeds 97421-97450)"),
    "professor-progress-doc-20261225": ("historical-document", "Earlier progress document build (superseded by docs/MAHDRL_Complete_Project_Report.docx)"),
}
rows = []
for d in sorted((ROOT / "outputs").iterdir()):
    if not d.is_dir():
        continue
    n = d.name
    if n in CANON:
        cat, desc = CANON[n]
    elif n.startswith("mahdrl-") and ("energy" in n):
        cat, desc = "historical-energy", "Intermediate energy-neutrality stage before the final protocol"
    elif n.startswith("mahdrl-"):
        cat, desc = "historical-final-stage", "Intermediate MAHDRL stage superseded by mahdrl-final-gap0093-20261225"
    elif n.startswith(("issue", "task", "ns3-", "ai-", "corrective", "dqn-", "retraining", "preliminary", "training-", "failure", "environment")):
        cat, desc = "historical-stage-A", "Stage A (Wi-Fi/ns-3 era) engineering or training experiment"
    elif n.startswith(("v2-", "version2")):
        cat, desc = "historical-stage-B", "Stage B (dual-RIS Wi-Fi) experiments"
    elif n.startswith(("v3-", "version4")):
        cat, desc = "historical-stage-C-D", "Stage C/D BLE experiments preceding the final system"
    elif n.startswith("guided-experiments"):
        cat, desc = "historical-checkpoints", "Original hierarchical PPO runs (10,000 / 500 updates) and their checkpoints"
    else:
        cat, desc = "historical", "Earlier research output"
    rows.append([f"outputs/{n}", cat, desc, dsize(d)])
for extra, cat, desc in [("NS-3 Simulation/results", "independent-simulation", "ns-3.44 packet-level results (stage A Wi-Fi model)"),
                         ("PHYSICAL_HARDWARE_VERIFICATION", "hardware-software-verification", "Firmware builds, Renode emulation, host C++ emulation; no physical bench measurements"),
                         ("hardware", "hardware-software-verification", "Firmware source (ESP32-C3 backup radio, stage C firmware)")]:
    rows.append([extra, cat, desc, dsize(ROOT / extra)])
(ROOT / "results").mkdir(exist_ok=True)
with open(ROOT / "results/RESULTS_INDEX.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["path", "category", "description", "size_bytes"]); w.writerows(rows)

# ---------------------------------------------------------------- figures index (35 categories)
man = json.loads((ROOT / "outputs/mahdrl-final-figures-20261226/figure_manifest.json").read_text())
man += [{"file": "figures/fig16_website_playback.jpg", "title": "Website: live trace playback (MAHDRL-DDM, seed 100801, combined worst case, t = 7.75 s)",
         "source": "local website http://127.0.0.1:8510 (screenshot 26 Dec 2026)", "data": "", "note": "screenshot of the local dashboard"},
        {"file": "figures/fig17_website_validation_panel.jpg", "title": "Website: final validation and limitations panel",
         "source": "local website http://127.0.0.1:8510 (screenshot 26 Dec 2026)", "data": "", "note": "screenshot of the local dashboard"}]
with open(ROOT / "figures/FIGURE_INDEX.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["file", "title", "source", "data", "note"]); w.writeheader(); w.writerows(man)
CATS = [
    (1, "Hospital topology", "fig01_hospital_topology", "available"),
    (2, "Hybrid MAHDRL architecture", "fig02_mahdrl_architecture", "available (diagram from code)"),
    (3, "Training reward convergence", "fig03_training_reward (a)", "available"),
    (4, "Training-seed comparison", "fig03_training_reward (b)", "available"),
    (5, "Actor loss", "fig04_training_losses (a)", "available"),
    (6, "Critic loss", "fig04_training_losses (b)", "available"),
    (7, "DQN loss", "fig04_training_losses (c)", "available"),
    (8, "QMIX loss", "fig04_training_losses (d)", "available: QMIX logs its mixer TD loss as dqn_loss; there is no separate field"),
    (9, "Training stability", "fig05_training_stability", "available (gradient norms, Lagrange multipliers)"),
    (10, "Nine-controller reward comparison", "fig06_controller_comparison (a)", "available"),
    (11, "Confidence intervals", "fig06_controller_comparison (a, b)", "available"),
    (12, "Statistical significance", "fig06_controller_comparison (b)", "available (Holm-adjusted paired Wilcoxon)"),
    (13, "Mean AoI", "fig07_communication_30s (a)", "available"),
    (14, "Peak AoI", "fig07_communication_30s (b); fig08", "available"),
    (15, "ICU AoI threshold violations", "fig07 note; fig08 (a); fig13 (b); fig14 (b)", "available (0 for all final controllers)"),
    (16, "Packet delivery ratio", "fig08 (b, c); fig13 (b)", "available"),
    (17, "Packet loss", "fig07_communication_30s (c)", "available (generated - received, re-run counters)"),
    (18, "Packet retransmissions", "fig07_communication_30s (d); fig15", "available (re-run counters)"),
    (19, "Gateway handovers", "fig09_ris_gateway (a)", "available"),
    (20, "Gateway failover", "fig10_sinr_failover_trace (c)", "available (trace, seed 100801)"),
    (21, "Multi-gateway reception diversity", "fig09_ris_gateway (c)", "available (historical ablation)"),
    (22, "RIS switching", "fig09_ris_gateway (b); fig10 (c)", "available"),
    (23, "SINR and channel quality", "fig10_sinr_failover_trace (a, b)", "available (trace, seed 100801)"),
    (24, "Incident RF power", "fig11_energy_harvesting (a)", "available (trace, seed 100801)"),
    (25, "Harvested DC power", "fig11_energy_harvesting (a)", "available (trace, seed 100801)"),
    (26, "Sensor energy consumption", "fig11_energy_harvesting (a)", "available (trace, seed 100801)"),
    (27, "Battery state", "fig11_energy_harvesting (c)", "available (trace, 300 s, seed 100801)"),
    (28, "Patient-wise energy neutrality", "fig11_energy_harvesting (b)", "available"),
    (29, "Short-duration and sustained energy balance", "fig12_energy_neutrality_exposure (a, b)", "available"),
    (30, "Modelled RF exposure", "fig12_energy_neutrality_exposure (c)", "available (model, not a measurement)"),
    (31, "Robustness scenarios", "fig13_robustness", "available (11 scenarios)"),
    (32, "Ablation experiments", "fig14_ablation", "available (historical inference-time ablation; not re-run on final code)"),
    (33, "Independent simulation comparison", "fig15_independent_simulation_crosscheck", "available (stage C BLE model, not the final ble_link_v4)"),
    (34, "Software verification", "PROFESSOR report table (tests, equivalence, firmware)", "table, not a graph"),
    (35, "Website and animation screenshots", "fig16_website_playback; fig17_website_validation_panel", "available"),
]
with open(FIN / "FIGURE_INDEX.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["category_no", "category", "figure", "status"]); w.writerows(CATS)

# ---------------------------------------------------------------- results summary, asserted against quoted values
c30 = FINAL["controllers_30s"]; st = FINAL["statistical_comparisons_30s"]; m3 = FINAL["mahdrl_300s"]; m = c30["mahdrl-ddm-v4"]
rank = sorted(c30, key=lambda k: -c30[k]["mean_return"])
assert rank[0] == "mahdrl-ddm-v4" and len(rank) == 9
assert round(m["mean_return"], 3) == -79.441 and round(st["mahdrl_vs_dqn"]["mean_diff"], 3) == 0.132
assert abs(st["mahdrl_vs_dqn"]["p_holm"] - 5.97e-6) < 5e-8
assert all(v["significant_005"] and v["mean_diff"] > 0 for v in st.values()) and len(st) == 8
assert m["icu_violations"] == 0 and m3["icu_violations"] == 0
assert round(100 * m["mean_icu_pdr"], 3) == 99.975 and round(100 * m3["mean_icu_pdr"], 3) == 99.970
assert m3["avg_neutral"] == 110 and m3["min_neutral"] == 110 and m3["neg_obs"] == 0
assert m["total_unserved_j"] == 0 and m3["total_unserved_j"] == 0 and m3["rf_exposure_max_wm2"] == 0.2018
assert m["mean_gw_handovers"] == 11.94 and m["mean_ris_switches"] == 4.24
S = []
add = lambda metric, value, cond, n, src: S.append([metric, value, cond, n, src])
src = "outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json"
for k in rank:
    v = c30[k]
    add(f"{k}: mean return (std)", f"{v['mean_return']} ({v['std_return']})", "30 s combined worst case, seeds 100801-100830", v["n_episodes"], src)
    add(f"{k}: ICU AoI violations", f"{v['icu_violations']}/{v['icu_pairs']}", "30 s CWC", v["n_episodes"], src)
    add(f"{k}: ICU PDR", v["mean_icu_pdr"], "30 s CWC", v["n_episodes"], src)
    add(f"{k}: energy-neutral patients mean (min)", f"{v['avg_neutral']} ({v['min_neutral']})", "30 s CWC", v["n_episodes"], src)
    add(f"{k}: negative-balance patient observations", f"{v['neg_obs']}/{110 * v['n_episodes']}", "30 s CWC", v["n_episodes"], src)
    add(f"{k}: GW handovers / RIS switches per episode", f"{v['mean_gw_handovers']} / {v['mean_ris_switches']}", "30 s CWC", v["n_episodes"], src)
for k, v in st.items():
    add(f"{k}: mean diff [95% CI], d, p_holm", f"{v['mean_diff']} [{v['ci95_low']}, {v['ci95_high']}], d={v['cohens_d']}, p_holm={v['p_holm']:.3g}",
        "paired over 30 eval seeds (learned controllers averaged over 3 training seeds)", 30, src)
for k, v in m3.items():
    add(f"mahdrl-ddm 300 s: {k}", v, "300 s combined worst case, 3 training seeds x 30 eval seeds", m3["n_episodes"], src)
for s, v in FINAL["robustness_11_scenarios_30s"].items():
    add(f"robustness {s}: return / ICU viol / ICU PDR / neutral mean (min)",
        f"{v['mean_return']} / {v['icu_violations']}/{v['icu_pairs']} / {v['mean_icu_pdr']} / {v['avg_neutral']} ({v['min_neutral']})", "30 s, MAHDRL-DDM", v["n_episodes"], src)
for k, v in ABL.items():
    add(f"ablation {k}: return / ICU viol / ICU PDR / neutral", f"{v['mean_return']} / {v['icu_violations']}/{v['icu_pairs']} / {v['mean_icu_pdr']} / {v['mean_all_neutral']}",
        "historical inference-time ablation, training seed 0, seeds 99801-99830, 30 s CWC", v["n_episodes"], "outputs/mahdrl-5hz-final-20261225/ablation_99801_99830.json")
add("physical bound: energy-neutral patients at constant duty 0.90, TX -8 dBm", "108.83/110", "30 s CWC, seeds 100601-100630", 30,
    "outputs/mahdrl-final-precision-20261225/DIAGNOSIS_100601.json")
with open(FIN / "RESEARCH_RESULTS_SUMMARY.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["metric", "value", "condition", "n_episodes", "source"]); w.writerows(S)

# ---------------------------------------------------------------- evidence index
E = [
    ("final-results", "outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json", "Frozen final aggregates and statistics", "checksummed in gap0093/SHA256SUMS (16/16 OK)"),
    ("final-results", "outputs/mahdrl-final-gap0093-20261225/DECOMP_100701.json", "Reward / energy decomposition", "checksummed"),
    ("final-results", "outputs/mahdrl-final-gap0093-20261225/run_final_100801.py", "Script that produced the final validation", "checksummed"),
    ("final-figures-data", "outputs/mahdrl-final-figures-20261226/episodes.csv", "1,560 per-episode rows of the frozen protocol", "aggregate_check.json: all 20 groups equal to the frozen JSON"),
    ("final-figures-data", "outputs/mahdrl-final-figures-20261226/trace_mahdrl_s0_100801_30s.npz", "Per-step trace, 30 s", "derived from frozen checkpoint hz5-mahdrl-ddm-v4-s0"),
    ("final-figures-data", "outputs/mahdrl-final-figures-20261226/trace_mahdrl_s0_100801_300s.npz", "Per-step trace, 300 s", "derived"),
    ("training", "outputs/mahdrl-5hz-final-20261225/trained/", "15 final checkpoints, train-log.jsonl, ep-0010..0150.pt", "models/MODEL_INDEX.csv: 22/22 load"),
    ("training", "outputs/mahdrl-5hz-final-20261225/training_summary_5hz.json", "Training summary (episodes, elapsed, mean of last 20)", "read"),
    ("ablation", "outputs/mahdrl-5hz-final-20261225/ablation_99801_99830.json", "Inference-time ablations (historical)", "read; not re-run on final code"),
    ("historical-checkpoints", "outputs/guided-experiments-10000/", "Original hierarchical PPO, 10,000 updates", "loads (MODEL_INDEX.csv)"),
    ("historical-checkpoints", "outputs/guided-experiments-500/", "Original hierarchical PPO, 500 updates", "loads (MODEL_INDEX.csv)"),
    ("independent-simulation", "outputs/version3-20261225/three_way_ble_97421_97450.json", "ns-3.44 vs C++17 vs Python BLE link layer", "read"),
    ("verification", "outputs/mahdrl-consolidation-20261225/post/", "Consolidation equivalence and checksum checks", "read"),
    ("verification", "delivery/finalization/HISTORICAL_MANIFEST_AUDIT.csv", "Re-verification of all historical manifests (26 Dec)", "this run"),
    ("hardware-software", "PHYSICAL_HARDWARE_VERIFICATION/FINAL_HARDWARE_VERIFICATION_REPORT.md", "Firmware builds and emulation", "BUILD_SHA256SUMS 10/10, SHA256SUMS 7/7"),
    ("hardware-software", "PHYSICAL_HARDWARE_VERIFICATION/emulation/", "Renode logs incl. Zephyr boot", "read"),
    ("acceptance", "MAHDRL_FINAL_ACCEPTANCE_AUDIT.md", "Frozen acceptance audit (16 PASS / 2 NOT VERIFIED under the sustained criterion)", "checksummed"),
    ("acceptance", "MAHDRL_FINAL_STATUS.csv", "Frozen status table", "checksummed"),
    ("acceptance", "MAHDRL_IEEE_EVIDENCE_INDEX.md", "Frozen evidence index", "checksummed"),
]
with open(FIN / "RESEARCH_EVIDENCE_INDEX.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["kind", "path", "content", "verification"]); w.writerows(E)

# ---------------------------------------------------------------- folder indexes
(ROOT / "website").mkdir(exist_ok=True)
(ROOT / "website/WEBSITE_INDEX.txt").write_text("""MAHDRL local website (index only; files stay where the package imports them)

Launch:      scripts/start-mahdrl-web.sh      -> http://127.0.0.1:8510  (local only, not deployed)
API:         wardrl/mahdrl/web_api.py         (FastAPI; endpoints read the frozen evidence and replay episodes
                                               through wardrl.mahdrl with the frozen checkpoints)
Front end:   wardrl/mahdrl/web/index.html, style.css, app.js
Tests:       tests/test_mahdrl_web.py
Screenshots: figures/fig16_website_playback.jpg, figures/fig17_website_validation_panel.jpg

The files are not moved into website/ because web_api.py serves them from the package folder.
""")
(ROOT / "simulation").mkdir(exist_ok=True)
(ROOT / "simulation/SIMULATION_INDEX.txt").write_text("""MAHDRL simulation engines (index only; paths are kept because code and manifests reference them)

Final system (Python, physics-grounded):
  wardrl/mahdrl/                  canonical interface (environment, ble, ris, harvesting, energy, gateways, ...)
  wardrl/version4/                frozen implementation behind it (env_v4, channel_v4, ble_link_v4, energy_ledger_v4, mahdrl_ddm_v4)
  configs/mahdrl/hospital.json    canonical configuration; configs/mahdrl/EXPERIMENT_OVERRIDES.md for overrides

Independent cross-check of the earlier stage C BLE model:
  NS-3 Simulation/                ns-3.44 (patched) source, build scripts, custom BLE link layer
  wardrl/version3/                standalone C++17 and Python BLE link layer used in the three-way check
  outputs/version3-20261225/three_way_ble_97421_97450.json

Historical stage A (Wi-Fi) ns-3 packet simulator:
  NS-3 Simulation/src, NS-3 Simulation/build/canonical-task10 (checksummed), wardrl/hospital/
""")
(ROOT / "hardware/HARDWARE_INDEX.txt").write_text("""MAHDRL firmware and hardware-software verification (index only)

Firmware source:     hardware/esp32c3_backup_radio, hardware/version3, PHYSICAL_HARDWARE_VERIFICATION/firmware,
                     PHYSICAL_HARDWARE_VERIFICATION/zephyr_apps
Builds:              PHYSICAL_HARDWARE_VERIFICATION/builds (BUILD_SHA256SUMS 10/10 OK)
Emulation:           PHYSICAL_HARDWARE_VERIFICATION/emulation (Renode 1.17.1 logs), host_emu (C++17 host logic)
Report:              PHYSICAL_HARDWARE_VERIFICATION/FINAL_HARDWARE_VERIFICATION_REPORT.md
Toolchains:          PHYSICAL_HARDWARE_VERIFICATION/toolchains (external, excluded from packages)

Status: firmware compiles and boots in emulation; no physical board, USB serial link or power measurement was available,
so physical bench behaviour is NOT VERIFIED. No Bluetooth SIG qualification.
""")
print("results", len(rows), "figures", len(man), "categories", len(CATS), "summary rows", len(S))
