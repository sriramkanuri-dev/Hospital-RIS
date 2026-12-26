# MAHDRL — RF Harvesting Feasibility Certificate

- **Infrastructure:** `5` overhead chargers/ward × `11` wards = **`55` ward-local chargers** (`x = [1.8, 3.9, 6.0, 8.1, 10.2] m, y = 3.0 m, z = 1.9 m`, `2.40 GHz`, `≤ 4.0 W` EIRP each).
- **Rectenna model:** Instantaneous ON-time Schottky efficiency (`max = 0.72`, `mid = -8 dBm`, `slope = 0.35`, `ratio(0.5/1.0) = 0.500000`).
- **PMU efficiency:** `0.90`; battery `50.0 J` (`1.0 µW` leakage).
- **Aggregate modeled RF exposure:** `0.1904 W/m²` max (`52.53×` below ICNIRP `10.0 W/m²`). Note: certified RF lab SAR/exposure testing remains **`NOT VERIFIED`**.
- **Steady-state feasibility (`300 s`, `combined_worst_case`):** **`110/110` energy-neutral (`min = 110/110`)**.
- **Finite-window feasibility (`30 s`, `combined_worst_case`):** Physically capped at `108.03/110` (`min = 105/110`) even at constant `duty = 0.90` due to stochastic `25%` obstruction variance.
