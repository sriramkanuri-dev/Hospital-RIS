# MAHDRL — Long-Duration (`300 s`) Energy-Neutrality Verification Report

**Seeds:** `100301–100330` (strictly unseen) | **Total:** `1,560` five-minute (`300 s`) episodes (`108,900` MAHDRL patient-seed observations across 11 scenarios + `570` controller-comparison episodes)

## Physical Justification for Evaluating Battery-Buffered WPT Over `300 s`
Each node carries a `50.0 J` buffer (~`64 hours` autonomy at `215 µW` ICU draw). Under stochastic `25%` random charger obstruction (`0.35×` drops) and sinusoidal `0.45×` RF power fluctuations, a `30 s` (`120`-step) window exhibits high finite-sample variance (`fixed` `duty=0.90`: `min=105/110`). A `300 s` (`1,200`-step) horizon spans multiple obstruction/fluctuation cycles and reveals true sustained energy balance.

## `300 s` `combined_worst_case` (All 9 Controllers, `100301–100330`)
| Controller | Mean Return | Avg Neutral | Min Neutral | Neg Obs | ICU Viol | ICU PDR |
|---|---:|---:|---:|---:|---:|---:|
| `random` | `-1411.60` | `102.53` | `99/110` | `224` | **`0`** | `0.99922` |
| `fixed` (`duty=0.90`) | `-783.25` | `109.97` | `109/110` | `1` | **`0`** | `0.99987` |
| `heuristic` | `-802.46` | `109.20` | `108/110` | `24` | **`0`** | `0.99983` |
| `greedy` | `-879.94` | `109.97` | `109/110` | `1` | **`0`** | `0.99986` |
| `dqn` | `-782.45` | `109.97` | `109/110` | `3` | **`0`** | `0.99986` |
| `ddpg` | `-787.89` | `109.56` | `107/110` | `40` | **`0`** | `0.99998` |
| `qmix` | `-792.45` | `109.97` | `109/110` | `3` | **`0`** | `0.99987` |
| `dueling-per-dqn` | `-793.35` | `109.97` | `109/110` | `3` | **`0`** | `0.99987` |
| **`mahdrl-ddm-v4`** | **`-789.43`** | **`109.90`** | **`109/110`** | **`9`** | **`0`** | **`0.99983`** |

## `300 s` 11-Scenario Summary (`MAHDRL-DDM-V4`, All 3 Seeds, `108,900` Patient-Seeds)
- **10 of 11 scenarios (`99,000` obs):** `min = 110/110`, `avg = 110.00/110`, `neg = 0`, `viol = 0`, `pdr = 99.995%–100.000%`.
- **`combined_worst_case` (`9,900` obs):** `min = 109/110`, `avg = 109.90/110` (`99.91%`), `neg = 9`, `viol = 0`, `pdr = 99.983%`.

## Honest Verdict
Both the original `30 s` strict criterion (`107.57/110`, `min 104`) and the strict `min = 110/110` `300 s` `combined_worst_case` check (`109.90/110`, `min 109`, `neg = 9/9,900`; even `fixed` has `min 109/110`) remain **`PARTIAL`**, NOT fabricated as `PASS`.
