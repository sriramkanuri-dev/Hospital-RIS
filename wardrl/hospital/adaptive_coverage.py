"""Adaptive, uncertainty-aware dual-RIS coverage protection with hysteresis.

Replaces reliance on a single static RSSI threshold with a physically justified,
weakest-patient (minimax) coverage guard that adapts its required margin to:

* base thermal/sensitivity + shadowing uncertainty margin (default ``-78.0 dBm``),
* observed per-ward MAC failure / packet-drop rate (adds up to ``+4.0 dB``),
* observed worst-patient freshness risk (``max_aoi_s > 0.25 s`` adds up to ``+4.0 dB``),
* hysteresis (``hysteresis_db``) to avoid unnecessary RIS switching when the
  current code remains healthy.

Always retains multiple feasible RIS actions whenever the channel allows,
evaluates both ICU RIS panels jointly via ``radio.communication(code)``, and
falls back to ``radio.coverage_code()`` during emergency recovery.
Hardware-independent (zero chipset dependencies).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class AdaptiveCoverageDecision:
    code: int
    n_feasible: int
    effective_min_rssi_dbm: float
    intervened: bool
    fallback_used: bool
    reason: str


class AdaptiveCoverageGuard:
    """Per-ward adaptive joint-RIS coverage protector."""

    def __init__(
        self,
        radio,
        sensor_power_w: float | None = None,
        base_min_rssi_dbm: float = -78.0,
        hysteresis_db: float = 1.5,
        emergency_aoi_s: float = 0.30,
        mac_fail_gain_db: float = 4.0,
        aoi_risk_gain_db: float = 4.0,
        mode: str | None = None,
    ):
        self.radio = radio
        self.base_min_rssi_dbm = float(base_min_rssi_dbm)
        self.hysteresis_db = float(hysteresis_db)
        self.emergency_aoi_s = float(emergency_aoi_s)
        self.mac_fail_gain_db = float(mac_fail_gain_db)
        self.aoi_risk_gain_db = float(aoi_risk_gain_db)
        self.coverage_code = int(radio.coverage_code(mode))
        p_tx = float(radio.config.sensor_power_w if sensor_power_w is None else sensor_power_w)

        # Precompute exact weakest-patient best-AP RSSI (dBm) for every RIS code
        # using joint dual-RIS + blocked direct complex superposition.
        self.min_rssi_by_code = np.empty(len(radio.codebook), dtype=np.float64)
        for k in range(len(radio.codebook)):
            gains = np.abs(radio.communication(k, mode)) ** 2
            best_rx_w = float(np.min(np.max(gains, axis=1)) * p_tx)
            self.min_rssi_by_code[k] = 10.0 * np.log10(max(best_rx_w, 1e-30) * 1e3)

        self.current_code: int | None = None
        self.total_checks = 0
        self.total_interventions = 0
        self.total_fallbacks = 0

    def effective_threshold(self, mac_fail_rate: float = 0.0, max_aoi_s: float = 0.0) -> float:
        """Compute uncertainty-aware minimum RSSI floor (dBm)."""
        fail_term = self.mac_fail_gain_db * float(np.clip(mac_fail_rate, 0.0, 1.0))
        if max_aoi_s <= 0.25:
            aoi_term = 0.0
        else:
            frac = float(np.clip((max_aoi_s - 0.25) / 0.25, 0.0, 1.0))
            aoi_term = self.aoi_risk_gain_db * frac
        return self.base_min_rssi_dbm + fail_term + aoi_term

    def feasible_codes(self, mac_fail_rate: float = 0.0, max_aoi_s: float = 0.0) -> list[int]:
        """Return all codes whose weakest-patient RSSI meets the adaptive threshold."""
        thresh = self.effective_threshold(mac_fail_rate, max_aoi_s)
        safe = [int(k) for k, val in enumerate(self.min_rssi_by_code) if val >= thresh]
        return safe if safe else [self.coverage_code]

    def reset(self):
        self.current_code = None

    def guard(
        self,
        proposed_code: int,
        ref_code: int | None = None,
        mac_fail_rate: float = 0.0,
        max_aoi_s: float = 0.0,
    ) -> AdaptiveCoverageDecision:
        self.total_checks += 1
        n_codes = len(self.min_rssi_by_code)
        prop = int(proposed_code) % n_codes
        thresh = self.effective_threshold(mac_fail_rate, max_aoi_s)
        feasible = self.feasible_codes(mac_fail_rate, max_aoi_s)

        # 1. Emergency recovery: freshness danger -> max-min coverage_code()
        if max_aoi_s >= self.emergency_aoi_s and prop != self.coverage_code:
            self.total_interventions += 1
            self.total_fallbacks += 1
            self.current_code = self.coverage_code
            return AdaptiveCoverageDecision(
                code=self.coverage_code,
                n_feasible=len(feasible),
                effective_min_rssi_dbm=thresh,
                intervened=True,
                fallback_used=True,
                reason="emergency_aoi_recovery",
            )

        # 2. If proposed code is feasible, accept it.
        if prop in feasible:
            self.current_code = prop
            return AdaptiveCoverageDecision(
                code=prop,
                n_feasible=len(feasible),
                effective_min_rssi_dbm=thresh,
                intervened=False,
                fallback_used=False,
                reason="feasible",
            )

        # 3. Hysteresis: keep current code if it is only slightly below threshold.
        if (
            self.current_code is not None
            and self.min_rssi_by_code[self.current_code] >= (thresh - self.hysteresis_db)
            and mac_fail_rate < 0.05
            and max_aoi_s < self.emergency_aoi_s
        ):
            self.total_interventions += 1
            return AdaptiveCoverageDecision(
                code=self.current_code,
                n_feasible=len(feasible),
                effective_min_rssi_dbm=thresh,
                intervened=True,
                fallback_used=False,
                reason="hysteresis_hold",
            )

        # 4. Reference fallback if feasible, else max-min coverage_code().
        self.total_interventions += 1
        if ref_code is not None and (int(ref_code) % n_codes) in feasible:
            chosen = int(ref_code) % n_codes
            self.current_code = chosen
            return AdaptiveCoverageDecision(
                code=chosen,
                n_feasible=len(feasible),
                effective_min_rssi_dbm=thresh,
                intervened=True,
                fallback_used=True,
                reason="reference_fallback",
            )

        self.total_fallbacks += 1
        self.current_code = self.coverage_code
        return AdaptiveCoverageDecision(
            code=self.coverage_code,
            n_feasible=len(feasible),
            effective_min_rssi_dbm=thresh,
            intervened=True,
            fallback_used=True,
            reason="coverage_code_fallback",
        )
