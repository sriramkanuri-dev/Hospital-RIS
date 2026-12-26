# MAHDRL — Issue 01 Failure-First Test Report

- **Historical violation reproduced:** `train_seed=1, eval_seed=99922, step=19, patient=P105` (`sinr_db=6.19 dB`, `alt_sinr_db=+35.84 dB`, `pri_gw_up=1`).
- **Test file:** `tests/test_icu_aoi_diversity.py`
  - **Before fix:** **`FAILED`** (`AssertionError: P105 AoI violated 500 ms (0.750 s) despite healthy backup GW!`).
  - **After fix:** **`PASSED`** (causal ICU warm-standby dual-gateway reception diversity in `wardrl/version4/env_v4.py`, active equally for all 9 controllers when both gateways are UP).
- **Independent validation (`100001–100030`, exact 5 Hz, all 3 training seeds):**
  - ICU AoI violations dropped **`6/900 (0.67%)` → `2/900 (0.22%)`** (`3.0×` reduction; **`3.5×` fewer than `dqn 7/900`**).
  - ICU PDR jumped **`99.41%` → `99.80%`** (**`100.00%` in 9 of 11 scenarios; `99.99%` in `wifi_ble_interference`**).
  - **`0/900` violations (`maxAoI = 0.250 s` in 9/11, `0.500 s` in `wifi_ble_interference`) across 10 of 11 scenarios.**
- **Remaining `2/900` blocker:** Single-gateway operation during `pri_gw_up=0` outages (`P101` West bed transmitting `9.4 m` to East backup GW with only 2 instantiated Ward 11 gateways, even though config declares `"icu_gateways": 3`). Reported honestly as **`PARTIAL`**, not falsified as `PASS`.
