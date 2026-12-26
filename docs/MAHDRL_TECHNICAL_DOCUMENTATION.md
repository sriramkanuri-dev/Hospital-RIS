# MAHDRL: Multi-Agent Hybrid Deep Reinforcement Learning for RIS-Assisted Energy-Efficient Hospital Monitoring

**Technical documentation (single consolidated reference). 26 December 2026.**

This file replaces the separate Markdown guides and reports that were in `docs/`. Their original
text is preserved, unchanged, in `archive/Historical_Documentation.tar.gz` (index:
`archive/HISTORICAL_DOCUMENTATION_INDEX.csv`, checksums: `archive/HISTORICAL_DOCUMENTATION_SHA256SUMS`).
Chapter 32 maps every original file to its archive path. Three items stay in `docs/` because
scripts read or regenerate them (chapter 32.4).

Every number below comes from simulation, firmware compilation or emulation in this project.
No physical hardware was measured.

> **About this copy.** This is the lightweight distribution of the project. Research graphs are in
> `figures/` as SVG (index: `delivery/FIGURE_INDEX.csv`); PDF copies of the two Word documents, `archive/`,
> `delivery/final-packages/`, build outputs, raw packet traces and most earlier-stage experiment folders are kept
> only in the complete research archive. Paths in this document that do not exist here refer to that archive;
> `delivery/EXPORT_MANIFEST.csv` lists every file that was left out and why.

## Contents

1. [Project overview and research objectives](#1-project-overview-and-research-objectives)
2. [Research contributions](#2-research-contributions)
3. [Complete hospital architecture](#3-complete-hospital-architecture)
4. [Tools, technologies and software versions](#4-tools-technologies-and-software-versions)
5. [Installation and environment setup](#5-installation-and-environment-setup)
6. [Project directory structure](#6-project-directory-structure)
7. [Mathematical and physical models](#7-mathematical-and-physical-models)
8. [BLE communication architecture](#8-ble-communication-architecture)
9. [Gateway management and failover](#9-gateway-management-and-failover)
10. [RIS architecture and channel modeling](#10-ris-architecture-and-channel-modeling)
11. [RF energy harvesting and battery accounting](#11-rf-energy-harvesting-and-battery-accounting)
12. [DQN implementation](#12-dqn-implementation)
13. [DDPG implementation](#13-ddpg-implementation)
14. [QMIX implementation](#14-qmix-implementation)
15. [Genuine hybrid MAHDRL architecture](#15-genuine-hybrid-mahdrl-architecture)
16. [Training methodology and hyperparameters](#16-training-methodology-and-hyperparameters)
17. [Simulation execution](#17-simulation-execution)
18. [Evaluation methodology](#18-evaluation-methodology)
19. [All nine controller comparisons](#19-all-nine-controller-comparisons)
20. [Final research results](#20-final-research-results)
21. [Robustness analysis](#21-robustness-analysis)
22. [Ablation studies](#22-ablation-studies)
23. [Statistical significance analysis](#23-statistical-significance-analysis)
24. [Research figures and graph index](#24-research-figures-and-graph-index)
25. [Website and animation user guide](#25-website-and-animation-user-guide)
26. [Hardware and firmware implementation](#26-hardware-and-firmware-implementation)
27. [Software and firmware verification](#27-software-and-firmware-verification)
28. [Regression testing and numerical equivalence](#28-regression-testing-and-numerical-equivalence)
29. [Results reproduction instructions](#29-results-reproduction-instructions)
30. [Packaging and clean installation](#30-packaging-and-clean-installation)
31. [Troubleshooting](#31-troubleshooting)
32. [Historical research development and evidence](#32-historical-research-development-and-evidence)
33. [Final acceptance scorecard](#33-final-acceptance-scorecard)
34. [Not verified results and scientific limitations](#34-not-verified-results-and-scientific-limitations)
35. [Final professor handover instructions](#35-final-professor-handover-instructions)
36. [References and supporting evidence paths](#36-references-and-supporting-evidence-paths)

---

## 1. Project overview and research objectives

Hospital patients wear small BLE sensors that report vital signs to ceiling gateways. Readings
are only useful while fresh, and the sensors should run on harvested RF energy instead of
replaceable batteries. MAHDRL is a learned controller for this setting.

**Objective.** Keep every ICU reading fresher than 0.5 s, deliver at least 99.9% of ICU packets,
and keep every sensor energy-neutral, under staff movement, interference, gateway failure and
charger obstruction, using passive RIS panels and dedicated RF chargers.

**Control problem.** One agent per ward chooses, every 0.25 s:

* discrete: the RIS phase code (5 codes) and the gateway (primary or backup), 10 actions;
* continuous: the charger duty cycle (0.10-0.90) and the sensor TX power (-8 to +4 dBm).

**Scope.** Python simulation with an independent energy ledger, firmware builds and emulator
boots. The earlier Wi-Fi stage also used ns-3.44 packet simulation (chapter 32).

## 2. Research contributions

1. A hospital model with 11 wards, 110 patients, 23 BLE gateways, 55 RF chargers and two passive
   512-element RIS panels, with per-patient energy accounting and a server-side AoI calculation.
2. A hybrid controller (`MAHDRL-DDM`) that combines a masked double dueling DQN, a DDPG actor with
   a centralised critic, and a monotone QMIX-style mixer, plus Lagrangian constraint costs. The
   learned parts and the deterministic safeguards are separate and documented (chapter 15).
3. A paired evaluation of nine controllers on 30 unseen seeds, 11 scenarios and two horizons, with
   Holm-Bonferroni correction (chapters 18-23).
4. One canonical package (`wardrl/mahdrl`), a CLI, a local website, firmware for nRF52840 and
   ESP32 targets, and a 345-test regression suite.

The DQN, DDPG and QMIX algorithms themselves are prior work [8]-[13]; this project combines and
applies them.

## 3. Complete hospital architecture

Source of truth: `configs/mahdrl/hospital.json` and `wardrl/version4/channel_v4.py` (re-exported
by `wardrl/mahdrl/ris.py`). `scripts/mahdrl doctor` checks the counts below.

| Element | Value |
|---|---|
| Wards | 11 (wards 1-10 normal, ward 11 = ICU); each 12 m x 6 m x 3 m |
| Patients | 110: 100 normal (1 Hz), 10 ICU (patients 101-110, 5 Hz) |
| Beds per ward | 10, at x = 1.8, 3.9, 6.0, 8.1, 10.2 m and y = 1.5, 4.5 m, z = 0.9 m |
| Gateways | 23 = 2 per normal ward (primary (1, 3, 2.8), backup (11, 3, 2.8)) + 3 in the ICU (adds auxiliary (3.9, 3, 2.8)) |
| RF chargers | 55 = 5 per ward at the bed columns, y = 3.0 m, z = 1.75 m; 2.40 GHz; 4 W EIRP each |
| RIS | 2 passive panels in the ICU at (6, 0.1, 2.1) and (6, 5.9, 2.1); 16 x 32 = 512 elements each; 2-bit phases; spacing 0.061475 m; reflection efficiency 0.80 |
| Traffic | 64-byte BLE packets; ICU 1,500 and normal 3,000 packets per 30 s episode |
| Battery | 50 J per sensor, starts full |
| Control step | 0.25 s (120 steps per 30 s episode) |

The ICU is the only ward with RIS panels and an auxiliary gateway. Figure `figures/fig01_hospital_topology.png`
draws the layout from these coordinates.

## 4. Tools, technologies and software versions

Versions were read from the environment on 26 December 2026 (`delivery/finalization/TOOLS_AND_VERSIONS.csv`).

| Tool | Version | Used for |
|---|---|---|
| CachyOS Linux (Arch-based) | kernel 7.3.9-1-cachyos | the only operating system tested |
| Python | 3.11.18 (project-local interpreter in `.project-python/`) | everything in `wardrl/` |
| PyTorch | 2.7.1+cpu | DQN, DDPG, QMIX and hybrid networks; no GPU used |
| NumPy / SciPy / pandas | 1.26.4 / 1.14.1 / 2.2.3 | models, Wilcoxon tests, tables |
| Gymnasium | 1.0.0 | environment interface |
| Matplotlib | 3.9.2 | figures |
| pytest | 8.3.3 | regression tests |
| FastAPI / Uvicorn / Pydantic | 0.166.0 / 0.56.0 / 2.10.3 | local website |
| python-docx / LibreOffice | 1.2.0 / 26.8.3.1 | Word documents and PDF rendering |
| ns-3 | 3.44 (patched; C++20) | earlier Wi-Fi packet simulations and the BLE cross-check |
| C++ standalone BLE model | C++17, g++ 16.2.1 | three-way cross-check |
| CMake / Ninja | 3.31.6 / 1.11.1 (1.13.2 system) | ns-3 and Zephyr builds |
| Zephyr RTOS / Zephyr SDK | 4.5.1 / 1.0.1 (arm-zephyr-eabi-gcc 14.3.0) | nRF52840 firmware |
| Renode | 1.17.1 | nRF52840 emulation |
| Arduino CLI / ESP32 core | 1.6.1 / esp32:esp32 4.0.0 | ESP32-C3 / C6 firmware |
| Git | 2.98.0 | local version control (no pushes) |
| zstd | 1.6.0 | evidence archive compression |
| Claude Code / Google Antigravity | 2.1.357 / not recorded | AI assistance for development and documentation |

Not installed on this laptop: Node.js/npm, pandoc, a system CMake.

## 5. Installation and environment setup

```bash
scripts/setup_linux.sh                 # creates .venv with Python 3.11 and the pinned packages (uses uv; needs network)
.venv/bin/pip install -e .             # optional: puts `mahdrl` and `wardrl` on PATH inside .venv
scripts/mahdrl doctor                  # must end with "status": "OK"
scripts/mahdrl test                    # full Python regression suite (same as scripts/run-tests.sh)
```

Pinned versions are in `requirements.lock.txt` and `pyproject.toml`. `scripts/mahdrl` runs the CLI
with `.venv/bin/python`; no activation is needed. GPU use is optional; `mahdrl doctor` reports
`cuda_available`.

Optional components:

| Component | Needed for | Setup |
|---|---|---|
| ns-3 3.44 (patched) | earlier Wi-Fi packet simulations; native ns-3 BLE cross-check | `scripts/setup_linux.sh --with-ns3`, then `NS-3 Simulation/scripts/build_ns3.sh` |
| Zephyr 4.5.1, SDK 1.0.1, nRF Connect modules | nRF52840 firmware | `PHYSICAL_HARDWARE_VERIFICATION/toolchains/` |
| arduino-cli 1.6.1, esp32 core 4.0.0 | ESP32-C3/C6 firmware | same folder |
| Renode 1.17.1 | emulation | same folder |

Performance profile of the laptop (from the earlier `LAPTOP_OPTIMIZATION.md`): AMD Ryzen 7 7735HS,
8 cores / 16 threads, 14 GiB RAM, Radeon 680M (not used by PyTorch). The system Python (3.14) is not
used; the project ships its own Python 3.11.18.

## 6. Project directory structure

The complete tree is in `delivery/finalization/FINAL_DIRECTORY_TREE.txt`; every relocation is in
`delivery/finalization/FILE_RELOCATION_MAP.csv`.

| Path | Contents | Status |
|---|---|---|
| `wardrl/mahdrl/` | canonical package: environment, mobility, network, BLE, gateways, RIS, harvesting, energy, DQN, DDPG, QMIX, hybrid, baselines, training, evaluation, statistics, visualization, website API | active |
| `wardrl/version4/` | frozen implementation that `wardrl/mahdrl` re-exports (checkpoint compatibility) | active support, do not edit |
| `wardrl/version3/`, `wardrl/hospital/`, `wardrl/*.py` | earlier stages | historical, kept for reproduction |
| `configs/mahdrl/hospital.json` | canonical configuration; overrides in `configs/mahdrl/EXPERIMENT_OVERRIDES.md` | active |
| `scripts/mahdrl`, `scripts/start-mahdrl-web.sh`, `scripts/run-tests.sh` | entry points | active |
| `tests/` | 345 regression tests | active |
| `outputs/mahdrl-final-gap0093-20261225/` | final validated evidence (frozen) | evidence |
| `outputs/mahdrl-5hz-final-20261225/trained/` | final checkpoints (5 algorithms x 3 seeds) | models |
| `models/MODEL_INDEX.csv` | index of all 22 checkpoints and their provenance | index |
| `results/RESULTS_INDEX.csv` | index of 109 result folders by class | index |
| `figures/` | 17 report figures (PNG, SVG, CSV data); `FIGURE_INDEX.csv` | figures |
| `simulation/`, `hardware/`, `website/` | index files pointing to the actual code locations | index |
| `PHYSICAL_HARDWARE_VERIFICATION/` | firmware sources, builds, emulation, bench scripts | firmware |
| `NS-3 Simulation/` | ns-3.44 integration (earlier stage) | historical |
| `archive/` | archived reports and documents | archive |
| `delivery/` | finalization records, packages | delivery |

## 7. Mathematical and physical models

Symbols: λ wavelength (m), d distance (m), P power (W), γ SINR (linear), Δt = 0.25 s.

**Path amplitude.** a(d) = (λ / 4π) · d^(-n/2), with n = 2.2 for the direct sensor-gateway link.

**Fading and attenuation.** Rician K = 4: h = √(K/(K+1)) · LOS + √(1/(K+1)) · CN(0, 1), scaled by a(d).
Losses in dB: AR(1) shadowing (ρ = 0.85, σ = 1.5 dB), orientation U(0, 2.5) dB, body blockage
U(6, 14) dB with a scenario-dependent probability.

**RIS-assisted channel** (ICU only):

    h_ig(c) = h_ig^d + η_r · Σ_p Σ_n g_pn,g · e^{jθ_pn(c)} · h_i,pn ,   |e^{jθ}| = 1

with θ_pn(c) the 2-bit quantisation of k(d₁ + d₂) for the target of code c, and the element sum
normalised by 1/√N.

**SINR.** γ = P_tx · |h|² · 10^(-L/10) / (N₀ + I), N₀ = kTB · F, B = 1 MHz, F = 6 dB;
interference I ~ N(μ_scenario, 4 dB) in dBm.

**BLE packet error.** PER(γ) = 1 - (1 - ½ e^{-γ/2})^(8·64).

**Age of Information.** A_i(t) = t - u_i(t), u_i the generation time of the newest delivered reading;
violation if max_t A_i(t) > 0.5 s for an ICU patient.

**Harvesting.** E_i^h = η_PMU · η_rect(P_i) · P_i · d_w · Δt,
η_rect(P) = 0.72 / (1 + e^{-0.35 (P_dBm + 8)}), η_PMU = 0.9. P_i is the instantaneous on-time power,
not P_i · d_w (see chapter 11).

**Battery.** B_i ← min(B_i + E_i^h, 50 J) - E_i^c, with consumption E_i^c itemised in chapter 11.

**Exposure.** S = Σ_k d_k · EIRP_k / (4π r_k²), compared with 10 W/m² (ICNIRP public limit [16]).

**Reward** (shared by all agents, `env_v4.py`):

    r = -(0.5·Ā + 1.5·Ā_ICU + 2·V + 0.8·f_drop + 0.08·N_HO + 0.02·N_RIS + 0.35·mean[(C_i - H_i)⁺ / 500 µW] + 0.02·p̂_tx)

Ā, Ā_ICU in seconds; V = ICU violations in the step; f_drop = dropped fraction; N_HO, N_RIS = gateway
and RIS changes; C_i, H_i = consumed and harvested power; p̂_tx = normalised TX power.

## 8. BLE communication architecture

| Parameter | Value |
|---|---|
| PHY | 1 Mb/s, 2.44 GHz, 64-byte packets |
| Connection interval | 50 ms; supervision timeout 500 ms |
| Retransmissions | up to 3 |
| TX power range | -8 to +4 dBm (nRF52840 class); regulatory cap 17 dBm |
| TX current | piecewise linear fit, 3.3 / 3.8 / 4.8 / 6.4 mA at -8 / -4 / 0 / +4 dBm, 3.0 V supply |
| RX / idle / sleep current | 4.6 mA / 12 µA / 1.5 µA |
| Wake-up | 2 mA for 1.5 ms |
| Front end + MCU + leakage | 85 µW + 25 µW + 1 µW |
| Channel map | adaptive frequency hopping avoids interfered channels per scenario |

Implementation: `wardrl/version4/ble_link_v4.py` (`BLELinkLayerV4`), exported as `wardrl.mahdrl.ble`.
The BLE stack is a custom event-driven model; it is not a qualified Bluetooth implementation.

## 9. Gateway management and failover

* Each normal ward has a primary and a backup gateway; the agent chooses which one to use.
* The ICU adds an auxiliary gateway, and reception diversity keeps the best copy received by any
  gateway that is up.
* `feasible_action_mask()` removes actions that use a gateway that is down.
* Causal failover: if the selected gateway is down, the environment switches the link to the other
  gateway in the same step, without waiting for the agent.
* At greedy execution the controller keeps its previous discrete action unless the best Q-value
  is higher by 1.20 (RIS-only change) or 0.90 (gateway change).

In the combined worst case the primary gateways are down from 35% to 60% of the episode
(10.5-18 s of 30 s). The historical ablation shows that without gateway redundancy ICU delivery
falls to 78.6% and every ICU patient-episode violates the AoI limit.

## 10. RIS architecture and channel modeling

* Two passive panels of 16 x 32 elements with λ/2 spacing (0.061475 m) at 2.44 GHz, mounted on the
  ICU's north and south walls at 2.1 m.
* 2-bit phases {0, π/2, π, 3π/2}; reflection efficiency 0.80; unit modulus is exact (error 0).
* Codebook of 5 codes: 0 broadside; 1-3 steer to the west, centre and east bed groups via the primary
  gateway; 4 is a split beam towards the backup gateway.
* The model is passive: no amplification, no power supply term at the panel.

`DualRISChannelModelV4` (`wardrl/version4/channel_v4.py`), exported as `wardrl.mahdrl.ris`.

## 11. RF energy harvesting and battery accounting

* 55 chargers, 2.40 GHz, 4 W EIRP each, receive gain 3 dBi; effective distance
  d_eff = max(0.52 · min distance, 0.75 m); obstruction multiplies power by 0.35.
* Rectenna efficiency is evaluated at the on-time peak power (a corrected defect: evaluating it at
  the duty-averaged power underestimated harvest; the frozen audit checks the duty ratio is exactly linear).
* PMU efficiency 0.9; battery 50 J; overflow above 50 J is tracked and discarded.
* Every step books, per patient: RF received, rectenna loss, PMU loss, stored, overflow,
  TX (first attempt and retries), RX, idle, sleep, wake-up, MCU/front end, leakage and unserved demand.
* The ledger residual is the difference between the battery change and the booked flows; the final
  maximum is 2.22e-12 J at 300 s.
* Energy-neutral patient in a window: harvested ≥ consumed.

`energy_ledger_v4.py`, exported as `wardrl.mahdrl.energy` and `wardrl.mahdrl.harvesting`.

## 12. DQN implementation

* Double DQN [9] baseline (`DQNV4Agent`): shared MLP 64-64 with one-hot agent id; 10 masked actions;
  online network selects, target network evaluates; Huber loss; Adam, lr 1e-3; τ = 0.01.
* Learns only the discrete action; duty fixed at 0.90 and TX at 0 dBm.
* Dueling-PER-DQN baseline adds a dueling head [10] and prioritised replay [11] (α = 0.6, β = 0.4).

## 13. DDPG implementation

* DDPG [12] baseline: shared tanh actor for duty and TX power; centralised critic; MSE loss on
  unscaled rewards; actor lr 5e-4, critic lr 1e-3; Gaussian action noise; discrete action fixed.

## 14. QMIX implementation

* QMIX [13] baseline: per-agent DQN plus a monotone mixer; mixing weights from hyper-networks on the
  global state; logs its mixer TD loss as `dqn_loss`; continuous action fixed.
* MAHDRL-DDM uses `SoftmaxQMixerV4` (embedding 32): hyper-network weights pass through a softmax, so
  they are positive and Q_tot is monotone in every agent value; ELU between layers.

## 15. Genuine hybrid MAHDRL architecture

`MAHDRLDDMV4Agent` (`wardrl/version4/mahdrl_ddm_v4.py`, exported as `wardrl.mahdrl.hybrid`).

Learned (trained networks):

* DDPG actor μ(o_w) → (duty, TX power), MLP 64-64, tanh.
* Double dueling Q-network Q_w(o_w, c_w, a), conditioned on the continuous proposal c_w, PER buffer.
* Softmax mixer Q_tot(s, Q_1..Q_11).
* Centralised critic Q_c(s, c_1..c_11), Huber loss on 0.1 · reward; critic lr = 2 · lr_ddpg.
* Actor objective: maximise 0.5 · Q_c + 0.5 · 0.1 · Q_tot.
* Lagrange multipliers for ICU violations and energy deficit: λ ← clip(λ + 0.02 · mean cost, 0, 5)
  (training only).

Deterministic safeguards (not learned, applied after the networks):

* Energy projection: duty ≥ consumption / (0.40 · harvested on-time power), smoothed (α = 0.85),
  bounded to [0.10, 0.90]; infeasible wards get 0.90.
* ICU TX guard: minimum ICU SINR < 10 dB → TX ≥ +4 dBm; otherwise TX ≤ 0 dBm, and TX ≥ 0 dBm while
  the primary gateway is down or SINR < 20 dB.
* Normal-ward fade margin: SINR < 12 dB → TX ≥ 0 dBm; 12-24 dB → TX = 0 dBm; ≥ 24 dB → TX ≤ 0 dBm.
* Switching hysteresis at greedy execution (chapter 9).

Execution is decentralised: each agent acts on its own 16-value observation (ward mean and maximum AoI,
battery mean and minimum, harvest, consumption, net energy, SINR mean and minimum, alternate-gateway
SINR, interference, primary-gateway status, current gateway, current RIS code, ICU flag, episode progress).

## 16. Training methodology and hyperparameters

Script: `outputs/mahdrl-5hz-final-20261225/run_5hz_final.py`; library port: `wardrl.mahdrl.training`.

| Setting | Value |
|---|---|
| Algorithms | `dqn`, `ddpg`, `qmix`, `dueling-per-dqn`, `mahdrl-ddm` |
| Training seeds | 0, 1, 2 |
| Episodes | 150 x 30 s `combined_worst_case` (18,000 steps per run) |
| Episode reset seed | `seed * 100003 + episode + 1` |
| Exploration | ε = max(0.05, 1 - 0.95 · step / (0.4 · total)); actor noise σ = (0.08 ε + 0.01) · range |
| Replay | 20,000; prioritised (α 0.6, β 0.4) for Dueling-PER-DQN and MAHDRL-DDM |
| Batch / updates | 64 / one per step once the buffer holds a batch |
| γ / τ | 0.98 / 0.01 |
| Learning rates | DQN/QMIX 1e-3; DDPG actor 5e-4, critic 1e-3; MAHDRL-DDM DQN 1e-3, DDPG 5e-4 |
| Gradient clip | 10 |
| Checkpoints | every 10 episodes (`ep-0010.pt` ...) and `final.pt` |
| Wall time | 254-394 s per run on the laptop CPU (`training_summary_5hz.json`) |

Mean training reward of the last 20 episodes (mean of 3 seeds): MAHDRL-DDM -92.7, DQN -87.7,
DDPG -82.3, QMIX -87.1, Dueling-PER-DQN -90.6. Training reward is collected with exploration and is
not the evaluation return; MAHDRL-DDM is lowest in training and first in evaluation.

Training stability (MAHDRL-DDM, figure 5): all gradient norms stay below the clip of 10 (DQN max 1.6,
mixer max 5.3, critic max 0.14); λ_energy reaches its cap of 5 at episode 53; λ_ICU peaks at 1.43 and
ends near 0.8.

```bash
scripts/mahdrl train --dry-run                                         # print the plan, run nothing
scripts/mahdrl train --algo mahdrl-ddm --seed 0 --out runs/mahdrl-train-new   # new, empty folder only
```

`train` takes `--algo`, `--seed`, `--out`, `--episodes` and `--dry-run`. It refuses the frozen
checkpoint folder and any non-empty folder. Training equivalence of the library port was reviewed
statically, not re-measured (that would need training).

## 17. Simulation execution

```bash
scripts/mahdrl simulate                                            # MAHDRL-DDM, seed 100801, 30 s, combined worst case
scripts/mahdrl simulate --controller fixed --scenario gateway_failure --seed 7 --duration 60
scripts/mahdrl simulate --controller qmix --train-seed 2
```

Arguments: `--controller`, `--train-seed`, `--scenario`, `--seed`, `--duration`.
Controllers: `random`, `fixed`, `heuristic`, `greedy`, `dqn`, `ddpg`, `qmix`, `dueling-per-dqn`, `mahdrl-ddm`.
Scenarios: `stationary`, `moving_staff`, `body_shadowing`, `wifi_ble_interference`,
`charger_obstruction`, `power_fluctuation`, `gateway_failure`, `network_congestion`,
`changing_positions`, `battery_depletion`, `combined_worst_case`.

From Python:

```python
from wardrl.mahdrl import HospitalEnv, load_controller

env = HospitalEnv(scenario="combined_worst_case", episode_duration_s=30.0)
agent = load_controller("mahdrl-ddm", train_seed=0, obs_dim=env.agent_obs_dim, n_agents=env.n_agents)
obs, info = env.reset(seed=100801)
agent.prev_duty[:] = 0.85            # the evaluation protocol starts every episode here
done = False
while not done:
    discrete, continuous = agent.act(obs, info["action_mask"], greedy=True)
    obs, reward, terminated, truncated, info = env.step(discrete, continuous)
    done = terminated or truncated
print(env.episode_summary())
```

## 18. Evaluation methodology

* Seeds 100801-100830, not used in training or development.
* 9 controllers at 30 s in `combined_worst_case`; learned ones with all 3 training seeds (90
  episodes), rule-based ones 30 episodes.
* MAHDRL-DDM also at 300 s (90 episodes) and in all 11 scenarios (90 episodes each).
* Greedy actions, `prev_duty` reset to 0.85 each episode.
* Metrics from `env.episode_summary()`: return, mean and ICU AoI, ICU peak AoI and violations
  (peak > 0.5 s, per patient-episode), ICU and all-patient PDR, energy-neutral counts and negative
  observations, handovers, RIS switches, max TX, ledger residual, unserved energy, exposure.

## 19. All nine controller comparisons

Combined worst case, 30 s, seeds 100801-100830 (`FINAL_VALIDATION_100801.json`).

| Controller | Return (mean ± sd) | MAHDRL-DDM − X [95% CI] | p_Holm | ICU viol. | ICU PDR % | Neutral /110 (min) | HO | RIS sw |
|---|---|---|---|---|---|---|---|---|
| MAHDRL-DDM | -79.441 ± 0.204 | - | - | 0/900 | 99.975 | 108.42 (106) | 11.94 | 4.24 |
| DQN | -79.574 ± 0.392 | +0.132 [0.089, 0.176] | 5.97e-06 | 0/900 | 99.987 | 108.63 (107) | 14.67 | 11.00 |
| Fixed rule | -80.367 ± 0.165 | +0.926 [0.887, 0.966] | 1.49e-08 | 0/300 | 99.987 | 108.63 (107) | 22.00 | 22.00 |
| Heuristic | -80.434 ± 0.428 | +0.993 [0.826, 1.169] | 1.49e-08 | 0/300 | 99.989 | 105.90 (103) | 21.97 | 1.93 |
| QMIX | -80.515 ± 0.319 | +1.074 [1.017, 1.133] | 1.49e-08 | 0/900 | 99.987 | 108.63 (107) | 11.20 | 72.73 |
| DDPG | -80.867 ± 0.333 | +1.426 [1.384, 1.466] | 1.49e-08 | 0/900 | 99.993 | 107.72 (104) | 22.00 | 22.00 |
| Dueling-PER-DQN | -81.735 ± 0.656 | +2.294 [2.238, 2.349] | 1.49e-08 | 0/900 | 99.988 | 108.63 (107) | 22.00 | 89.90 |
| Greedy | -92.436 ± 1.291 | +12.994 [12.560, 13.428] | 1.49e-08 | 0/300 | 99.987 | 108.63 (107) | 142.40 | 143.80 |
| Random | -141.062 ± 0.273 | +61.620 [61.545, 61.699] | 1.49e-08 | 0/300 | 99.907 | 81.23 (75) | 483.00 | 1082.00 |

Additional per-episode metrics re-computed from a full re-run (`outputs/mahdrl-final-figures-20261226/episodes.csv`,
aggregates identical to the frozen JSON): mean AoI ≈ 0.94 s for all controllers; worst ICU peak 0.50 s
for all; MAHDRL-DDM ICU packet loss 0.025%, retransmissions 3.61% of BLE transmissions (lowest),
all-patient PDR 99.38% (highest).

## 20. Final research results

| Measure | 30 s (combined worst case) | 300 s (combined worst case) |
|---|---|---|
| Mean return | -79.441 (rank 1 of 9) | -783.708 |
| ICU AoI violations | 0/900 | 0/900 |
| ICU PDR | 99.975% | 99.970% |
| Energy-neutral patients (mean, min) | 108.42, 106 | 110.00, 110 |
| Negative-energy observations | 142 of 9,900 | 0 of 9,900 |
| Unserved energy | 0.0 J | 0.0 J |
| Gateway handovers / RIS switches per episode | 11.94 / 4.24 | 12.76 / 5.89 |
| Max TX power | 4.00 dBm | 4.00 dBm |
| Max ledger residual | - | 2.22e-12 J |
| Max modelled RF exposure | 0.2018 W/m² | 0.2018 W/m² |

Physical 30 s bound: constant maximum charging (duty 0.90) with minimum TX (-8 dBm) reaches
108.83/110 (minimum 107) on seeds 100601-100630 (`outputs/mahdrl-final-precision-20261225/DIAGNOSIS_100601.json`).

## 21. Robustness analysis

MAHDRL-DDM, 30 s, 90 episodes per scenario.

| Scenario | ICU violations | ICU PDR | Neutral (min) |
|---|---|---|---|
| Stationary, moving staff, body shadowing, charger obstruction, power fluctuation, gateway failure, network congestion, changing positions, battery depletion | 0/900 each | 100.000% | 110.00 (110) |
| Wi-Fi/BLE interference | 0/900 | 99.995% | 110.00 (110) |
| Combined worst case | 0/900 | 99.975% | 108.42 (106) |

Returns per scenario are in `figures/fig13_robustness.csv`.

## 22. Ablation studies

`outputs/mahdrl-5hz-final-20261225/ablation_99801_99830.json`: training seed 0, seeds 99801-99830, 30
episodes each, inference-time switches on the same trained weights. These ran before later changes to
the channel, environment and controller code, so they are indicative only.

| Variant | Return | ICU viol. | ICU PDR | Neutral |
|---|---|---|---|---|
| Full MAHDRL-DDM | -80.852 | 2/300 | 99.61% | 106.1 |
| Without QMIX (inference) | -80.852 | 2/300 | 99.61% | 106.1 |
| Without Lagrangian (inference) | -80.852 | 2/300 | 99.61% | 106.1 |
| Single RIS | -80.859 | 2/300 | 99.60% | 106.1 |
| Fixed RIS code | -80.639 | 2/300 | 99.60% | 106.07 |
| Fixed charging duty | -80.648 | 2/300 | 99.60% | 107.13 |
| DQN without DDPG | -81.244 | 11/300 | 99.03% | 107.9 |
| DDPG without DQN | -81.832 | 1/300 | 99.63% | 106.13 |
| Without energy projection | -88.827 | 2/300 | 99.64% | 0.0 |
| No gateway redundancy | -534.515 | 300/300 | 78.55% | 104.1 |

QMIX and the multipliers act only during training, so switching them off at inference changes nothing.
Their training-time contribution was not measured (it needs retraining).

## 23. Statistical significance analysis

`wardrl/mahdrl/statistics.py`:

* returns averaged over training seeds per evaluation seed (30 paired values);
* paired Wilcoxon signed-rank test (SciPy) on the differences;
* percentile bootstrap 95% CI of the mean difference (5,000 resamples, seed 2026);
* Cohen's d = mean / sd of the differences;
* Holm-Bonferroni step-down correction over the 8 comparisons, α = 0.05.

MAHDRL-DDM vs DQN: +0.132 [0.089, 0.176], d = 1.08, p = 5.97e-6 (largest of the eight). All eight
comparisons are significant. The margin over DQN is 0.17% of the return.

## 24. Research figures and graph index

All figures are drawn from recorded data by `outputs/mahdrl-final-figures-20261226/make_figures.py`
(data CSV next to each PNG/SVG). Category coverage of the 35 requested graph types:
`delivery/finalization/FIGURE_INDEX.csv`.

| File | Shows |
|---|---|
| `figures/fig01_hospital_topology` | hospital and ICU layout from configured coordinates |
| `figures/fig02_mahdrl_architecture` | learned vs rule-based vs training-only parts |
| `figures/fig03_training_reward` | training reward, 5 algorithms x 3 seeds |
| `figures/fig04_training_losses` | actor, critic, DQN TD and QMIX mixer TD losses |
| `figures/fig05_training_stability` | gradient norms and Lagrange multipliers |
| `figures/fig06_controller_comparison` | nine controllers with CI and paired differences |
| `figures/fig07_communication_30s` | mean AoI, ICU peak AoI, ICU loss, retransmissions |
| `figures/fig08_communication_30s_300s` | 30 s vs 300 s distributions |
| `figures/fig09_ris_gateway` | handovers, RIS switches, gateway-diversity ablation |
| `figures/fig10_sinr_failover_trace` | SINR distributions, ICU SINR trace, gateway and RIS trace |
| `figures/fig11_energy_harvesting` | per-patient incident, harvested, consumed power; net energy; battery |
| `figures/fig12_energy_neutrality_exposure` | neutrality by controller, 30 s vs 300 s, exposure |
| `figures/fig13_robustness` | 11 scenarios |
| `figures/fig14_ablation` | 10 historical ablations |
| `figures/fig15_independent_simulation_crosscheck` | ns-3.44, C++17 and Python BLE models (earlier stage) |
| `figures/fig16_website_playback.jpg` | website playback screenshot |
| `figures/fig17_website_validation_panel.jpg` | website validation table and limitations |

Not available as recorded data, so not drawn: per-step packet retransmission traces over time for every
controller (only totals are recorded), and measured (not modelled) exposure.

## 25. Website and animation user guide

```bash
scripts/start-mahdrl-web.sh            # serves http://127.0.0.1:8510 (local only)
```

* Controls: controller, scenario, seed and duration selectors; **Load** applies them; **Play**,
  **Pause**, **Step** and **Reset** drive the episode.
* Indicators: simulated time, return, ICU violations, ICU PDR, energy-neutral patients, handovers and
  RIS switches.
* Floor plan: one tile per ward with its gateway, RIS code and duty; patient dots coloured by energy
  and AoI state; the ICU tile shows both RIS panels.
* Validation panel: the frozen results table, the sustained 300 s result and the limitations.
* API: `GET /api/health`, `/api/provenance`, `/api/topology`, `/api/state`, `/api/results`,
  `/api/events` (server-sent events); `POST /api/step`, `/api/reset`, `/api/control/{play|pause|step|reset}`.
* `/api/health` reports `"hardware_status": "NOT VERIFIED"`.
* The site runs the same `HospitalEnv` and frozen checkpoints as the CLI; it does not change any result.
  It is not deployed publicly.

Code: `wardrl/mahdrl/web_api.py`, `wardrl/mahdrl/web/{index.html,style.css,app.js}`; tests:
`tests/test_mahdrl_web.py`. Compatibility notes: `MAHDRL_WEBSITE_COMPATIBILITY_AUDIT.md`.

## 26. Hardware and firmware implementation

Evidence class: firmware compilation and emulation only. No board, radio or power analyser was attached
(`NO_USB_SERIAL`).

| Target | Location | Toolchain | Result |
|---|---|---|---|
| nRF52840 BLE sensor (Zephyr) | `PHYSICAL_HARDWARE_VERIFICATION/zephyr_apps/mahdrl_ble_sensor/` | Zephyr 4.5.1, arm-zephyr-eabi-gcc 14.3.0 | 144,612 B flash, 25,688 B RAM; boots in Renode |
| nRF52840 BLE gateway (Zephyr) | `PHYSICAL_HARDWARE_VERIFICATION/zephyr_apps/mahdrl_ble_gateway/` | same | 151,992 B flash, 25,432 B RAM; boots in Renode |
| nRF52840 bare-metal test | `PHYSICAL_HARDWARE_VERIFICATION/emulation/nrf52840/` | same | 9/9 Renode checks; TIMER0 at 5 Hz |
| ESP32-C3 BLE sensor and gateway | `PHYSICAL_HARDWARE_VERIFICATION/build_sketches/`, `hardware/version3/` | arduino-cli 1.6.1, esp32 4.0.0 | 660,691 B and 648,579 B |
| ESP32-C6 IEEE 802.15.4 sensor | same | same | 311,035 B |
| ESP32-C3 Wi-Fi backup radio | `hardware/esp32c3_backup_radio/` | same | 1,019,165 B |

Firmware TX power is 0 dBm (`CONFIG_BT_CTLR_TX_PWR_0=y`). Build artefacts and checksums:
`PHYSICAL_HARDWARE_VERIFICATION/builds/`, `BUILD_SHA256SUMS` (10/10 verified 26 Dec).

Bench procedure (not performed):

```bash
.venv/bin/python PHYSICAL_HARDWARE_VERIFICATION/bench/bench_validate.py --detect
.venv/bin/python PHYSICAL_HARDWARE_VERIFICATION/bench/bench_validate.py --open-csv open.csv --ref-csv ref_1k.csv --ref-ohm 1000 --vdd 3.0
.venv/bin/python hardware/version3/measure_ppk2_ble.py --csv bench_capture_60s.csv --vdd 3.0 --target-uw 230.81
```

The PPK2 target 230.81 µW is the earlier stage's BLE budget; update it before a bench campaign.
RF charging tests need a controlled lab and regulatory compliance (WPC India G.S.R. 45(E), ICNIRP).

Earlier hardware plans (archived): a 512-cell passive panel per ward with procurement-dependent component
classes and a bench sequence (`HARDWARE_IMPLEMENTATION_PLAN.md`); an ESP32-C3 second-radio protocol with
datasheet figures (TX 802.11n MCS7 18.5 dBm: 276 mA) and acceptance gates, status NOT VERIFIED
(`ESP32_C3_HARDWARE_VALIDATION_PROTOCOL.md`).

## 27. Software and firmware verification

| Check | Result (26 Dec 2026) | Record |
|---|---|---|
| Python regression suite | 345/345 passed | `delivery/finalization/FINAL_REGRESSION_REPORT.txt` |
| Checkpoints | 22/22 load (15 final, 7 historical PPO) | `models/MODEL_INDEX.csv` |
| Final evidence checksums | 16/16 OK | `outputs/mahdrl-final-gap0093-20261225/SHA256SUMS` |
| Delivery checksums | 11/11 OK | `delivery/DELIVERY_SHA256SUMS` |
| Historical manifests | 26 audited: 7 fully OK, 19 with stale references; 0 raw data files corrupted | `delivery/finalization/HISTORICAL_MANIFEST_AUDIT.csv` |
| Firmware | 6 targets build; Zephyr sensor and gateway boot in Renode | `PHYSICAL_HARDWARE_VERIFICATION/` |
| Host C++17 logic emulation | 299 of 300 packets received | hardware report |
| Three-way BLE cross-check (earlier stage) | consumption 232.05 µW and peak ICU AoI 0.16 s identical; retransmissions within 9%, harvest within 2% | `figures/fig15_independent_simulation_crosscheck.csv` |
| Website | `/`, static assets and API endpoints return 200 | `delivery/finalization/PROJECT_ORGANIZATION_REPORT.txt` |

## 28. Regression testing and numerical equivalence

```bash
scripts/run-tests.sh                   # or: scripts/mahdrl test
```

* 345 tests, CPU only (`scripts/run-tests.sh` sets `OMP_NUM_THREADS=4`).
* Consolidation equivalence (25 Dec): 350/350 stored fields bitwise identical; 1,560 episodes; 2,880
  step-by-step comparisons with 0 mismatches (`MAHDRL_EQUIVALENCE_VERIFICATION.md`).
* Figure re-run (26 Dec): all 20 aggregate groups re-computed from 1,560 fresh episodes equal the frozen
  JSON (`outputs/mahdrl-final-figures-20261226/aggregate_check.json`).
* Tolerance: exact equality for stored (rounded) fields; no floating-point tolerance was needed.

## 29. Results reproduction instructions

```bash
scripts/mahdrl evaluate --out runs/mahdrl-repro --workers 12      # about 6 minutes on 16 threads
.venv/bin/python outputs/mahdrl-consolidation-20261225/compare_validation.py \
    outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json runs/mahdrl-repro/FINAL_VALIDATION.json
```

`evaluate` takes `--out`, `--workers`, `--seeds`, `--controllers`, `--no-300s`, `--no-robustness`.
Faster subset and reporting:

```bash
scripts/mahdrl evaluate --out runs/quick --seeds 100801-100803 --controllers fixed,mahdrl-ddm --no-300s --no-robustness
scripts/mahdrl compare --input runs/quick/FINAL_VALIDATION.json
scripts/mahdrl plot    --input runs/quick/FINAL_VALIDATION.json --out runs/quick/figures
scripts/mahdrl report  --input runs/quick/FINAL_VALIDATION.json --out runs/quick
```

`compare` without `--input` prints the frozen final table. To run the original frozen script without
writing into its folder:

```bash
.venv/bin/python -I outputs/mahdrl-consolidation-20261225/reproduce_frozen_path.py runs/frozen-path
```

Figures in this documentation: `.venv/bin/python outputs/mahdrl-final-figures-20261226/collect_figure_data.py`
(about 6 minutes) then `make_figures.py`. Documents: `delivery/finalization/build_professor_report_docx.py`
and `build_ieee_paper_docx.py`, then `soffice --headless --convert-to pdf`.

Historical results: each output folder keeps its producing script; several write into their own folder,
so copy them or redirect the output first. The earlier Wi-Fi study is reproduced with
`scripts/reproduce_all_results.py` (dry run by default; writes only to `reproduction-outputs/`).

## 30. Packaging and clean installation

Packages are in `delivery/final-packages/` (contents, sizes and checksums in `PACKAGE_MANIFEST.csv`,
`PACKAGE_CONTENTS.txt`, `PACKAGE_SIZE_REPORT.txt`, `SHA256SUMS`):

| Package | Purpose |
|---|---|
| `MAHDRL_Complete_Project.tar.gz` | runnable project: source, configuration, final checkpoints, tests, website, firmware sources, final evidence, figures, documents |
| `MAHDRL_Professor_Handover.zip` | documents, results, key figures, scorecard, quick start |
| `MAHDRL_Research_Evidence.tar.zst` | historical outputs, logs, all checkpoints, archived documentation |
| `MAHDRL_Source_Code.tar.gz` | source, configuration, scripts, tests, firmware and website sources |
| `MAHDRL_Final_Documentation.zip` | the two documents (DOCX and PDF), this file, README, summary, figure index |

The earlier frozen archive `delivery/dist/MAHDRL-final-20261225.tar.gz` is kept unchanged.

Clean installation from package A:

```bash
mkdir mahdrl && tar -xzf MAHDRL_Complete_Project.tar.gz -C mahdrl && cd mahdrl
scripts/setup_linux.sh
scripts/mahdrl doctor
scripts/run-tests.sh
```

`setup_linux.sh` installs the pinned packages from `requirements.lock.txt` with `uv` (PyTorch from the CPU wheel index); it needs `uv` and network access. The verification of a
clean installation is recorded in `delivery/finalization/CLEAN_INSTALL_VERIFICATION.txt`.

## 31. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `mahdrl doctor` reports a checksum mismatch | an evidence file was modified; restore it from the package or archive (never re-hash it) |
| `train` refuses the output folder | it only writes to a new, empty folder; the frozen checkpoint folder is protected |
| Website does not load | check port 8510 is free; run `scripts/start-mahdrl-web.sh` from the project root; it binds to 127.0.0.1 only |
| Results differ from the frozen JSON | check `agent.prev_duty[:] = 0.85` at each reset and greedy actions; use the CLI `evaluate` which applies the protocol |
| Slow tests | set `OMP_NUM_THREADS=2`; tests are CPU only |
| Checkpoint loading errors with PyTorch ≥ 2.6 | `wardrl.mahdrl.checkpoints` loads with `weights_only=False` explicitly; load only the project's own checkpoint files this way |
| 14 PyparsingDeprecationWarnings in tests | upstream Matplotlib/PyParsing deprecations, not failures |
| ns-3 builds fail | ns-3 is optional; follow `NS-3 Simulation/scripts/build_ns3.sh`; the executable consistency repair is documented in chapter 32 |

## 32. Historical research development and evidence

### 32.1 Development stages

The project went through internal stages before the final system. They are history, not separate products.

| Stage | Period | What it was | Main outcome |
|---|---|---|---|
| A | to 24 Dec 2026 | Wi-Fi hospital (`wardrl/hospital`), one passive RIS and one 5.8 GHz charger per ward, hierarchical PPO controller, ns-3.44 packet simulation, Issues 02-12 | ICU 500 ms target met on development seeds after Issue 06; Issue 09 (handovers) and 12 (independent seeds) PARTIAL; RF energy neutrality FAIL |
| B | 24 Dec 2026 | DQN, DDPG, QMIX and a proposed hybrid `mahdrl-ddm` on the stage A environment | short training gave no reliable improvement; double-Q fix; PPO kept as reference |
| C | 25 Dec 2026 | BLE redesign with RF harvesting; three-way BLE cross-check (ns-3, C++17, Python) | simulated energy neutrality at datasheet parameters |
| D (final) | 25 Dec 2026 | dual-RIS ICU, 23 gateways, 55 chargers, 5 Hz ICU, genuine hybrid controller (`wardrl/version4`, exposed as `wardrl/mahdrl`) | results in chapters 19-23 |

The stage A paper audit identified the cited MAHDRL paper as Chen et al., IEEE JSAC 2024,
DOI 10.1109/JSAC.2023.3345399 (closed access; only the abstract was read). This project is not a
reproduction of that paper.

### 32.2 Key stage A results (from the archived reports)

* Issue 02 (bounded pending-packet lifecycle): PASS on seed 97301, 60 s; delivery resumes and accounting reconciles for 110 patients.
* Issue 03 (per-leg failover): PASS; ICU 500 ms target still unmet in 10 of 30 patient-seed observations.
* Issue 04 (RF blackhole, shared RIS coordination, TPC-induced churn): PASS; failover 9/30 vs 12/30 exceedances against redundancy off.
* Issue 05 (duplication contention): PASS; failover remains better than duplication.
* Issue 06 (global 500 ms ICU target): PASS, 0/30 exceedances on seeds 97301-97303, peak ≤ 0.451316 s, 8,996/8,996 ICU packets.
* Issue 07 (patient 101 coverage): PASS; patient 101 is feasible within the 17 dBm cap (12/17 shared codes).
* Issue 08 (decision delay and repair timing): PASS; Issue 06 corrections verified, 5 s failback guard kept.
* Issue 09 (≥ 50% handover reduction): PARTIAL; safe Issue 06 configuration kept.
* Issue 10 (delayed duplicates, sequence wrap): PASS.
* Issue 11 (per-radio energy accounting): accounting PASS (closure ≤ 5e-9 s, residual ≤ 1.86e-11 J); RF energy neutrality FAIL under stage A assumptions.
* Issue 12 (final validation): PARTIAL; independent seed 97306 had one extra ICU violation.
* ns-3.44 executable consistency repair: PASS (Python 218, ns-3 127, task-10 18 and C++ 8/8 tests at the time).
* Stage B: DQN value divergence (predicted +445 against true values ≤ -2.4) fixed with double-Q targets; 150-episode runs did not beat untrained baselines reliably; hierarchical PPO stayed the stage A reference.

### 32.3 Archived original documents

All files below were moved, unchanged, into `archive/Historical_Documentation.tar.gz` under their original
paths (`docs/...`). SHA-256 values: `archive/HISTORICAL_DOCUMENTATION_SHA256SUMS`.

| Original file | Stage | Content (summary) | Merged into |
|---|---|---|---|
| `docs/AI_BASELINES_REPORT.md` | B | Gymnasium wrapper and DQN/DDPG/QMIX baselines on stage A; smoke scale, no performance claim | 32.2 |
| `docs/CORRECTIVE_ENGINEERING_REPORT.md` | B | failed-learning diagnosis, learned-RIS safety, fair comparison; frozen checkpoints only | 32.2 |
| `docs/DQN_DDM_CORRECTION_REPORT.md` | B | double-Q correction, 150-episode retraining, ns-3 Block Ack crash | 32.2 |
| `docs/ENERGY_HARVESTING.md` | A | 5.8 GHz charger, 80 dB isolation, rectenna validation, feasibility | 11, 32.2 |
| `docs/ESP32_C3_HARDWARE_VALIDATION_PROTOCOL.md` | A | second-radio bench protocol, datasheet figures, NOT VERIFIED | 26 |
| `docs/EXISTING_MODEL_AUDIT.md` | A | audit of the original `wardrl/env.py` model and reuse | 32.1 |
| `docs/FAILURE_TRACKER_RECONSTRUCTION.md` | A | recovery of `docs/FAILURE_TRACKER.csv` after a truncated write | 32.4 |
| `docs/FINAL_FAILURE_DIAGNOSIS.md` | A | failures F01-F06 (patient 109 starvation, redundancy, selector, failover, two-radio power) | 32.2 |
| `docs/FINAL_IMPLEMENTATION_PLAN.md` | A | implementation plan for the Issue 02+ work | 32.2 |
| `docs/HARDWARE_IMPLEMENTATION_PLAN.md` | A | RIS and harvesting bench plan, evidence boundary | 26 |
| `docs/IEEE_MANUSCRIPT_DRAFT.md` | A | stage A Wi-Fi/PPO manuscript draft (superseded by the IEEE paper) | 32.1 |
| `docs/ISSUE_02_ACCEPTANCE_REPORT.md` ... `docs/ISSUE_11_ACCEPTANCE_REPORT.md` (11 files) | A | per-issue root causes, corrections and matched-seed evidence | 32.2 |
| `docs/ISSUE_02_IMPLEMENTATION_REPORT.md` | A | Issue 02 lifecycle implementation (earlier PARTIAL result) | 32.2 |
| `docs/ISSUE_12_FINAL_VALIDATION.md` | A | stage A final validation and reproduction commands | 32.2 |
| `docs/KNOWN_LIMITATIONS.md` | A | stage A modelling limitations (one data stream per bed, static mounting, etc.) | 34 |
| `docs/LAPTOP_OPTIMIZATION.md` | A | laptop hardware profile | 5 |
| `docs/MAHDRL_ARCHITECTURE.md` | A | hierarchical PPO architecture and reward terms | 32.1 |
| `docs/MAHDRL_DDM_DESIGN.md` | B | design of the proposed hybrid on stage A | 15, 32.1 |
| `docs/MAHDRL_PAPER_AUDIT.md` | B | identification of the cited paper; differences | 32.1, 34 |
| `docs/MATHEMATICAL_MODEL.md` | A | stage A channel, network and freshness model | 7, 32.1 |
| `docs/NS3_EXECUTABLE_REPAIR.md` | A | ns-3.44 executable consistency repair | 32.2 |
| `docs/PRELIMINARY_TRAINING_RESULTS.md` | B | single-seed preliminary training, no improvement | 32.2 |
| `docs/SOURCE_ONLY_MIGRATION_REPORT.md` | A | source-only repository migration (22 Dec 2026) | 32.1 |
| `docs/TEST_WARNING_REPORT.md` | A | analysis of the 14 test warnings | 31 |
| `docs/TOPOLOGY.md` | A | stage A topology (11 RIS, 11 chargers, Wi-Fi APs) | 32.1 |
| `docs/TRAINING_GUIDE.md` | A | stage A PPO training and recovery commands | 32.1 |
| `docs/VALIDATION_REPORT.md` | A | stage A progressive topology and ns-3 validation | 32.2 |
| `docs/mahdrl/ACCEPTANCE_SCORECARD.md` | D | reconciled scorecard | 33 |
| `docs/mahdrl/EVIDENCE_INDEX.md` | D | final evidence index | 36 |
| `docs/mahdrl/FINAL_RESEARCH_REPORT.md` | D | final research report | 1-23 |
| `docs/mahdrl/HARDWARE_FIRMWARE.md` | D | hardware and firmware guide | 26 |
| `docs/mahdrl/INSTALLATION.md` | D | installation | 5 |
| `docs/mahdrl/REPRODUCTION.md` | D | reproduction | 29 |
| `docs/mahdrl/SIMULATION.md` | D | simulation | 17 |
| `docs/mahdrl/TRAINING.md` | D | training | 16 |

The per-file record with sizes, checksums and verification status is
`delivery/finalization/DOCUMENTATION_MERGE_REPORT.csv`.

### 32.4 Files kept in `docs/` (dependency exceptions)

| File | Why it stays |
|---|---|
| `docs/FINAL_RESEARCH_REPORT.md` | read and rewritten by the stage A pipeline (`scripts/fill_report_sections.py`, `scripts/build_word_report.py`, `scripts/run-final-research.sh`); also archived |
| `docs/SMOKE_TEST_REPORT.md` | regenerated by `scripts/run-smoke-tests.sh` |
| `docs/storage-audit/` | self-contained restore tool (`restore_data.py`) with its manifests and notes |
| `docs/FAILURE_TRACKER.csv` | stage A failure tracker (CSV evidence) |

Other historical indexes: `MAHDRL_HISTORICAL_EVIDENCE_INDEX.md`, `MAHDRL_IEEE_EVIDENCE_INDEX.md`,
`archive/historical-root-reports/` (29 earlier root reports), `archive/superseded-word-documents/`
(10 earlier Word documents).

## 33. Final acceptance scorecard

Two readings of the same evidence are kept.

**Frozen audit** (`MAHDRL_FINAL_STATUS.csv`, checksum-protected): 16 PASS, 0 PARTIAL, 0 FAIL, 2 NOT VERIFIED.
Row 16 is PASS for sustained 300 s neutrality and discloses the 30 s result inside the same row.

**Reconciled scorecard** (consolidation, 25 Dec): 14 PASS, 1 FAIL, 3 NOT VERIFIED.

| # | Requirement | Target | Achieved (simulation) | Status |
|---:|---|---|---|---|
| 1 | Hybrid DQN + DDPG + QMIX implemented and trained | genuine hybrid | `MAHDRLDDMV4Agent`, 3 trained seeds | PASS |
| 2 | Passive dual-RIS 2.4 GHz channel | unit modulus | 2 x 512 elements, error 0.0 | PASS |
| 3 | Energy conservation | residual ≤ 1e-9 J | 2.22e-12 J, unserved 0 J | PASS |
| 4 | RF exposure | ≤ 10 W/m² | 0.2018 W/m² (modelled) | PASS |
| 5 | Sensor TX cap | ≤ 17 dBm | 4.00 dBm | PASS |
| 6 | ICU AoI, 11 scenarios, 30 s | 0 violations | 0/9,900 | PASS |
| 7 | ICU AoI, 300 s | 0 | 0/900 | PASS |
| 8 | ICU PDR, 11 scenarios | ≥ 99.9% | 99.975-100% (30 s); 99.970% (300 s) | PASS |
| 9 | Neutrality, 10 non-worst-case scenarios | 110/110 | 110/110, min 110 | PASS |
| 10 | Sustained neutrality, 300 s | 110/110 | 110/110, 0 negative of 9,900 | PASS |
| 11 | Strict 30 s neutrality, combined worst case | 110/110 | 108.42/110 (min 106); bound 108.83 | **FAIL** |
| 12 | Handovers and RIS switching | minimise | 11.94 / 4.24 (fixed rule 22 / 22) | PASS |
| 13 | Mean return vs 8 baselines | better, significant | -79.441, all p_Holm ≤ 5.97e-6; +0.132 over DQN | PASS |
| 14 | Ablations on final code | final-code ablations | historical, inference-time only | NOT VERIFIED |
| 15 | Firmware builds and emulation | build and emulate | 6 targets; Renode boots | PASS |
| 16 | Regression tests | all pass | 345/345 (26 Dec) | PASS |
| 17 | Physical bench measurements | real boards | none (`NO_USB_SERIAL`) | NOT VERIFIED |
| 18 | Bluetooth SIG qualification | certification | not performed | NOT VERIFIED |

## 34. Not verified results and scientific limitations

| Item | Status | Why | Verified instead | Needed |
|---|---|---|---|---|
| Physical bench hardware | NOT VERIFIED | no boards, USB serial or power analyser available | firmware builds; Renode boots; host C++17 logic emulation | nRF52840/ESP32 boards, PPK2, range tests |
| Bluetooth SIG qualification | NOT VERIFIED | custom BLE model | three-way model cross-check | qualified stack, SIG listing |
| Strict 30 s neutrality (combined worst case) | NOT MET | 108.42/110; even constant maximum charging reaches 108.83 | 300 s: 110/110, 0 J unserved | more charger power or coverage at the worst beds, or a longer window |
| RF exposure | MODELLED | computed from EIRP and distance | 0.2018 W/m² in all scenarios | field-probe measurement |
| Final-code ablations | NOT VERIFIED | historical inference-time ablations | 10 historical variants | retrain each variant |
| Historical manifests | 19 of 26 STALE | later stages changed shared files those manifests hashed | 0 raw data files corrupted; 1 stage-local Markdown report rewritten after hashing; 2 snapshot binaries absent | stage-local manifests |

Further limitations:

* ICU AoI does not separate the controllers: all nine, including random, have 0 violations at 30 s.
  Gateway redundancy, reception diversity and failover carry this result.
* The return advantage over DQN is small (0.17%).
* One hospital layout and one traffic mix; channel, rectenna and battery models use datasheet and
  literature parameters.
* Training ran 150 episodes per seed; longer training was not explored.
* Stage A limitations (Wi-Fi model, one data stream per bed, static mounting candidates) are in the
  archived `KNOWN_LIMITATIONS.md`.
* No regulatory approval is claimed.

## 35. Final professor handover instructions

1. Read `docs/MAHDRL_Complete_Project_Report.pdf` (12 pages) for the overview.
2. Read `docs/MAHDRL_IEEE_Research_Paper.pdf` for the scientific write-up.
3. Use this file for details and commands.
4. To run it: install (chapter 5), `scripts/mahdrl doctor`, `scripts/mahdrl compare`,
   `scripts/start-mahdrl-web.sh`, then open http://127.0.0.1:8510.
5. To reproduce the results: chapter 29.
6. Package and checksum list: `delivery/final-packages/`; master handover: `delivery/MAHDRL_MASTER_HANDOVER.txt`.

Author names, affiliations and acknowledgments in the documents are placeholders for the authors to fill in.

## 36. References and supporting evidence paths

References (verified against Crossref or arXiv on 26 Dec 2026; record:
`delivery/finalization/REFERENCE_VERIFICATION.csv`):

1. S. Kaul, R. Yates, M. Gruteser, "Real-time status: How often should one update?", IEEE INFOCOM 2012, doi:10.1109/INFCOM.2012.6195689.
2. R. D. Yates et al., "Age of information: An introduction and survey", IEEE JSAC 39(5), 2021, doi:10.1109/JSAC.2021.3065072.
3. X. Lu et al., "Wireless networks with RF energy harvesting: A contemporary survey", IEEE COMST 17(2), 2015, doi:10.1109/COMST.2014.2368999.
4. C. Gomez, J. Oller, J. Paradells, "Overview and evaluation of Bluetooth Low Energy", Sensors 12(9), 2012, doi:10.3390/s120911734.
5. Q. Wu, R. Zhang, "Intelligent reflecting surface enhanced wireless network via joint active and passive beamforming", IEEE TWC 18(11), 2019, doi:10.1109/TWC.2019.2936025.
6. E. Basar et al., "Wireless communications through reconfigurable intelligent surfaces", IEEE Access 7, 2019, doi:10.1109/ACCESS.2019.2935192.
7. W. Tang et al., "Wireless communications with reconfigurable intelligent surface: Path loss modeling and experimental measurement", IEEE TWC 20(1), 2021, doi:10.1109/TWC.2020.3024887.
8. V. Mnih et al., "Human-level control through deep reinforcement learning", Nature 518, 2015, doi:10.1038/nature14236.
9. H. van Hasselt, A. Guez, D. Silver, "Deep reinforcement learning with double Q-learning", AAAI 2016, doi:10.1609/aaai.v30i1.10295.
10. Z. Wang et al., "Dueling network architectures for deep reinforcement learning", ICML 2016, arXiv:1511.06581.
11. T. Schaul et al., "Prioritized experience replay", ICLR 2016, arXiv:1511.05952.
12. T. P. Lillicrap et al., "Continuous control with deep reinforcement learning", ICLR 2016, arXiv:1509.02971.
13. T. Rashid et al., "QMIX: Monotonic value function factorisation for deep multi-agent reinforcement learning", ICML 2018, arXiv:1803.11485.
14. R. Lowe et al., "Multi-agent actor-critic for mixed cooperative-competitive environments", NeurIPS 2017, arXiv:1706.02275.
15. J. Foerster et al., "Counterfactual multi-agent policy gradients", AAAI 2018, doi:10.1609/aaai.v32i1.11794.
16. ICNIRP, "Guidelines for limiting exposure to electromagnetic fields (100 kHz to 300 GHz)", Health Physics 118(5), 2020, doi:10.1097/HP.0000000000001210.

Supporting evidence:

| Evidence | Path |
|---|---|
| Final validation results | `outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json` |
| Script that produced them | `outputs/mahdrl-final-gap0093-20261225/run_final_100801.py` |
| Final evidence checksums | `outputs/mahdrl-final-gap0093-20261225/SHA256SUMS` |
| Trained checkpoints and logs | `outputs/mahdrl-5hz-final-20261225/trained/`, `training_summary_5hz.json` |
| Ablations (historical) | `outputs/mahdrl-5hz-final-20261225/ablation_99801_99830.json` |
| 30 s physical bound | `outputs/mahdrl-final-precision-20261225/DIAGNOSIS_100601.json` |
| Per-episode re-run and traces | `outputs/mahdrl-final-figures-20261226/` |
| Frozen acceptance audit | `MAHDRL_FINAL_ACCEPTANCE_AUDIT.md`, `MAHDRL_FINAL_STATUS.csv` |
| Results summary with source per value | `delivery/finalization/RESEARCH_RESULTS_SUMMARY.csv` |
| Evidence index | `delivery/finalization/RESEARCH_EVIDENCE_INDEX.csv` |
| Hardware | `PHYSICAL_HARDWARE_VERIFICATION/FINAL_HARDWARE_VERIFICATION_REPORT.md` |
| Consolidation | `MAHDRL_CONSOLIDATION_REPORT.md`, `MAHDRL_EQUIVALENCE_VERIFICATION.md`, `MAHDRL_UNIFIED_ARCHITECTURE.md` |
