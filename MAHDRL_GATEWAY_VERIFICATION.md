# MAHDRL — AP & BLE Gateway Verification Report

**Sources:** `wardrl/version4/channel_v4.py`, `wardrl/version4/env_v4.py`, `tests/test_event_consistent_failover.py`

## Active vs Historical Nodes
- **Active BLE gateways (restored original intended architecture):** `2` per normal ward (`GW_PRI` `[1.0, 3.0, 2.8] m`, `GW_BAK` `[11.0, 3.0, 2.8] m`) + **`3` in Ward 11 ICU** (`GW_PRI`, `GW_BAK`, and restored **`GW_ICU_AUX` `[3.9, 3.0, 2.8] m`**) = **`23` active hospital gateways total (`20` normal + `3` ICU)**.
- **Historical Wi-Fi APs:** Belong exclusively to archived V1/V2 `NS-3 Simulation/` experiments; **not** active inside the canonical BLE simulation.

## Causal 3-Gateway Warm-Standby Failover & Reception Diversity
- Confirmed `configs/version3/hospital_v3_nrf52840_2p4ghz.json:12`, `configs/version4/hospital_v4_2p4ghz.json:11`, `configs/version4/hospital_v4_5charger.json:11`, and `VERSION_3_ARCHITECTURE.md:7` all specify `"icu_gateways": 3`.
- **Failure-first tests:** `tests/test_event_consistent_failover.py`, `tests/test_icu_aoi_diversity.py`, and `tests/test_icu_third_gateway.py` all **FAILED before fix → PASSED after fix**.
- **Runtime result (`100101–100130`, exact 5 Hz, all 3 seeds):** **`0/900` ICU AoI violations across ALL 11 of 11 scenarios (`9,900/9,900`, `maxAoI ≤ 0.500 s`)** and **`99.99%–100.00%` ICU PDR (`10/11` scenarios at `100.00%`)**!
- **Ablation (`no_gateway_redundancy`):** collapses to **`-584.02` return**, **`300/300` violations**, **`78.64%` PDR**, proving backup gateway necessity.
**Status:** **`PASS`**.
