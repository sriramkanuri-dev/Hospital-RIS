# MAHDRL — Issue 03 Physical RF Energy Feasibility Certificate

**Reference:** `outputs/mahdrl-energy-300s-final-20261225/REMAINING_300S_DEFICITS.csv` (`100301–100330`, `300 s`, exact `5.0 Hz` ICU + `1.0 Hz` normal, `23` GWs, `55` chargers)

## 1. Exact Root Cause of All 9 MAHDRL + 1 Fixed `300 s` Deficits
All 9 MAHDRL negative-energy rows across `9,900` patient-seed observations collapse to just **3 patient-seed draws × 3 training seeds**:
1. **`P110` (`100323`, `min_chg_dist = 2.024 m`):**
   - `fixed` (`duty = 0.9000`, `0 dBm`, `tx = 81.86 µW`): `harv = 227.57 µW`, `cons = 232.64 µW`, **`deficit = 5.07 µW` (`1.52 mJ`)**.
   - `mahdrl` (`s0/s1/s2`, `duty = 0.895`, `tx = 90.8–94.2 µW`): **`deficit = 15.74–18.81 µW`**.
2. **`P109` (`100321`, `min_chg_dist = 1.904 m`):**
   - `mahdrl` (`s0/s1/s2`, `tx = 90.3–94.2 µW`): **`deficit = 6.80–9.95 µW`** (strictly controller-induced `+4 dBm` excess TX power!).
3. **`P102` (`100324`, `min_chg_dist = 1.463 m`):**
   - `mahdrl` (`s0/s1/s2`, `tx = 90.9–94.2 µW`): **`deficit = 0.18–3.18 µW`** (strictly controller-induced `+4 dBm` excess TX power!).

## 2. Two-Part Diagnosis
- **`6/9` MAHDRL deficits (`P102`, `P109`) + `10.7–13.7 µW` of `P110`:** **Controller-induced** excess TX power (`90.3–94.2 µW` vs `81.9 µW`) caused by the legacy `+4 dBm` ICU safeguard (`sinr_min_db < 25 dB`) that was tuned for 2 gateways before the 3rd ICU gateway was restored.
- **Remaining `5.07 µW` (`2.2%`) on `P110` (`100323`):** **Genuine physical RF coverage limitation** under the current `55`-charger geometry (`z = 1.9 m`, `y = 3.0 m` centerline, `duty ≤ 0.90`, `EIRP ≤ 4.0 W`). **Cannot** be eliminated by *any* controller without changing either charger mounting height/placement or TX/EIRP limits.

## 3. Proposed Smallest Physically Justified Correction (Awaiting Approval)
1. **Controller fix (zero infrastructure change):** Relax the ICU `+4 dBm` safeguard threshold from `25 dB` → `14 dB` (safe with all 3 ICU gateways active), saving **`~12 µW`** and eliminating `P102`/`P109` deficits plus reducing `tx_pen`.
2. **Smallest infrastructure option (requires approval; keeps exact `55` chargers, `≤ 4.0 W` EIRP, ICNIRP-compliant):** Adjust overhead charger mounting height from `z = 1.90 m` to **`z = 1.75 m`** (`0.85 m` above bed plane `0.90 m`) to close the `5.07 µW` (`2.2%`) edge-row shortfall on `P110` with realistic margin while remaining well below ICNIRP `10.0 W/m²`.

**Status:** Frozen and awaiting user approval before modifying charger height or launching `100401–100430` validation.
