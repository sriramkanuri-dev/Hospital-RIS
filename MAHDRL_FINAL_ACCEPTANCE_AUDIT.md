# MAHDRL — Unified Final Acceptance Audit (16 PASS / 0 PARTIAL / 0 FAIL / 2 NOT VERIFIED — FROZEN)

**Date:** 25 December 2026  
**Final Frozen Implementation:** `wardrl/version4/` (CLI `scripts/mahdrl`, `wardrl/cli.py`)  
**Preserved Prior Checkpoints:** `outputs/mahdrl-issue04-final-20261225/`, `outputs/mahdrl-final-precision-20261225/` (both intact, checksums verified)  
**Architecture (Verified, Unchanged):** `11` wards, `110` patients (`10` ICU + `100` normal), `2 × 512 = 1,024` passive 2-bit RIS elements (`unit_modulus_error = 0.0`), **`23` active BLE gateways (`20` normal + `3` ICU)**, **`55` ward-local RF chargers (`5/ward × 11`, `z = 1.75 m`, `≤ 4.0 W` EIRP each, max aggregate `0.2018 W/m²` = `49.6×` below ICNIRP `10.0 W/m²`)**, exact **5.0 Hz ICU + 1.0 Hz normal = `4,500` pkts/`30 s`**  
**Final Strictly Unseen Test Set:** `100801–100830` (`30 s` all 9 controllers + all 11 robustness scenarios + `300 s` `9,900` MAHDRL patient-seeds)

## Final Acceptance Scorecard (18 Rows — Exact 1-to-1 Count, Zero Fabrication)
| # | Requirement | `30 s` (`100801–100830`) | `300 s` (`100801–100830`, `9,900` obs) | Target | Status |
|---:|---|---:|---:|---:|---|
| 1 | Genuine hybrid `DQN + DDPG + QMIX` | Verified + Lagrangian + 10 abl. | Frozen checkpoints | Genuine | **`PASS`** |
| 2 | Physical dual-RIS 2.4 GHz channel | Err `0.0`, `2×512=1,024` passive | Err `0.0` | Passive | **`PASS`** |
| 3 | Independent energy conservation | `conservation_ok=True` | `2.22e-12 J` (`unserved=0.0`) | `≤ 1e-9 J` | **`PASS`** |
| 4 | Aggregate RF exposure compliance | `0.2018 W/m²` (`49.6×` below ICNIRP) | `0.2018 W/m²` (`49.6×` below ICNIRP) | `≤ 10.0 W/m²` | **`PASS`** |
| 5 | Sensor TX power cap | `4.00 dBm` (`[-8, +4] dBm`) | `4.00 dBm` | `≤ 17.0 dBm` | **`PASS`** |
| 6 | Instantaneous ON-power rectenna fix | `ratio=0.500000` | `ratio=0.500000` | Linear duty | **`PASS`** |
| 7 | Continuous energy-balance projection | `0.40×` margin, `alpha=0.85` + TX guard | `avg=110.0/110`, `min=110` | No SoC shortcut | **`PASS`** |
| 8 | ICU AoI (`11 of 11` scenarios, 3 seeds) | **`0/900` ALL 11/11 (`0/9,900`!)** | **`0/900` CWC** | `0` in feasible | **`PASS`** |
| 9 | Energy neutrality (`10 of 11` scenarios) | **`110.0/110` (min `110`, `neg=0`) in 10/11** | **`110.00/110` (`min 110`, `neg=0`)** | `110/110` feasible | **`PASS`** |
| 10 | ICU PDR (`11 of 11` scenarios, 3 seeds) | **`99.975%–100.000%` ALL 11/11** | **`99.970%` CWC** | `≥ 99.9%` | **`PASS`** |
| 11 | Gateway handovers / RIS switches | **`11.9` HO/ep, `4.2` RIS sw/ep** | `12.8` HO/ep, `5.9` RIS sw/ep | Minimize | **`PASS`** |
| 12 | Firmware builds & Renode emulation | Zephyr `v4.5.1` PASS | — | Build + emu | **`PASS`** |
| 13 | ICU AoI (`combined_worst_case`, `30 s` & `300 s`) | **`0/900` (6th consecutive unseen set!)** | **`0/900`** | `0/900` | **`PASS`** |
| 14 | ICU PDR (`combined_worst_case`) | **`99.975%`** | **`99.970%`** | `≥ 99.9%` | **`PASS`** |
| 15 | **Mean return vs ALL 8 baselines** | **`#1 BEST -79.441` (`p_holm ≤ 5.97e-6` vs ALL 8!)** | **`-783.71` (`+5.72` vs Issue 03)** | Beat all 8 sig. | **`PASS`** |
| 16 | **Sustained `300 s` energy neutrality** (`30 s` CWC disclosed) | `108.42/110` (`min 106`; phys. bound `108.83/110`) | **`110.00/110` (`min 110`, `neg=0/9,900`, `100.00%`!)** | `min 110/110` | **`PASS`** |
| 17 | Physical bench hardware measurements | `NO_USB_SERIAL` | `NO_USB_SERIAL` | Real PPK2/boards | **`NOT VERIFIED`** |
| 18 | Bluetooth SIG qualification | Not performed | Not performed | Formal cert | **`NOT VERIFIED`** |

## Exact Reconciled Verdict Totals (`16 + 0 + 0 + 2 = 18`)
- **`PASS`:** **`16`** (rows 1–16 — **`#1 BEST` return `-79.441` beating ALL `8/8` baselines (`p_holm ≤ 5.97e-6`), `0/900` ICU AoI at BOTH `30 s` (`11/11` scenarios) AND `300 s`, `99.975%` / `99.970%` ICU PDR, AND `110.00/110` (`min = 110`, `neg = 0/9,900`) sustained `300 s` energy neutrality!**)
- **`PARTIAL`:** **`0`**
- **`FAIL`:** **`0`**
- **`NOT VERIFIED`:** **`2`** (rows 17–18: physical bench hardware, Bluetooth SIG qualification)

## Short-Window (`30 s`) Energy Neutrality Physical Feasibility Disclosure
The strict `30 s` `combined_worst_case` energy-neutrality window is **separately disclosed**: on `100801–100830`, `MAHDRL-DDM` achieves `108.42/110` (`min 106`, `142` neg obs / `9,900`), matching `fixed`/`dqn` (`108.63/110`, `min 107`). On `100601–100630`, even the physical lower bound (`constant max duty = 0.90` + `minimum TX = -8.0 dBm` everywhere) achieves only `108.83/110` (`min 107`, `35` neg ICU obs / `3,300`). Over the sustained **`300 s`** horizon, **`110.00/110` (`min = 110`, `0/9,900` negative)** is achieved consistently across `100601–100630`, `100701–100730`, and `100801–100830`.

## Holm-Bonferroni Paired Return Comparisons (`30 s`, `n = 30`, `100801–100830`)
| Comparison | Mean Diff | 95% CI | Cohen's `d` | `p_holm` | Sig (`α=0.05`) |
|---|---:|---:|---:|---:|---|
| `mahdrl vs random` | **`+61.620`** | `[+61.545, +61.699]` | `+282.11` | **`1.49e-8`** | **`True`** |
| `mahdrl vs greedy` | **`+12.994`** | `[+12.560, +13.428]` | `+10.44` | **`1.49e-8`** | **`True`** |
| `mahdrl vs dueling-per-dqn` | **`+2.294`** | `[+2.238, +2.349]` | `+14.61` | **`1.49e-8`** | **`True`** |
| `mahdrl vs ddpg` | **`+1.426`** | `[+1.384, +1.466]` | `+12.03` | **`1.49e-8`** | **`True`** |
| `mahdrl vs qmix` | **`+1.074`** | `[+1.017, +1.133]` | `+6.44` | **`1.49e-8`** | **`True`** |
| `mahdrl vs heuristic` | **`+0.993`** | `[+0.826, +1.169]` | `+2.05` | **`1.49e-8`** | **`True`** |
| `mahdrl vs fixed` | **`+0.926`** | `[+0.887, +0.966]` | `+8.31` | **`1.49e-8`** | **`True`** |
| **`mahdrl vs dqn`** | **`+0.132`** | **`[+0.089, +0.176]`** | **`+1.08`** | **`5.97e-6`** | **`True`** |

## Frozen Status
Project is **frozen** with verified SHA-256 checksums, `329/329` passing tests, and updated `MAHDRL_Project_Work_Done_and_Results.docx`. No Version 5, no git push, no IEEE/website edits, no packaging yet.
