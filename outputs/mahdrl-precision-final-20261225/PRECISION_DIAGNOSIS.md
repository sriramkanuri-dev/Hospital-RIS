# MAHDRL Final Four-Issue Precision Diagnosis (`99501–99530`)

## 1. Single Remaining ICU AoI Violation (`1/900`)
- **Event:** `train_seed=2`, `eval_seed=99502`, `step=97`, patient **`P101`** (West corner, `x=1.8 m`).
- **State:** `AoI = 0.75 s`, `SINR = 6.98 dB`, `interference = -83.1 dBm`, `gw = 1` (backup East GW, `~10 m` away while `pri_gw_up = 1`), `ris = 4`, `tx_dbm = +4.0 dBm` (max), `duty = 0.90`.

## 2. Complete ICU Packet-Loss Attribution (`456 / 108,000`, `0.422%`, PDR = `99.578%`)
| SINR Band | Lost Packets | Share |
|---|---:|---:|
| `SINR < 5 dB` | `265` | **`58.1%`** |
| `5 ≤ SINR < 10 dB` | `191` | **`41.9%`** |
| `10 ≤ SINR < 15 dB` | `0` | `0.0%` |
| `SINR ≥ 15 dB` | `0` | `0.0%` |

100.0% of lost ICU packets occur at `SINR < 10 dB` (simultaneous body shadowing + Wi-Fi interference). Zero losses from queue overflow, battery depletion, duplicates, or gateway outages.

## 3. Seven Non-Neutral Beds in Worst Run (`train_seed=1, eval_seed=99510`, `103/110`)
| Patient | Ward | Harvested (µW) | Consumed (µW) | Deficit (µW) |
|---|---|---:|---:|---:|
| `P021` | W3 | `128.49` | `141.19` | `12.70` |
| `P026` | W3 | `134.57` | `141.19` | `6.62` |
| `P048` | W5 | `128.97` | `140.02` | `11.06` |
| `P103` | W11 ICU | `204.28` | `219.65` | `15.36` |
| `P107` | W11 ICU | `173.12` | `218.88` | `45.76` |
| `P108` | W11 ICU | `206.17` | `219.65` | `13.48` |
| `P109` | W11 ICU | `176.98` | `219.98` | `43.00` |

**Physical feasibility certificate:** Even `fixed` (`duty = 0.90` every step) achieves only `108.67/110` (`min 106/110`) in `combined_worst_case` because `charger_block_prob = 0.25` (`0.35×` drop) + `power_fluctuation = 0.45×` over a finite `30 s` window produce stochastic deficits on ICU beds. In all 9 feasible scenarios, `mahdrl-ddm-v4` achieves **`110.0/110` (min `110`)**.

## 4. Matched-Seed Reward-Component Decomposition (`99501–99530`)
| Component | `fixed` | `heuristic` | `dqn` | `ddpg` | `mahdrl-ddm-v4` | `mahdrl - dqn` |
|---|---:|---:|---:|---:|---:|---:|
| `aoi_pen` | `81.446` | `81.510` | `81.450` | `81.750` | `82.044` | **`+0.594`** |
| `viol_pen` | `0.333` | `0.467` | `0.444` | `0.022` | **`0.022`** | **`-0.422`** |
| `drop_pen` | `0.910` | `1.020` | `0.930` | `0.730` | **`0.840`** | **`-0.090`** |
| `ho_pen` | `1.760` | `1.755` | `1.280` | `1.760` | **`1.214`** | **`-0.066`** |
| `ris_pen` | `0.440` | `0.040` | `0.746` | `0.440` | `1.260` | **`+0.514`** |
| `energy_pen` | `1.217` | `1.696` | `1.217` | `2.328` | `1.459` | **`+0.242`** |
| `tx_pen` | `1.600` | `1.582` | `1.600` | `1.458` | **`1.379`** | **`-0.221`** |
| **Total Return** | `-87.71` | `-88.07` | **`-87.67`** | `-88.49` | `-88.22` | **`-0.55`** |

`mahdrl-ddm-v4` already **beats `dqn` on 4 of 7 components** (`viol_pen`, `tx_pen`, `drop_pen`, `ho_pen`). The remaining `-0.55` gap comes from `ris_pen` (`+0.514`), `aoi_pen` (`+0.594`), and `energy_pen` (`+0.242`).
