# MAHDRL — ICU 3-Gateway Instantiation Report

| Gateway ID | Ward | Coordinates `(x, y, z)` m | Role | Total Active Count |
|---|---|---|---|---:|
| `GW_PRI` (×11) | `W01–W11` | `[1.0, 3.0, 2.8]` | Primary BLE 5.3 AFH | `11` |
| `GW_BAK` (×11) | `W01–W11` | `[11.0, 3.0, 2.8]` | Backup warm-standby | `11` |
| **`GW_ICU_AUX` (×1)** | **`W11` ICU** | **`[3.9, 3.0, 2.8]`** | **Restored 3rd ICU warm-standby** | **`1`** |
| **Total Hospital** | **`11` wards** | — | **`20` normal + `3` ICU** | **`23`** |

Causal multi-gateway reception diversity in `wardrl/version4/env_v4.py` selects the strongest link across all active UP Ward 11 gateways (applies equally to all 9 controllers; zero future leakage; `obs_dim=16` and `action_space` preserved).
