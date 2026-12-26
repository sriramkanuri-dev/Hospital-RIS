# MAHDRL — ICU AoI Root-Cause Report (Issue 01, Exact 5 Hz, `99901–99930`)

## All 6 Historical ICU AoI Violations (`ICU_AOI_VIOLATION_TRACES.csv`)
| # | Train Seed | Eval Seed | Step (`t_s`) | Patient | AoI (s) | `pri_gw_up` | `gw_mode` | `ris` | `sinr_db` | **`alt_sinr_db`** | `inter_dbm` | `tx_dbm` | Root Cause |
|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 1 | `0` | `99922` | `43` (`11.00`) | `P101` | `0.750` | `0` | `1` | `2` | `6.26` | `-67.82` | `-82.20` | `4.0` | Backup-only (`pri` down) + deep Wi-Fi fade (`9.4 m` West→East) |
| 2 | `1` | `99922` | `19` (`5.00`) | `P105` | `0.750` | **`1`** | `0` | `2` | **`6.19`** | **`+35.84`** | `-81.35` | `4.0` | **Single-GW lock** while backup GW has **`+29.65 dB`** higher SINR |
| 3 | `1` | `99927` | `6` (`1.75`) | `P103` | `0.625` | **`1`** | `0` | `2` | **`1.80`** | **`+21.73`** | `-81.54` | `4.0` | **Single-GW lock** while backup GW has **`+19.93 dB`** higher SINR |
| 4 | `2` | `99908` | `47` (`12.00`) | `P101` | `0.750` | `0` | `1` | `1` | `3.53` | `-66.21` | `-83.81` | `4.0` | Backup-only (`pri` down) + deep Wi-Fi fade (`9.4 m` West→East) |
| 5 | `2` | `99922` | `19` (`5.00`) | `P105` | `0.750` | **`1`** | `0` | `1` | **`6.11`** | **`+35.84`** | `-81.35` | `4.0` | **Single-GW lock** while backup GW has **`+29.73 dB`** higher SINR |
| 6 | `2` | `99922` | `43` (`11.00`) | `P101` | `0.750` | `0` | `1` | `1` | `6.26` | `-67.82` | `-82.20` | `4.0` | Backup-only (`pri` down) + deep Wi-Fi fade (`9.4 m` West→East) |

## Key Finding
- **50% (`3/6`)** of all violations occur while **both** gateways are UP, because the single ward-level gateway lock ignores a `+20` to `+30 dB` stronger warm-standby gateway link on the exact same packet transmission.
- **50% (`3/6`)** occur on `P101` (far West bed, `x = 1.8 m`) during a **primary gateway outage** (`pri_gw_up = 0`), transmitting `9.4 m` to the East backup gateway under `-82.2` to `-83.8 dBm` Wi-Fi interference at max hardware TX power (`+4.0 dBm`).
