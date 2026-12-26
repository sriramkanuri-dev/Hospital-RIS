"""Version 4 isolated physics-grounded multi-agent hospital environment."""
from __future__ import annotations

import json
import math
from pathlib import Path

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from .ble_link_v4 import BLELinkLayerV4
from .channel_v4 import DualRISChannelModelV4
from .energy_ledger_v4 import IndependentEnergyLedgerV4

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_V4_CONFIG = ROOT / "configs/version4/hospital_v4_2p4ghz.json"

SCENARIOS_V4 = (
    "stationary",
    "moving_staff",
    "body_shadowing",
    "wifi_ble_interference",
    "charger_obstruction",
    "power_fluctuation",
    "gateway_failure",
    "network_congestion",
    "changing_positions",
    "battery_depletion",
    "combined_worst_case",
)

N_RIS_CODES = 5
N_GW_MODES = 2
N_DISCRETE_V4 = N_RIS_CODES * N_GW_MODES  # 10 (5 RIS codes x 2 gateways)
CONT_LOW_V4 = (0.10, -8.0)   # (duty_cycle, tx_power_dbm)
CONT_HIGH_V4 = (0.90, 4.0)


def decode_discrete_v4(index: int) -> tuple[int, int]:
    code, gw = np.unravel_index(int(index), (N_RIS_CODES, N_GW_MODES))
    return int(code), int(gw)


def nrf52840_tx_current_ma(tx_power_dbm: float) -> float:
    """Piecewise-linear fit to Nordic nRF52840 PS v1.8 (3.0 V DC-DC enabled)."""
    pts_dbm = np.array([-8.0, -4.0, 0.0, 4.0], dtype=np.float64)
    pts_ma = np.array([3.3, 3.8, 4.8, 6.4], dtype=np.float64)
    return float(np.interp(np.clip(tx_power_dbm, -8.0, 4.0), pts_dbm, pts_ma))


def scenario_params(name: str, step_frac: float, rng: np.random.Generator) -> dict:
    """Physically justified scenario disturbance profile at normalized episode time."""
    p = {
        "mobility_std_m": 0.0,
        "body_block_prob": 0.02,
        "interference_dbm": -108.0,
        "charger_block_prob": 0.0,
        "charger_power_scale": 1.0,
        "congestion_load": 0.1,
        "fading_scale": 1.0,
        "pri_gw_up": True,
        "bak_gw_up": True,
        "interfered_channels": np.array([], dtype=np.int64),
        "initial_battery_j": None,
    }
    if name == "stationary":
        p["body_block_prob"] = 0.0
    elif name == "moving_staff":
        p["body_block_prob"] = 0.18
        p["fading_scale"] = 1.6
    elif name == "body_shadowing":
        p["body_block_prob"] = 0.30
        p["fading_scale"] = 1.4
    elif name == "wifi_ble_interference":
        p["interference_dbm"] = -88.0 + 4.0 * math.sin(2.0 * math.pi * step_frac * 2.0)
        p["interfered_channels"] = np.arange(0, 12, dtype=np.int64)
    elif name == "charger_obstruction":
        p["charger_block_prob"] = 0.35
    elif name == "power_fluctuation":
        p["charger_power_scale"] = max(0.35, 0.85 + 0.30 * math.sin(2.0 * math.pi * step_frac * 3.0))
    elif name == "gateway_failure":
        # Primary gateway fails during [0.35, 0.65] of episode; recovers afterward
        if 0.35 <= step_frac <= 0.65:
            p["pri_gw_up"] = False
    elif name == "network_congestion":
        p["congestion_load"] = 0.55 + 0.35 * max(0.0, math.sin(2.0 * math.pi * step_frac * 2.0))
    elif name == "changing_positions":
        p["mobility_std_m"] = 0.15
    elif name == "battery_depletion":
        p["initial_battery_j"] = 0.05  # starts nearly depleted (50 mJ) to test recovery
    elif name == "combined_worst_case":
        p["mobility_std_m"] = 0.10
        p["body_block_prob"] = 0.22
        p["interference_dbm"] = -89.0 + 3.0 * math.sin(2.0 * math.pi * step_frac * 3.0)
        p["interfered_channels"] = np.arange(0, 10, dtype=np.int64)
        p["charger_block_prob"] = 0.25
        p["charger_power_scale"] = max(0.45, 0.85 + 0.25 * math.sin(2.0 * math.pi * step_frac * 2.0))
        p["congestion_load"] = 0.45 + 0.30 * max(0.0, math.sin(2.0 * math.pi * step_frac * 2.0))
        p["fading_scale"] = 1.6
        if 0.35 <= step_frac <= 0.60:
            p["pri_gw_up"] = False
    else:
        raise ValueError(f"Unknown scenario: {name}")
    return p


class HospitalV4Env(gym.Env):
    """Multi-agent Gymnasium environment for Version 4 (11 wards, 110 beds, 2.4 GHz)."""

    metadata = {"render_modes": []}

    def __init__(
        self,
        config_path: str | Path = DEFAULT_V4_CONFIG,
        scenario: str = "combined_worst_case",
        *,
        dual_ris: bool = True,
        fixed_ris: bool = False,
        fixed_charging: bool = False,
        gateway_redundancy: bool = True,
        episode_duration_s: float | None = None,
    ):
        super().__init__()
        self.cfg = json.loads(Path(config_path).read_text())
        self.scenario = scenario
        self.dual_ris = bool(dual_ris)
        self.fixed_ris = bool(fixed_ris)
        self.fixed_charging = bool(fixed_charging)
        self.gateway_redundancy = bool(gateway_redundancy)

        self.n_agents = int(self.cfg["topology"]["n_wards"])
        self.beds = int(self.cfg["topology"]["beds_per_ward"])
        self.n_patients = int(self.cfg["topology"]["total_patients"])
        self.icu_ward = int(self.cfg["topology"]["icu_ward_index"])
        self.dt_s = float(self.cfg["workload"]["step_dt_s"])
        dur = float(self.cfg["workload"]["episode_duration_s"]) if episode_duration_s is None else float(episode_duration_s)
        self.duration_s = dur
        self.max_steps = int(round(dur / self.dt_s))
        self.icu_aoi_limit_s = float(self.cfg["workload"]["icu_peak_aoi_limit_s"])

        self.agent_obs_dim = 16
        self.observation_space = spaces.Box(-5.0, 5.0, (self.n_agents, self.agent_obs_dim), np.float32)
        self.action_space = spaces.Dict({
            "discrete": spaces.MultiDiscrete(np.full(self.n_agents, N_DISCRETE_V4, dtype=np.int64)),
            "continuous": spaces.Box(
                low=np.broadcast_to(np.float32(CONT_LOW_V4), (self.n_agents, 2)).copy(),
                high=np.broadcast_to(np.float32(CONT_HIGH_V4), (self.n_agents, 2)).copy(),
                dtype=np.float32,
            ),
        })

        self.channel = DualRISChannelModelV4(self.cfg, dual_ris=self.dual_ris, seed=0)
        self.ble = BLELinkLayerV4(self.cfg, self.n_patients)
        self.ledger = IndependentEnergyLedgerV4(
            n_patients=self.n_patients,
            initial_j=float(self.cfg["battery"]["initial_j"]),
            capacity_j=float(self.cfg["battery"]["capacity_j"]),
            pmu_efficiency=float(self.cfg["rf_charging"]["pmu_efficiency"]),
            max_rectenna_eff=float(self.cfg["rf_charging"]["rectenna_max_efficiency"]),
            mid_power_dbm=float(self.cfg["rf_charging"]["rectenna_mid_power_dbm"]),
            slope=float(self.cfg["rf_charging"]["rectenna_slope"]),
        )
        self.rng = np.random.default_rng(0)
        self.steps = 0
        self.reset(seed=1)

    def feasible_action_mask(self) -> np.ndarray:
        """Boolean mask (n_agents, 10) over discrete (ris_code, gw_mode) actions."""
        mask = np.ones((self.n_agents, N_DISCRETE_V4), dtype=bool)
        if not self.gateway_redundancy:
            # Disallow backup gateway (gw_mode == 1)
            for code in range(N_RIS_CODES):
                mask[:, code * N_GW_MODES + 1] = False
        if not self._cur_params["pri_gw_up"] and self.gateway_redundancy:
            # Primary gateway is down -> mask out primary actions
            for code in range(N_RIS_CODES):
                mask[:, code * N_GW_MODES + 0] = False
        if not self._cur_params["bak_gw_up"]:
            for code in range(N_RIS_CODES):
                mask[:, code * N_GW_MODES + 1] = False
        if self.fixed_ris:
            # Only RIS code 2 permitted
            for code in range(N_RIS_CODES):
                if code != 2:
                    mask[:, code * N_GW_MODES:(code + 1) * N_GW_MODES] = False
        # Guarantee at least one feasible action per ward
        for w in range(self.n_agents):
            if not np.any(mask[w]):
                mask[w, 0] = True
        return mask

    def _obs(self) -> np.ndarray:
        out = np.zeros((self.n_agents, self.agent_obs_dim), dtype=np.float32)
        cap = float(self.cfg["battery"]["capacity_j"])
        for w in range(self.n_agents):
            sl = slice(w * self.beds, (w + 1) * self.beds)
            aoi_w = self.last_aoi_s[sl]
            batt_w = self.ledger.battery_j[sl] / cap
            harv_w = self.last_harv_uw[sl] / 500.0
            cons_w = self.last_cons_uw[sl] / 500.0
            out[w] = np.array([
                float(aoi_w.mean()) * 2.0,
                float(aoi_w.max()) * 2.0,
                float(batt_w.mean()),
                float(batt_w.min()),
                float(harv_w.mean()),
                float(cons_w.mean()),
                float((harv_w - cons_w).mean()),
                float(self.last_sinr_db[w].mean()) / 30.0,
                float(self.last_sinr_db[w].min()) / 30.0,
                float(self.last_alt_sinr_db[w].mean()) / 30.0,
                float(self.last_inter_dbm[w].mean() + 100.0) / 30.0,
                1.0 if self._cur_params["pri_gw_up"] else 0.0,
                float(self.last_gw_modes[w]),
                float(self.last_ris_codes[w]) / max(1, N_RIS_CODES - 1),
                1.0 if w == self.icu_ward else 0.0,
                float(self.steps) / max(1, self.max_steps),
            ], dtype=np.float32)
        return np.clip(out, -5.0, 5.0)

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        s = int(seed) if seed is not None else 0
        self.rng = np.random.default_rng(s)
        self.steps = 0
        self._cur_params = scenario_params(self.scenario, 0.0, self.rng)
        self.channel.reset(seed=s, mobile_positions=(self.scenario in ("changing_positions", "combined_worst_case")))
        self.ble.reset()
        self.ledger.reset(initial_j=self._cur_params["initial_battery_j"])

        self.last_ris_codes = np.full(self.n_agents, 2, dtype=np.int64)
        self.last_gw_modes = np.zeros(self.n_agents, dtype=np.int64)
        self.last_duty = np.full(self.n_agents, 0.85, dtype=np.float64)
        self.last_tx_dbm = np.full(self.n_agents, float(self.cfg["radio"]["tx_power_default_dbm"]), dtype=np.float64)
        self.last_aoi_s = np.full(self.n_patients, 0.05, dtype=np.float64)
        self.last_harv_uw = np.zeros(self.n_patients, dtype=np.float64)
        self.last_cons_uw = np.zeros(self.n_patients, dtype=np.float64)
        self.last_sinr_db = np.full((self.n_agents, self.beds), 20.0, dtype=np.float64)
        self.last_alt_sinr_db = np.full((self.n_agents, self.beds), 15.0, dtype=np.float64)
        self.last_inter_dbm = np.full((self.n_agents, self.beds), -108.0, dtype=np.float64)
        self.gw_handovers = np.zeros(self.n_agents, dtype=np.int64)
        self.ris_switches = np.zeros(self.n_agents, dtype=np.int64)
        self.icu_violation_steps = 0
        self.max_tx_dbm_seen = -100.0
        self.duty_history: list[float] = []
        self.tx_dbm_history: list[float] = []
        self._next_pkt_idx = np.zeros(self.n_agents, dtype=np.int64)
        return self._obs(), {"seed": s, "action_mask": self.feasible_action_mask()}

    def step(self, discrete_action, continuous_action):
        step_frac = self.steps / max(1, self.max_steps)
        t_start = self.steps * self.dt_s
        self._cur_params = scenario_params(self.scenario, step_frac, self.rng)
        p = self._cur_params

        disc = np.asarray(discrete_action, dtype=np.int64).reshape(self.n_agents)
        cont = np.asarray(continuous_action, dtype=np.float64).reshape(self.n_agents, 2)
        low = np.asarray(CONT_LOW_V4, dtype=np.float64)
        high = np.asarray(CONT_HIGH_V4, dtype=np.float64)
        cont = np.clip(cont, low, high)

        ris_codes = np.array([decode_discrete_v4(a)[0] for a in disc], dtype=np.int64)
        gw_modes = np.array([decode_discrete_v4(a)[1] for a in disc], dtype=np.int64)
        if self.fixed_ris:
            ris_codes[:] = 2
        if not self.gateway_redundancy:
            gw_modes[:] = 0
        else:
            # Causal fast link-layer warm-standby failover: if the currently selected
            # gateway stops responding (observed via missed beacon), switch immediately
            # rather than waiting a full 250 ms RL decision interval.
            if not p["pri_gw_up"] and p["bak_gw_up"]:
                gw_modes[gw_modes == 0] = 1
            elif not p["bak_gw_up"] and p["pri_gw_up"]:
                gw_modes[gw_modes == 1] = 0
        duty_arr = np.full(self.n_agents, 0.85, dtype=np.float64) if self.fixed_charging else cont[:, 0]
        tx_dbm_arr = cont[:, 1]
        # Hard regulatory safety clamp
        tx_cap = float(self.cfg["radio"]["tx_power_regulatory_cap_dbm"])
        tx_dbm_arr = np.minimum(tx_dbm_arr, tx_cap)

        self.max_tx_dbm_seen = max(self.max_tx_dbm_seen, float(np.max(tx_dbm_arr)))
        self.duty_history.append(float(np.mean(duty_arr)))
        self.tx_dbm_history.append(float(np.mean(tx_dbm_arr)))

        ris_sw = (ris_codes != self.last_ris_codes).astype(np.int64)
        gw_sw = (gw_modes != self.last_gw_modes).astype(np.int64)
        self.ris_switches += ris_sw
        self.gw_handovers += gw_sw

        snap = self.channel.step(
            ris_codes=ris_codes,
            gw_modes=gw_modes,
            tx_power_dbm=tx_dbm_arr,
            mobility_std_m=p["mobility_std_m"],
            body_block_prob=p["body_block_prob"],
            interference_dbm_mean=p["interference_dbm"],
            charger_block_prob=p["charger_block_prob"],
            charger_power_scale=p["charger_power_scale"],
            fading_scale=p["fading_scale"],
            pri_gw_up=p["pri_gw_up"],
            bak_gw_up=p["bak_gw_up"],
        )
        self.last_sinr_db = snap.sinr_db
        self.last_alt_sinr_db = snap.alt_sinr_db
        self.last_icu_aux_sinr_db = snap.icu_aux_sinr_db
        self.last_inter_dbm = snap.interference_dbm

        # Update BLE AFH channel map
        self.ble.update_afh(p["interfered_channels"])

        # 1. Record RF harvesting stage independently in ledger
        patient_duty = np.repeat(duty_arr, self.beds)
        e_usable = self.ledger.record_harvest(snap.rf_harv_power_w.reshape(self.n_patients), patient_duty, self.dt_s)
        self.last_harv_uw = (e_usable / self.dt_s) * 1e6

        # 2. Event-driven BLE packet transmission & itemized consumption
        rc = self.cfg["radio"]
        v_v = float(rc["supply_voltage_v"])
        p_rx_w = v_v * float(rc["rx_current_ma"]) * 1e-3
        p_sleep_w = v_v * float(rc["sleep_current_ua"]) * 1e-6
        p_idle_w = v_v * float(rc["idle_current_ua"]) * 1e-6
        t_tx = (float(rc["packet_bytes"]) * 8.0) / float(rc["phy_rate_bps"])
        t_rx = 0.0005
        t_wake = float(rc["wake_duration_ms"]) * 1e-3
        e_wake = t_wake * v_v * float(rc["wake_current_ma"]) * 1e-3
        p_mcu_afe_w = (float(rc["sensor_afe_power_uw"]) + float(rc["mcu_active_avg_uw"])) * 1e-6
        p_leak_w = float(self.cfg["battery"]["leakage_uw"]) * 1e-6

        e_tx = np.zeros(self.n_patients, dtype=np.float64)
        e_rx = np.zeros(self.n_patients, dtype=np.float64)
        e_retry = np.zeros(self.n_patients, dtype=np.float64)
        e_idle = np.zeros(self.n_patients, dtype=np.float64)
        e_sleep = np.zeros(self.n_patients, dtype=np.float64)
        e_mcu_afe = np.full(self.n_patients, p_mcu_afe_w * self.dt_s, dtype=np.float64)
        e_leak = np.full(self.n_patients, p_leak_w * self.dt_s, dtype=np.float64)

        delivered_total = 0
        attempted_total = 0
        t_end = t_start + self.dt_s
        for w in range(self.n_agents):
            is_icu = (w == self.icu_ward)
            rate_hz = float(self.cfg["workload"]["icu_sampling_hz"]) if is_icu else float(self.cfg["workload"]["normal_sampling_hz"])
            period_s = 1.0 / rate_hz
            # Exact integer-index periodic scheduler over half-open [0, T): zero float drift
            k0 = int(self._next_pkt_idx[w])
            k = k0
            while (k * period_s) < (t_end - 1e-12):
                k += 1
            n_pkts = k - k0
            self._next_pkt_idx[w] = k
            p_tx_w = v_v * nrf52840_tx_current_ma(float(tx_dbm_arr[w])) * 1e-3
            for b in range(self.beds):
                pid = w * self.beds + b
                powered = bool(self.ledger.battery_j[pid] > 1e-6)
                sinr_eff = float(snap.sinr_db[w, b])
                # Causal ICU warm-standby multi-gateway reception diversity across all
                # active UP Ward 11 gateways (GW_PRI, GW_BAK, and 3rd GW_ICU_AUX).
                if is_icu and self.gateway_redundancy:
                    candidates = []
                    if p["pri_gw_up"] or p["bak_gw_up"]:
                        candidates.append(sinr_eff)
                    if p["pri_gw_up"] and p["bak_gw_up"]:
                        candidates.append(float(snap.alt_sinr_db[w, b]))
                    if snap.icu_aux_sinr_db is not None:
                        candidates.append(float(snap.icu_aux_sinr_db[b]))
                    if candidates:
                        sinr_eff = max(candidates)
                res = self.ble.transmit_step(
                    patient_id=pid,
                    t_start_s=t_start,
                    dt_s=self.dt_s,
                    n_pkts=n_pkts,
                    sinr_db=sinr_eff,
                    congestion_load=p["congestion_load"],
                    rng=self.rng,
                    is_powered=powered,
                )
                self.last_aoi_s[pid] = res["aoi_s"]
                attempted_total += n_pkts
                delivered_total += res["delivered"]
                if res["tx_attempts"] > 0:
                    first_tx = max(0, res["tx_attempts"] - res["retry_attempts"])
                    e_tx[pid] = first_tx * (t_tx * p_tx_w + e_wake)
                    e_retry[pid] = res["retry_attempts"] * (t_tx * p_tx_w)
                    e_rx[pid] = res["rx_acks"] * (t_rx * p_rx_w)
                    t_active = min(self.dt_s, res["tx_attempts"] * (t_tx + t_rx) + first_tx * t_wake)
                    t_idle = min(0.004 * res["tx_attempts"], max(0.0, self.dt_s - t_active))
                    t_sleep = max(0.0, self.dt_s - t_active - t_idle)
                    e_idle[pid] = t_idle * p_idle_w
                    e_sleep[pid] = t_sleep * p_sleep_w
                else:
                    e_sleep[pid] = self.dt_s * p_sleep_w

        # 3. Record consumption independently with battery causality
        self.ledger.record_consumption(e_tx, e_rx, e_retry, e_idle, e_sleep, e_mcu_afe, e_leak)
        step_cons_j = e_tx + e_rx + e_retry + e_idle + e_sleep + e_mcu_afe + e_leak
        self.last_cons_uw = (step_cons_j / self.dt_s) * 1e6

        icu_sl = slice(self.icu_ward * self.beds, (self.icu_ward + 1) * self.beds)
        icu_aoi = self.last_aoi_s[icu_sl]
        icu_viol = int(np.sum(icu_aoi > self.icu_aoi_limit_s))
        self.icu_violation_steps += icu_viol

        # Clean, balanced multi-objective reward
        aoi_pen = 0.5 * float(np.mean(self.last_aoi_s)) + 1.5 * float(np.mean(icu_aoi))
        viol_pen = 2.0 * icu_viol
        drop_pen = 0.8 * max(0, attempted_total - delivered_total) / max(1, attempted_total)
        ho_pen = 0.08 * float(np.sum(gw_sw))
        ris_pen = 0.02 * float(np.sum(ris_sw))
        deficit = np.maximum(0.0, self.last_cons_uw - self.last_harv_uw) / 500.0
        energy_pen = 0.35 * float(np.mean(deficit))
        # Reward saving excessive TX power when link margin is already strong
        tx_pen = 0.02 * float(np.mean((tx_dbm_arr - CONT_LOW_V4[1]) / (CONT_HIGH_V4[1] - CONT_LOW_V4[1])))
        reward = -(aoi_pen + viol_pen + drop_pen + ho_pen + ris_pen + energy_pen + tx_pen)

        self.last_ris_codes = ris_codes
        self.last_gw_modes = gw_modes
        self.last_duty = duty_arr
        self.last_tx_dbm = tx_dbm_arr
        self.steps += 1
        truncated = self.steps >= self.max_steps
        return self._obs(), float(reward), False, truncated, {
            "action_mask": self.feasible_action_mask(),
            "icu_viol": icu_viol,
            "pri_gw_up": p["pri_gw_up"],
        }

    def episode_summary(self) -> dict:
        icu_sl = slice(self.icu_ward * self.beds, (self.icu_ward + 1) * self.beds)
        icu_gen = int(np.sum(self.ble.generated[icu_sl]))
        icu_rx = int(np.sum(self.ble.received[icu_sl]))
        harv_uw_all = (self.ledger.stored_j + self.ledger.overflow_discarded_j) / max(self.duration_s, 1e-9) * 1e6
        cons_uw_all = self.ledger.total_demand_j() / max(self.duration_s, 1e-9) * 1e6
        neutral_mask = harv_uw_all >= cons_uw_all
        audit = self.ledger.audit_conservation()
        exposure = self.channel.aggregate_rf_exposure_wm2(self.last_duty)
        return {
            "scenario": self.scenario,
            "dual_ris": self.dual_ris,
            "fixed_ris": self.fixed_ris,
            "fixed_charging": self.fixed_charging,
            "gateway_redundancy": self.gateway_redundancy,
            "mean_aoi_s": round(float(np.mean(self.last_aoi_s)), 4),
            "icu_mean_aoi_s": round(float(np.mean(self.last_aoi_s[icu_sl])), 4),
            "icu_max_peak_s": round(float(np.max(self.ble.peak_aoi_s[icu_sl])), 4),
            "icu_violations": int(np.sum(self.ble.peak_aoi_s[icu_sl] > self.icu_aoi_limit_s)),
            "icu_violation_steps": int(self.icu_violation_steps),
            "icu_pdr": round(icu_rx / max(1, icu_gen), 6),
            "icu_cons_med_uw": round(float(np.median(cons_uw_all[icu_sl])), 2),
            "icu_harv_med_uw": round(float(np.median(harv_uw_all[icu_sl])), 2),
            "icu_neutral_count": int(np.sum(neutral_mask[icu_sl])),
            "all_neutral_count": int(np.sum(neutral_mask)),
            "mean_duty": round(float(np.mean(self.duty_history)), 4) if self.duty_history else 0.0,
            "mean_tx_dbm": round(float(np.mean(self.tx_dbm_history)), 3) if self.tx_dbm_history else 0.0,
            "max_tx_dbm": round(float(self.max_tx_dbm_seen), 3),
            "total_gw_handovers": int(np.sum(self.gw_handovers)),
            "total_ris_switches": int(np.sum(self.ris_switches)),
            "total_duplicates_suppressed": int(np.sum(self.ble.duplicates)),
            "max_ledger_residual_j": float(audit["max_residual_j"]),
            "conservation_ok": bool(audit["conservation_ok"]),
            "total_rf_received_j": round(audit["total_rf_received_j"], 4),
            "total_rectenna_loss_j": round(audit["total_rectenna_loss_j"], 4),
            "total_pmu_loss_j": round(audit["total_pmu_loss_j"], 4),
            "total_overflow_j": round(audit["total_overflow_discarded_j"], 4),
            "total_unserved_j": round(audit["total_unserved_j"], 6),
            "rf_exposure_max_wm2": exposure["max_aggregate_wm2"],
            "rf_exposure_compliant": exposure["compliant"],
            "unit_modulus_error": float(self.channel.unit_modulus_error),
        }
