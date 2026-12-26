# MAHDRL Unified Architecture

**MAHDRL: Multi-Agent Hybrid Deep Reinforcement Learning for RIS-Assisted Energy-Efficient Hospital Monitoring**

There is one active MAHDRL system. Earlier development stages are internal history
(see `MAHDRL_HISTORICAL_EVIDENCE_INDEX.md`); none of them is a selectable version.

## 1. How the code is organised

| Layer | Location | Role |
|---|---|---|
| Public interface | `wardrl/mahdrl/` | Version-independent modules, names and defaults. Use this. |
| Frozen implementation | `wardrl/version4/` | The simulation and controller code that produced the final results. Kept in place, unchanged, because part of it is checksum-recorded in `outputs/mahdrl-final-gap0093-20261225/SHA256SUMS`, the checkpoints were trained against it, and 34 reproduction scripts and 15 test files import it. |
| Canonical configuration | `configs/mahdrl/hospital.json` | The final evaluated configuration (`configs/version4/hospital_v4_5charger.json`) with only its `version`/`name` labels changed. |
| Frozen checkpoints | `outputs/mahdrl-5hz-final-20261225/trained/` | 15 trained runs (5 algorithms x 3 seeds), read-only. |
| Frozen final evidence | `outputs/mahdrl-final-gap0093-20261225/` | Final validation on unseen seeds 100801-100830, figures, checksums. |
| Command line | `scripts/mahdrl` -> `wardrl/cli.py` | `doctor`, `simulate`, `evaluate`, `compare`, `train`, `test`, `plot`, `report`. |

The public modules re-export the frozen classes under version-free names; they add no
new simulation or learning code. `HospitalEnv` is a subclass of the frozen environment
whose only difference is the default configuration path. Evaluation, statistics and
training reproduce the final-study scripts as library functions that write only to a
new folder.

## 2. Module map

| Concern | Public module | Frozen implementation |
|---|---|---|
| Hospital environment | `wardrl.mahdrl.environment` (`HospitalEnv`, `make_env`, `SCENARIOS`) | `env_v4.HospitalV4Env` |
| Patient mobility and disturbances | `wardrl.mahdrl.mobility` | `env_v4.scenario_params`, `DualRISChannelModelV4.step(mobility_std_m=...)` |
| Network communication | `wardrl.mahdrl.network` | channel -> BLE link -> server AoI |
| BLE simulation | `wardrl.mahdrl.ble` (`BLELinkLayer`) | `ble_link_v4.BLELinkLayerV4` |
| Gateway management | `wardrl.mahdrl.gateways` | `channel_v4` geometry, `env_v4.step` failover and ICU diversity |
| RIS channel modelling | `wardrl.mahdrl.ris` (`DualRISChannelModel`) | `channel_v4.DualRISChannelModelV4` |
| RF energy harvesting | `wardrl.mahdrl.harvesting` | `energy_ledger_v4.rectenna_efficiency_from_power_w`, charger geometry in `channel_v4` |
| Battery and energy accounting | `wardrl.mahdrl.energy` (`EnergyLedger`) | `energy_ledger_v4.IndependentEnergyLedgerV4` |
| DQN discrete decisions | `wardrl.mahdrl.dqn` (`DQNAgent`, `DuelingPERDQNAgent`) | `mahdrl_ddm_v4` |
| DDPG continuous control | `wardrl.mahdrl.ddpg` (`DDPGAgent`) | `mahdrl_ddm_v4` |
| QMIX coordination | `wardrl.mahdrl.qmix` (`QMIXAgent`, `SoftmaxQMixer`) | `mahdrl_ddm_v4` |
| MAHDRL hybrid controller | `wardrl.mahdrl.hybrid` (`MAHDRLDDMAgent`, `ABLATIONS`) | `mahdrl_ddm_v4.MAHDRLDDMV4Agent` |
| Baseline controllers | `wardrl.mahdrl.baselines` | `mahdrl_ddm_v4` |
| Controller registry, checkpoints | `wardrl.mahdrl.checkpoints` | final-validation `build_agent` |
| Training | `wardrl.mahdrl.training` | `outputs/mahdrl-5hz-final-20261225/run_5hz_final.py` (`train_worker`) |
| Evaluation | `wardrl.mahdrl.evaluation` | `outputs/mahdrl-final-gap0093-20261225/run_final_100801.py` |
| Statistical analysis | `wardrl.mahdrl.statistics` | same script (`paired_stats`, Holm-Bonferroni) |
| Visualisation | `wardrl.mahdrl.visualization` | new figures into a chosen folder; frozen figures are never regenerated in place |

## 3. Hospital architecture (asserted by `verify_topology` and `mahdrl doctor`)

| Element | Value |
|---|---|
| Wards | 11 (10 normal wards, ward 11 is the ICU) |
| Patients | 110 = 100 normal + 10 ICU, 10 beds per ward |
| Gateways | 23 BLE gateways: 2 per normal ward (primary and backup on opposite ceiling corners) + 3 in the ICU (adds a warm-standby gateway at 3.9, 3.0, 2.8 m) |
| RIS | 2 passive panels in the ICU (north and south walls), 16 x 32 = 512 elements each, 2-bit phases, 5-code analytical codebook, reflection efficiency 0.80 |
| RF chargers | 55 = 5 per ward x 11, 2.4 GHz, 4 W EIRP each, 1.75 m high, duty 0.10-0.90 |
| Radio | BLE 5.3, nRF52840 class, 2.44 GHz, 1 Mbit/s, 64-byte packets, 50 ms connection interval, 3 retries, AFH over 37 channels |
| Traffic | Exactly 5 Hz per ICU patient and 1 Hz per normal patient: 1,500 + 3,000 = 4,500 packets per 30 s |
| Sensor TX power | Action range -8 to +4 dBm; the environment also clamps to the 17 dBm regulatory cap |
| Battery | 50 J initial and capacity, 1 uW leakage |
| Decision step | 0.25 s |

## 4. Agents, actions and reward

Each ward is one agent with a 16-value observation.

* **Discrete action (DQN layer):** one of 10 = 5 RIS codes x 2 gateway modes, masked by
  `feasible_action_mask`.
* **Continuous action (DDPG layer):** charging duty cycle in [0.10, 0.90] and sensor TX
  power in [-8, +4] dBm.
* **Coordination (QMIX layer):** a monotonic, state-conditioned softmax mixer combines
  the 11 per-ward Q-values.
* **MAHDRL-DDM** couples all three, adds Lagrangian multipliers for ICU-violation and
  energy-deficit constraints, a continuous energy-balance projection on the duty cycle
  and the final normal-ward and ICU TX safeguards. The final evaluated setting is
  `energy_projection=True, use_lagrangian=True`.

Per-step reward (unchanged, `env_v4.step`):

```
reward = -( 0.5 * mean AoI(all) + 1.5 * mean AoI(ICU)
          + 2.0 * (ICU patients with AoI > 0.5 s)
          + 0.8 * dropped / attempted
          + 0.08 * gateway handovers + 0.02 * RIS switches
          + 0.35 * mean(max(0, consumption - harvest) / 500 uW)
          + 0.02 * mean normalised TX power )
```

## 5. Controller configurations (9) and scenarios (11)

Controllers: `random`, `fixed`, `heuristic`, `greedy` (no learning) and `dqn`, `ddpg`,
`qmix`, `dueling-per-dqn`, `mahdrl-ddm` (learned, 3 training seeds each). The checkpoint
folders keep their historical name `hz5-mahdrl-ddm-v4-s<seed>`; `mahdrl-ddm-v4` is
accepted as an alias.

Scenarios: `stationary`, `moving_staff`, `body_shadowing`, `wifi_ble_interference`,
`charger_obstruction`, `power_fluctuation`, `gateway_failure`, `network_congestion`,
`changing_positions`, `battery_depletion`, `combined_worst_case`.

Ablations (10, `wardrl.mahdrl.ABLATIONS`): full model, without Lagrangian, without energy
projection, DQN without DDPG, DDPG without adaptive discrete layer, hybrid without QMIX,
single RIS, fixed RIS, fixed charging, no gateway redundancy.

## 6. Evidence classes

All final results are **Python physics-grounded simulation**. The three-way BLE
cross-check (native ns-3 3.44, standalone C++17 and Python) was done for the earlier
stage C link-layer model (`wardrl/version3/ble_ll.py`), not for the final
`ble_link_v4.py`. Firmware is compiled (Zephyr, nRF Connect SDK, ESP32 Arduino) and
emulated in Renode. Physical bench measurements and Bluetooth SIG qualification are
**not verified**.
