# MAHDRL — Dual-RIS System Verification Report

**Source:** `wardrl/version4/channel_v4.py` | **Config:** `configs/version4/hospital_v4_5charger.json`

| Parameter | Value | Verification |
|---|---|---|
| Active panels | `2` (`RIS_0`, `RIS_1` in Ward 11 ICU) | Instantiated (`self.n_panels = 2`) |
| Elements per panel | `512` (`16 × 32` planar array) | `1,024` total elements |
| Panel centers | `[6.0, 0.1, 2.1] m`, `[6.0, 5.9, 2.1] m` | North & South walls of `12 × 6 × 3 m` ward |
| Operating frequency | `2.44 GHz` (`λ = 0.12295 m`) | Separate from `2.40 GHz` WPT |
| Element spacing | `0.061475 m` (`λ/2`) | Exact half-wavelength |
| Phase quantization | `2-bit` (`{0, π/2, π, 3π/2}`) | `quantize_2bit()` |
| Passive reflection efficiency | `η_r = 0.80` (`≤ 0.85`) | No active amplification |
| Unit-modulus error | **`0.0`** | `max(| |e^{jφ}| - 1 |) = 0.0` |
| Aperture normalization | `1 / √512` | Passive energy causality preserved |
| Analytical codebook | `5` codes (broadside, West, Center, East, split-backup) | Physics-computed conjugate phases (no hardcoded gain lookup) |

**Coherent channel equation:**
`h_eff = h_d + η_r · Σ_p (g_{r2,p}^T diag(e^{j φ_p}) h_{r1,p})`

**Verified behaviors (`tests/test_version4.py`):** unit-modulus constraint, single vs dual RIS toggle, passive non-amplification, coherent superposition, distinct communication/WPT channels, and RIS action sensitivity.
**Status:** **`PASS`** (simulation model; physical RIS panel hardware not connected).
