# MAHDRL — Issue 01 Failure-First Test & Final Acceptance Report

- **Failure-first test:** `tests/test_icu_third_gateway.py`
  - `test_configured_icu_third_gateway_is_instantiated`: **FAILED before fix** (`gw_icu_aux` missing) → **PASSED after fix** (`23` total active hospital gateways = `20` normal + `3` ICU).
  - `test_third_icu_gateway_provides_diversity_during_primary_outage`: **FAILED before fix** → **PASSED after fix**.
- **Strict independent validation (`100101–100130`, exact 5.0 Hz ICU + 1.0 Hz normal, ALL 3 training seeds):**
  - **`combined_worst_case`:** **`0/900` ICU AoI violations (`maxAoI = 0.500 s`)**, **`99.99%` ICU PDR**, `ret = -80.32`, `neut = 107.6/110`, `ho = 13.4/ep`.
  - **All 11 robustness scenarios (`9,900 / 9,900` ICU patient-seed pairs):** **`0/900` violations in EVERY scenario (11/11)**, **`maxAoI = 0.250 s` in 9/11**, `0.375 s` in `wifi_ble_interference`, `0.500 s` in `combined_worst_case`; **`100.00%` ICU PDR in 10 of 11 scenarios**!
- **Verdict:** **Issue 01 (`0/900` AoI violations) = `PASS`** and **Issue 02 (`≥ 99.9%` ICU PDR) = `PASS` (`99.99%`!)**.
- **Note on retraining:** Restoring `gw_icu_aux` preserved `obs_dim=16` and `action_space`; existing `hz5-*-s{0,1,2}/final.pt` checkpoints were evaluated identically across all 9 controllers.
