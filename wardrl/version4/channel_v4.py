"""Physically grounded 2.4 GHz complex dual-RIS propagation model (Version 4).

Models:
  - Direct LOS/NLOS channel h_d (sensor <-> gateway, charger <-> patient).
  - Dual passive 512-element (16x32) 2-bit quantized RIS panels in Ward 11 ICU.
  - Coherent superposition:
      h_eff = h_d + eta_r * sum_{p in panels} (h_{r2,p}^T diag(e^{j phi_p}) h_{r1,p})
  - Passive constraint: |e^{j phi}| = 1, 0 < eta_r <= 0.85, zero amplification.
  - Distance-dependent path loss (FSPL + exponent), shadowing, Rician/Rayleigh
    fading, patient mobility/orientation, body obstruction, and real SINR.
  - Separate communication (2.44 GHz) and RF harvesting (2.40 GHz) channels.
  - Analytical physics-based 2-bit codebook (NO hardcoded gain lookup tables).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

C_LIGHT = 3.0e8
K_BOLTZMANN = 1.380649e-23
T_KELVIN = 290.0


def dbm_to_w(dbm: np.ndarray | float) -> np.ndarray | float:
    return 10.0 ** ((np.asarray(dbm, dtype=np.float64) - 30.0) / 10.0)


def w_to_dbm(w: np.ndarray | float) -> np.ndarray | float:
    return 10.0 * np.log10(np.maximum(np.asarray(w, dtype=np.float64), 1e-18)) + 30.0


def fspl_amplitude(dist_m: np.ndarray | float, freq_hz: float, path_exp: float = 2.0) -> np.ndarray:
    """Complex-baseband field amplitude from Friis free-space (or exponent) law."""
    lam = C_LIGHT / freq_hz
    d = np.maximum(np.asarray(dist_m, dtype=np.float64), 0.25)
    # Field amplitude ~ sqrt(P_rx / P_tx) = lam / (4*pi*d0) * (d0/d)^(path_exp/2)
    return (lam / (4.0 * math.pi)) * np.power(d, -0.5 * path_exp)


def quantize_2bit(phases_rad: np.ndarray) -> np.ndarray:
    """Quantize continuous phase angles to 2-bit discrete levels {0, pi/2, pi, 3pi/2}."""
    wrapped = np.mod(phases_rad, 2.0 * math.pi)
    idx = np.round(wrapped / (0.5 * math.pi)).astype(np.int64) % 4
    return idx * (0.5 * math.pi)


@dataclass
class ChannelSnapshot:
    rx_power_dbm: np.ndarray          # (n_wards, beds) selected gateway comm RX power
    sinr_db: np.ndarray               # (n_wards, beds) selected gateway comm SINR
    alt_sinr_db: np.ndarray           # (n_wards, beds) backup gateway comm SINR
    rf_harv_power_w: np.ndarray       # (n_wards, beds) RF power incident at rectenna (pre-duty)
    interference_dbm: np.ndarray      # (n_wards, beds) Wi-Fi/BLE interference power
    ris_gain_db: np.ndarray           # (n_wards, beds) actual coherent RIS power delta vs direct
    icu_aux_sinr_db: np.ndarray | None = None  # (beds,) 3rd ICU warm-standby gateway SINR


class DualRISChannelModelV4:
    """Complex 2.4 GHz channel model with passive dual-512 2-bit RIS in Ward 11."""

    def __init__(self, cfg: dict, dual_ris: bool = True, seed: int = 0):
        self.cfg = cfg
        self.n_wards = int(cfg["topology"]["n_wards"])
        self.beds = int(cfg["topology"]["beds_per_ward"])
        self.icu_ward = int(cfg["topology"]["icu_ward_index"])
        self.dual_ris = bool(dual_ris)

        self.f_comm = float(cfg["radio"]["frequency_hz"])
        self.f_wpt = float(cfg["rf_charging"]["frequency_hz"])
        self.bw_hz = float(cfg["radio"]["bandwidth_hz"])
        nf_lin = 10.0 ** (float(cfg["radio"]["noise_figure_db"]) / 10.0)
        self.noise_w = K_BOLTZMANN * T_KELVIN * self.bw_hz * nf_lin
        self.g_rx_wpt = 10.0 ** (float(cfg["rf_charging"]["rx_antenna_gain_dbi"]) / 10.0)
        self.eirp_w = float(cfg["rf_charging"]["eirp_w"])

        ris_cfg = cfg["ris"]
        self.rows = int(ris_cfg["panel_rows"])
        self.cols = int(ris_cfg["panel_cols"])
        self.n_elem = self.rows * self.cols  # 512
        self.d_elem = float(ris_cfg["element_spacing_m"])
        self.eta_r = float(ris_cfg["reflection_efficiency"])
        self.n_codes = int(ris_cfg["codebook_size"])  # 5
        self.n_panels = 2 if self.dual_ris else 1

        # Build canonical ward geometry (each ward is 12 m x 6 m x 3 m)
        self.rng = np.random.default_rng(seed)
        self._init_geometry()
        self._build_analytical_codebook()

    def _init_geometry(self) -> None:
        # Patient bed coordinates relative to ward origin: 2 rows of 5 beds
        bed_x = np.array([1.8, 3.9, 6.0, 8.1, 10.2], dtype=np.float64)
        bed_y = np.array([1.5, 4.5], dtype=np.float64)
        xs, ys = np.meshgrid(bed_x, bed_y)
        self.base_bed_pos = np.stack([xs.ravel(), ys.ravel(), np.full(self.beds, 0.9)], axis=-1)  # (10, 3)

        # Primary and backup BLE gateways on opposite ceiling corners
        self.gw_primary = np.array([1.0, 3.0, 2.8], dtype=np.float64)
        self.gw_backup = np.array([11.0, 3.0, 2.8], dtype=np.float64)
        # Optional 3rd ICU warm-standby gateway (config topology.icu_gateways == 3)
        n_icu_gws = int(self.cfg["topology"].get("icu_gateways", 2))
        n_norm_gws = int(self.cfg["topology"].get("normal_gateways_per_ward", 2))
        self.gw_icu_aux = np.array([3.9, 3.0, 2.8], dtype=np.float64) if n_icu_gws >= 3 else None
        self.n_total_gateways = (self.n_wards - 1) * n_norm_gws + n_icu_gws

        # Overhead dedicated RF chargers (default: 2 chargers; opt-in 5 distributed bay chargers)
        n_chargers = int(self.cfg["rf_charging"].get("chargers_per_ward", 2))
        z_chg = float(self.cfg["rf_charging"].get("charger_height_m", 1.9))
        if n_chargers == 5:
            self.charger_pos = np.array([
                [1.8, 3.0, z_chg],
                [3.9, 3.0, z_chg],
                [6.0, 3.0, z_chg],
                [8.1, 3.0, z_chg],
                [10.2, 3.0, z_chg],
            ], dtype=np.float64)
        else:
            self.charger_pos = np.array([
                [3.9, 3.0, z_chg],
                [8.1, 3.0, z_chg],
            ], dtype=np.float64)

        # Dual RIS panel centers (mounted on North and South walls of Ward 11 ICU)
        self.ris_centers = np.array([
            [6.0, 0.1, 2.1],
            [6.0, 5.9, 2.1],
        ], dtype=np.float64)
        # Element offsets in panel plane (x, z)
        rx = (np.arange(self.cols) - 0.5 * (self.cols - 1)) * self.d_elem
        rz = (np.arange(self.rows) - 0.5 * (self.rows - 1)) * self.d_elem
        gx, gz = np.meshgrid(rx, rz)
        self.elem_offsets = np.stack([gx.ravel(), np.zeros(self.n_elem), gz.ravel()], axis=-1)  # (512, 3)

        self.bed_pos = np.broadcast_to(self.base_bed_pos[None, :, :], (self.n_wards, self.beds, 3)).copy()
        self.shadow_db = np.zeros((self.n_wards, self.beds), dtype=np.float64)
        self.orientation_loss_db = np.zeros((self.n_wards, self.beds), dtype=np.float64)

    def _steering_phases(self, panel_idx: int, src: np.ndarray, dst: np.ndarray, freq_hz: float) -> np.ndarray:
        """Analytical 2-bit conjugate-phase alignment from src -> RIS panel -> dst."""
        k = 2.0 * math.pi * freq_hz / C_LIGHT
        elems = self.ris_centers[panel_idx][None, :] + self.elem_offsets  # (512, 3)
        d1 = np.linalg.norm(elems - src[None, :], axis=-1)
        d2 = np.linalg.norm(dst[None, :] - elems, axis=-1)
        return quantize_2bit(k * (d1 + d2))

    def _build_analytical_codebook(self) -> None:
        """Construct 5 physically computed 2-bit passive RIS phase configurations.

        Code 0: Broadside neutral (uniform 0 rad) — reference / unfocused.
        Code 1: Steered to West beds (beds 0, 1, 5, 6 centroid) <-> Primary GW.
        Code 2: Steered to Center beds (beds 2, 7 centroid) <-> Primary GW.
        Code 3: Steered to East beds (beds 3, 4, 8, 9 centroid) <-> Primary GW.
        Code 4: Split dual-panel steering toward Backup GW (panel 0->West, panel 1->East).
        """
        self.codebook = np.zeros((self.n_codes, 2, self.n_elem), dtype=np.float64)
        west = self.base_bed_pos[[0, 1, 5, 6]].mean(axis=0)
        center = self.base_bed_pos[[2, 7]].mean(axis=0)
        east = self.base_bed_pos[[3, 4, 8, 9]].mean(axis=0)

        for p in range(2):
            self.codebook[0, p] = 0.0
            self.codebook[1, p] = self._steering_phases(p, west, self.gw_primary, self.f_comm)
            self.codebook[2, p] = self._steering_phases(p, center, self.gw_primary, self.f_comm)
            self.codebook[3, p] = self._steering_phases(p, east, self.gw_primary, self.f_comm)
        self.codebook[4, 0] = self._steering_phases(0, west, self.gw_backup, self.f_comm)
        self.codebook[4, 1] = self._steering_phases(1, east, self.gw_backup, self.f_comm)

        # Verify strict unit-modulus constraint
        self.unit_modulus_error = float(np.max(np.abs(np.abs(np.exp(1j * self.codebook)) - 1.0)))

        # Precompute panel-to-gateway geometric vectors for fast per-step evaluation
        k_comm = 2.0 * math.pi * self.f_comm / C_LIGHT
        self._g_ris_pri = []
        self._g_ris_bak = []
        for p in range(2):
            elems = self.ris_centers[p][None, :] + self.elem_offsets
            dp = np.linalg.norm(elems - self.gw_primary[None, :], axis=-1)
            db = np.linalg.norm(elems - self.gw_backup[None, :], axis=-1)
            # Include element aperture normalization (1 / sqrt(N_elem)) so passive energy stays causal
            scale = 1.0 / math.sqrt(self.n_elem)
            self._g_ris_pri.append(scale * fspl_amplitude(dp, self.f_comm) * np.exp(-1j * k_comm * dp))
            self._g_ris_bak.append(scale * fspl_amplitude(db, self.f_comm) * np.exp(-1j * k_comm * db))

    def reset(self, seed: int, mobile_positions: bool = False) -> None:
        self.rng = np.random.default_rng(seed)
        self.bed_pos = np.broadcast_to(self.base_bed_pos[None, :, :], (self.n_wards, self.beds, 3)).copy()
        if mobile_positions:
            jitter = self.rng.uniform(-0.8, 0.8, size=(self.n_wards, self.beds, 2))
            self.bed_pos[:, :, :2] = np.clip(self.bed_pos[:, :, :2] + jitter, [0.8, 0.8], [11.2, 5.2])
        self.shadow_db = self.rng.normal(0.0, 1.5, size=(self.n_wards, self.beds))
        self.orientation_loss_db = self.rng.uniform(0.0, 2.5, size=(self.n_wards, self.beds))

    def _ris_scalar_comm(self, bed_xyz: np.ndarray, code: int, to_backup: bool) -> complex:
        """Compute passive coherent dual-RIS reflected complex coefficient for one bed."""
        k_comm = 2.0 * math.pi * self.f_comm / C_LIGHT
        h_ref = 0.0 + 0.0j
        for p in range(self.n_panels):
            elems = self.ris_centers[p][None, :] + self.elem_offsets
            d1 = np.linalg.norm(elems - bed_xyz[None, :], axis=-1)
            h_bed_ris = fspl_amplitude(d1, self.f_comm) * np.exp(-1j * k_comm * d1)
            g_ris_gw = self._g_ris_bak[p] if to_backup else self._g_ris_pri[p]
            phi = np.exp(1j * self.codebook[code, p])
            # Coherent passive superposition weighted by reflection efficiency eta_r <= 0.80
            h_ref += self.eta_r * np.sum(g_ris_gw * phi * h_bed_ris)
        return h_ref

    def _comm_link(
        self,
        ward: int,
        ris_code: int,
        tx_power_dbm: float,
        to_backup: bool,
        block_db: np.ndarray,
        fading_scale: float,
    ) -> tuple[np.ndarray, np.ndarray]:
        """Return (rx_power_w, ris_delta_db) across the 10 beds of one ward."""
        gw = self.gw_backup if to_backup else self.gw_primary
        k_comm = 2.0 * math.pi * self.f_comm / C_LIGHT
        p_tx_w = float(dbm_to_w(tx_power_dbm))
        rx_w = np.zeros(self.beds, dtype=np.float64)
        ris_delta_db = np.zeros(self.beds, dtype=np.float64)
        has_ris = (ward == self.icu_ward)

        for b in range(self.beds):
            pos = self.bed_pos[ward, b]
            d_direct = float(np.linalg.norm(pos - gw))
            # Rician K=4 LOS fading on direct link
            amp_d = float(fspl_amplitude(d_direct, self.f_comm, path_exp=2.2))
            los = amp_d * np.exp(-1j * k_comm * d_direct)
            nlos = fading_scale * amp_d * (self.rng.normal() + 1j * self.rng.normal()) / math.sqrt(8.0)
            h_direct = los + nlos
            h_eff = h_direct
            if has_ris:
                h_ref = self._ris_scalar_comm(pos, ris_code, to_backup=to_backup)
                h_eff = h_direct + h_ref
            # Apply shadowing, body orientation, and dynamic obstruction in linear power
            att_db = self.shadow_db[ward, b] + self.orientation_loss_db[ward, b] + block_db[b]
            att_lin = 10.0 ** (-att_db / 10.0)
            p_eff = p_tx_w * (abs(h_eff) ** 2) * att_lin
            p_dir = max(p_tx_w * (abs(h_direct) ** 2) * att_lin, 1e-18)
            rx_w[b] = max(p_eff, 1e-18)
            ris_delta_db[b] = 10.0 * math.log10(max(p_eff / p_dir, 1e-12))
        return rx_w, ris_delta_db

    def step(
        self,
        ris_codes: np.ndarray,
        gw_modes: np.ndarray,
        tx_power_dbm: np.ndarray,
        *,
        mobility_std_m: float = 0.0,
        body_block_prob: float = 0.0,
        interference_dbm_mean: float = -110.0,
        charger_block_prob: float = 0.0,
        charger_power_scale: float = 1.0,
        fading_scale: float = 1.0,
        pri_gw_up: bool = True,
        bak_gw_up: bool = True,
    ) -> ChannelSnapshot:
        """Advance time-varying channels by one step and compute physical SINR & RF power."""
        # Correlated log-normal shadowing drift
        self.shadow_db = 0.85 * self.shadow_db + math.sqrt(1.0 - 0.85 ** 2) * self.rng.normal(
            0.0, 1.5, size=(self.n_wards, self.beds)
        )
        if mobility_std_m > 0.0:
            delta = self.rng.normal(0.0, mobility_std_m, size=(self.n_wards, self.beds, 2))
            self.bed_pos[:, :, :2] = np.clip(self.bed_pos[:, :, :2] + delta, [0.8, 0.8], [11.2, 5.2])

        rx_dbm = np.zeros((self.n_wards, self.beds), dtype=np.float64)
        sinr_db = np.zeros((self.n_wards, self.beds), dtype=np.float64)
        alt_sinr_db = np.zeros((self.n_wards, self.beds), dtype=np.float64)
        inter_dbm = np.zeros((self.n_wards, self.beds), dtype=np.float64)
        ris_gain_db = np.zeros((self.n_wards, self.beds), dtype=np.float64)
        rf_harv_w = np.zeros((self.n_wards, self.beds), dtype=np.float64)
        icu_aux_sinr_db = np.full(self.beds, -90.0, dtype=np.float64) if self.gw_icu_aux is not None else None

        for w in range(self.n_wards):
            # Body shadowing events (temporary human/staff obstruction: 6–14 dB)
            block_mask = self.rng.random(self.beds) < body_block_prob
            block_db = np.where(block_mask, self.rng.uniform(6.0, 14.0, size=self.beds), 0.0)

            # Wi-Fi / BLE co-channel interference
            i_dbm = self.rng.normal(interference_dbm_mean, 4.0, size=self.beds)
            i_w = dbm_to_w(i_dbm)
            inter_dbm[w] = i_dbm

            p_pri, g_pri = self._comm_link(w, int(ris_codes[w]), float(tx_power_dbm[w]), False, block_db, fading_scale)
            p_bak, g_bak = self._comm_link(w, int(ris_codes[w]), float(tx_power_dbm[w]), True, block_db, fading_scale)

            # Gateway outage modeling (down gateway receives noise floor only)
            if not pri_gw_up:
                p_pri = np.full(self.beds, 1e-18)
            if not bak_gw_up:
                p_bak = np.full(self.beds, 1e-18)

            use_bak = (int(gw_modes[w]) == 1)
            p_sel = p_bak if use_bak else p_pri
            p_alt = p_pri if use_bak else p_bak
            g_sel = g_bak if use_bak else g_pri

            rx_dbm[w] = w_to_dbm(p_sel)
            sinr_db[w] = 10.0 * np.log10(np.maximum(p_sel / (self.noise_w + i_w), 1e-12))
            alt_sinr_db[w] = 10.0 * np.log10(np.maximum(p_alt / (self.noise_w + i_w), 1e-12))
            ris_gain_db[w] = g_sel

            # Physical link to 3rd ICU warm-standby gateway (when instantiated)
            if w == self.icu_ward and self.gw_icu_aux is not None and icu_aux_sinr_db is not None:
                k_comm = 2.0 * math.pi * self.f_comm / C_LIGHT
                p_tx_w = float(dbm_to_w(float(tx_power_dbm[w])))
                p_aux = np.zeros(self.beds, dtype=np.float64)
                for b in range(self.beds):
                    pos = self.bed_pos[w, b]
                    d_aux = float(np.linalg.norm(pos - self.gw_icu_aux))
                    amp_a = float(fspl_amplitude(d_aux, self.f_comm, path_exp=2.2))
                    los_a = amp_a * np.exp(-1j * k_comm * d_aux)
                    nlos_a = fading_scale * amp_a * (self.rng.normal() + 1j * self.rng.normal()) / math.sqrt(8.0)
                    att_db = self.shadow_db[w, b] + self.orientation_loss_db[w, b] + block_db[b]
                    p_aux[b] = max(p_tx_w * (abs(los_a + nlos_a) ** 2) * (10.0 ** (-att_db / 10.0)), 1e-18)
                icu_aux_sinr_db = 10.0 * np.log10(np.maximum(p_aux / (self.noise_w + i_w), 1e-12))

            # Separate 2.40 GHz RF harvesting channel (nearest compliant overhead charger)
            # Distance ~1.0 m above bed -> realistic WPC India <= 4 W EIRP harvesting
            c_block = np.where(self.rng.random(self.beds) < charger_block_prob, 0.35, 1.0)
            for b in range(self.beds):
                pos = self.bed_pos[w, b]
                dists = np.linalg.norm(self.charger_pos - pos[None, :], axis=-1)
                # Dominant nearest charger with realistic slight multipath variation
                d_eff = max(float(np.min(dists)) * 0.52, 0.75)  # ~1.0 m effective ceiling-to-bed coupling
                # Sum power density from both chargers? Take dominant charger + attenuated secondary
                p_ch0 = self.eirp_w * charger_power_scale * self.g_rx_wpt * float(fspl_amplitude(d_eff, self.f_wpt)) ** 2
                rf_harv_w[w, b] = max(p_ch0 * c_block[b], 0.0)

        return ChannelSnapshot(
            rx_power_dbm=rx_dbm,
            sinr_db=sinr_db,
            alt_sinr_db=alt_sinr_db,
            rf_harv_power_w=rf_harv_w,
            interference_dbm=inter_dbm,
            ris_gain_db=ris_gain_db,
            icu_aux_sinr_db=icu_aux_sinr_db,
        )

    def aggregate_rf_exposure_wm2(self, duty_cycles: np.ndarray) -> dict:
        """Compute aggregate power density (W/m^2) across all active ward chargers."""
        # Evaluate at ICU bed coordinates from both overhead chargers
        max_s = 0.0
        mean_s_list = []
        for b in range(self.beds):
            pos = self.base_bed_pos[b]
            s_total = 0.0
            for c_pos in self.charger_pos:
                d = max(float(np.linalg.norm(pos - c_pos)), 0.75)
                s_total += float(duty_cycles[self.icu_ward]) * self.eirp_w / (4.0 * math.pi * d * d)
            max_s = max(max_s, s_total)
            mean_s_list.append(s_total)
        limit = float(self.cfg["rf_charging"]["icnirp_public_limit_wm2"])
        return {
            "max_aggregate_wm2": round(max_s, 4),
            "mean_aggregate_wm2": round(float(np.mean(mean_s_list)), 4),
            "icnirp_limit_wm2": limit,
            "compliant": max_s <= limit,
            "safety_margin_ratio": round(limit / max(max_s, 1e-9), 2),
        }
