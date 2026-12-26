# MAHDRL — Read-Only Website & Visualization Audit

**Files inspected (READ-ONLY — zero modifications made):**
- `NS-3 Simulation/web/animation.html`
- `NS-3 Simulation/web/command.html`
- `scripts/start-websites.sh`, `scripts/verify_live_websites.py`

## Audit Findings
| Item | Status | Notes |
|---|---|---|
| Live website HTML/JS files present | **`PASS`** | Both `animation.html` and `command.html` exist under `NS-3 Simulation/web/` |
| Latest `99601–99630` precision results integrated | **`NOT INTEGRATED`** | Website currently reflects earlier `NS-3 Simulation/` historical runs, not the latest `outputs/mahdrl-precision-final-20261225/` JSONs |
| 5-charger distributed layout displayed | **`NEEDS UPDATE`** | Must update charger markers from historical layout to `x=[1.8, 3.9, 6.0, 8.1, 10.2], y=3.0, z=1.9 m` |
| Active BLE gateways vs historical Wi-Fi APs | **`NEEDS UPDATE`** | Label active BLE gateways (`GW_PRI`, `GW_BAK`) clearly distinct from historical Wi-Fi APs |
| Trace-driven vs illustrative animations | **`NEEDS UPDATE`** | Tag illustrative elements explicitly and bind charts to `eval_combined_worst_case_99601_99630.json` & `scenario_robustness_99601_99630.json` |
| Effective ICU rate label (`4.0 Hz` at `dt=0.25 s`) | **`NEEDS UPDATE`** | Sync label with runtime audit finding or align `dt_s=0.20 s` in a future phase |

**Website Correction Checklist (for future integration phase only — not edited now):**
1. Feed `outputs/mahdrl-precision-final-20261225/*.json` & `MAHDRL_PATIENT_VERIFICATION.csv` to `command.html`.
2. Render exact coordinates for `11` wards, `110` beds, `2` RIS panels (`1,024` elem), `5` RF chargers/ward, and `2` BLE gateways/ward.
3. Add explicit provenance badge (`Simulation` vs `Emulation` vs `Hardware: NOT VERIFIED`).
4. Preserve historical V1/V2 Wi-Fi replay behind a clearly labeled "Historical Archive" tab.
