# MAHDRL — Five-Charger RF WPT Verification Report

**Sources:** `configs/version4/hospital_v4_5charger.json`, `wardrl/version4/channel_v4.py`, `wardrl/version4/energy_ledger_v4.py`

| Parameter | Value | Verification |
|---|---|---|
| Chargers per ward | `5` (distributed overhead bays) | `x = [1.8, 3.9, 6.0, 8.1, 10.2] m`, `y = 3.0 m`, `z = 1.9 m` |
| Operating frequency | `2.40 GHz` | Separate from `2.44 GHz` BLE comm |
| Per-charger EIRP | `4.0 W` | WPC India G.S.R. 45(E) limit |
| Duty bounds | `[0.10, 0.90]` | Enforced in action bounds & projection |
| Rectenna model | Schottky sigmoid (`max=0.72`, `mid=-8 dBm`, `slope=0.35`) | Evaluated on **instantaneous ON-time `p_peak`** (fixed bug; `ratio(0.5/1.0) = 0.500000`) |
| PMU efficiency | `0.90` | Accounted separately in `pmu_loss_j` |
| Battery capacity | `50.0 J` (`1.0 µW` leakage) | Causal storage + explicit `overflow_discarded_j` |
| Aggregate RF exposure | **`0.1904 W/m²` max (`0.1713 W/m²` mean)** | **`52.53×` below ICNIRP `10.0 W/m²`** (note: simplified free-space sum; full SAR/compliance requires certified RF lab testing) |
| Ledger conservation | `max_residual_j = 2.13e-13 J` | `harvest: 4.86e-17 J`, `demand: 7.81e-18 J` |

**Infrastructure disclosure:** Upgraded from 2 chargers/ward (physically capped 6/10 ICU beds at `176 µW < 210 µW`) to 5 distributed chargers/ward. Applied identically to all 9 controllers.
**Status:** **`PASS`** (modeled physics; physical RF lab exposure & rectenna bench test remain `NOT VERIFIED`).
