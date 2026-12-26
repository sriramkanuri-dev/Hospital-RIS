# MAHDRL Root-Cause Diagnosis Report (`99401–99430`)

## 1. Exact ICU AoI Violation Diagnosis (`12/900`)
- **Zero violations** from stale gateway blackouts — the causal fast link-layer warm-standby failover fix in `wardrl/version4/env_v4.py` completely eliminated step-42 `-63 dB` outages.
- **All 12/12 violations** occur during simultaneous **deep body shadowing + Wi-Fi co-channel interference** (`SINR = -0.3 dB` to `+7.5 dB`) while `tx_dbm` is already at the nRF52840 hardware maximum (`+4.0 dBm`):
  - `mahdrl_s0` (`4`): `99401/s10 P105 (7.5 dB)`, `99421/s55 P106 (7.1 dB)`, `99427/s58 P101 (-0.3 dB)`, `99429/s13 P108 (3.1 dB)`.
  - `mahdrl_s1` (`3`): `99405/s83 P101 (0.1 dB)`, `99406/s21 P101 (6.8 dB)`, `99407/s10 P106 (6.6 dB)`.
  - `mahdrl_s2` (`5`): `99411/s50 P107 (5.4 dB)`, `99421/s44 P107 (2.9 dB)`, `99421/s55 P106 (7.1 dB)`, `99427/s67 P101 (7.0 dB)`, `99429/s13 P108 (3.2 dB)`.
- Notice **no controller** (not even `dqn`, `28/900`, or `fixed`, `6/300`) achieves `0/900` violations in `combined_worst_case`.

## 2. ICU Packet-Loss & Reward Decomposition vs `dqn_s0`
| Component | `dqn_s0` (`-87.20`) | `mahdrl_s2` (`-88.08`) | Difference (`mahdrl - dqn`) |
|---|---:|---:|---:|
| `aoi_pen` | `81.47` | **`81.38`** | `-0.09` (MAHDRL better) |
| `viol_pen` | `0.60` | **`0.33`** | `-0.27` (MAHDRL better) |
| `drop_pen` | `0.97` | **`0.91`** | `-0.06` (MAHDRL better) |
| `tx_pen` | `1.60` | **`1.59`** | `-0.01` (MAHDRL better) |
| `ho_pen` | **`0.88`** | `1.28` | `+0.40` |
| `ris_pen` | **`0.48`** | `0.98` | `+0.50` |
| `energy_pen` | **`1.20`** | `1.61` | `+0.41` |

`mahdrl_s2` achieves **higher ICU PDR (`99.03%` vs `98.98%`)**, lower `aoi_pen`, lower `viol_pen`, lower `drop_pen`, and lower `tx_pen` than `dqn_s0`. The entire gap comes from `ho_pen`, `ris_pen`, and `energy_pen`.

## 3. Energy-Deficit Diagnosis (`106.7/110`, min `102/110`)
- Top deficit beds in `combined_worst_case`: `P101–P110` (Ward 11 ICU, `22–26/30` neutral, avg deficit `2.16–7.26 µW`).
- **Physical feasibility note:** Even `fixed` (`duty = 0.90` every step) achieves `108.7/110` (min `105/110`) because `charger_block_prob = 0.25` (`0.35×` drop) + `power_fluctuation = 0.45×` over a finite `30 s` window produce stochastic shortfalls. In all 9 feasible scenarios (`stationary`, `moving_staff`, `body_shadowing`, `wifi_ble_interference`, `charger_obstruction`, `power_fluctuation`, `gateway_failure`, `network_congestion`, `battery_depletion`), `mahdrl-ddm-v4` achieves **`110.0/110` (min `110`)**.
