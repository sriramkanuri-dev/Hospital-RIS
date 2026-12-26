"""Shared lightweight environment for training, evaluation and live telemetry."""
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from math import isfinite

import numpy as np

from wardrl.channel import bpsk_packet_success, capacity_bps, noise_power_w
from wardrl.rectenna import RectennaParams

from .calibrate import CalibratedRectenna, DEFAULT_TABLE
from .radio import LIGHT_SPEED, RadioConfig, WardRadio, _path, receiver_aware_power_scale
from .topology import HospitalTopology

PRIORITIES = ("normal", "moderate", "critical")
POLICIES = ("random", "round_robin", "equal", "static_priority", "edf", "aoi", "aoi_reliability",
            "aoi_sparse", "predictive", "fair")


class InfrastructurePowerState(Enum):
    MAINS = "mains"
    UPS = "ups"
    GENERATOR = "generator"
    OFF = "off"


@dataclass(frozen=True)
class InfrastructurePowerConfig:
    """Configuration for hospital infrastructure power system."""
    # Mains power
    mains_available: bool = True
    
    # UPS (Uninterruptible Power Supply)
    ups_capacity_wh: float = 500.0  # 500 Wh UPS
    ups_initial_wh: float = 500.0
    ups_max_output_w: float = 2000.0  # 2 kW max output
    ups_efficiency: float = 0.9
    
    # Emergency generator
    generator_available: bool = True
    generator_start_delay_s: float = 10.0  # seconds to start
    generator_max_output_w: float = 5000.0  # 5 kW max output
    generator_fuel_hours: float = 24.0  # hours of fuel
    
    # Power priorities (lower number = higher priority)
    # Priority 1: ICU APs, essential network switches, hospital server
    # Priority 2: General ward APs, RIS controllers
    # Priority 3: RF charging antennas (can be shed)
    
    # Component power draws (watts)
    ap_power_w: float = 15.0  # Per access point
    poe_switch_power_w: float = 30.0  # Per PoE switch
    server_power_w: float = 200.0  # Hospital server
    ris_controller_power_w: float = 5.0  # Per RIS controller
    rf_charger_power_w: float = 4.0  # Per RF charger (max_charging_w)
    
    # ICU infrastructure gets priority power
    icu_ap_priority: int = 1
    icu_switch_priority: int = 1
    server_priority: int = 1
    general_ap_priority: int = 2
    general_switch_priority: int = 2
    ris_controller_priority: int = 2
    rf_charger_priority: int = 3


@dataclass
class InfrastructurePowerStateTracker:
    """Tracks the state of hospital infrastructure power."""
    config: InfrastructurePowerConfig
    time_s: float = 0.0
    mains_on: bool = True
    ups_energy_wh: float = 0.0
    generator_on: bool = False
    generator_fuel_wh: float = 0.0
    generator_started_at: float | None = None
    load_wh_consumed: float = 0.0
    
    # Component power states
    ap_powered: dict[tuple[int, int], bool] = field(default_factory=dict)  # (ward_id, ap_id) -> powered
    switch_powered: dict[int, bool] = field(default_factory=dict)  # ward_id -> powered
    server_powered: bool = True
    ris_controller_powered: dict[int, bool] = field(default_factory=dict)  # ward_id -> powered
    rf_charger_powered: dict[int, bool] = field(default_factory=dict)  # ward_id -> powered
    
    def __post_init__(self):
        self.ups_energy_wh = self.config.ups_initial_wh
        if self.config.generator_available:
            self.generator_fuel_wh = self.config.generator_fuel_hours * self.config.generator_max_output_w
    
    def get_power_source(self) -> InfrastructurePowerState:
        if self.mains_on:
            return InfrastructurePowerState.MAINS
        elif self.generator_on:
            return InfrastructurePowerState.GENERATOR
        elif self.ups_energy_wh > 0:
            return InfrastructurePowerState.UPS
        return InfrastructurePowerState.OFF
    
    def available_power_w(self) -> float:
        """Return available power in watts from current source."""
        source = self.get_power_source()
        if source == InfrastructurePowerState.MAINS:
            return float('inf')  # Mains assumed unlimited
        elif source == InfrastructurePowerState.GENERATOR:
            return self.config.generator_max_output_w
        elif source == InfrastructurePowerState.UPS:
            return self.config.ups_max_output_w
        return 0.0
    
    def calculate_load_w(self) -> float:
        """Calculate total infrastructure load in watts."""
        load = 0.0
        # APs
        for (ward_id, ap_id), powered in self.ap_powered.items():
            if powered:
                # ICU APs have priority
                ward_config = None  # Would need topology reference
                load += self.config.ap_power_w
        # Switches
        for ward_id, powered in self.switch_powered.items():
            if powered:
                load += self.config.poe_switch_power_w
        # Server
        if self.server_powered:
            load += self.config.server_power_w
        # RIS controllers
        for ward_id, powered in self.ris_controller_powered.items():
            if powered:
                load += self.config.ris_controller_power_w
        # RF chargers
        for ward_id, powered in self.rf_charger_powered.items():
            if powered:
                load += self.config.rf_charger_power_w
        return load
    
    def step(self, dt: float, mains_on: bool, topology=None):
        """Advance infrastructure power state by dt seconds."""
        self.time_s += dt
        self.mains_on = mains_on
        
        # Handle mains failure/restoration
        if not mains_on and self.generator_started_at is None and self.config.generator_available:
            # Start generator after delay
            self.generator_started_at = self.time_s + self.config.generator_start_delay_s
        
        if mains_on:
            # Mains restored - stop generator, recharge UPS
            self.generator_on = False
            self.generator_started_at = None
            # Infrastructure that was shed during a supply event is restored
            # when mains returns. Physical AP faults remain separately tracked
            # by HospitalSimulation.failed_aps.
            self.ap_powered = {key: True for key in self.ap_powered}
            self.switch_powered = {key: True for key in self.switch_powered}
            self.ris_controller_powered = {key: True for key in self.ris_controller_powered}
            self.rf_charger_powered = {key: True for key in self.rf_charger_powered}
            self.server_powered = True
            # Recharge UPS (simplified)
            self.ups_energy_wh = min(self.config.ups_capacity_wh, 
                                     self.ups_energy_wh + self.config.ups_max_output_w * dt / 3600.0 * self.config.ups_efficiency)
        
        # Check if generator should start
        if (self.generator_started_at is not None and 
            self.time_s >= self.generator_started_at and 
            not self.mains_on and self.generator_fuel_wh > 0):
            self.generator_on = True

        if self.available_power_w() > 0:
            # A newly started generator must restore loads shed while the UPS
            # was exhausted or unavailable, then normal priority shedding is
            # reapplied against the source's actual output rating.
            self.ap_powered = {key: True for key in self.ap_powered}
            self.switch_powered = {key: True for key in self.switch_powered}
            self.ris_controller_powered = {key: True for key in self.ris_controller_powered}
            self.rf_charger_powered = {key: True for key in self.rf_charger_powered}
            self.server_powered = True

        # Shed to the source's output limit before accounting for its load.
        self._manage_power_shedding(topology)
        
        # Generator fuel consumption
        if self.generator_on:
            load_w = self.calculate_load_w()
            fuel_consumed_wh = load_w * dt / 3600.0
            self.generator_fuel_wh = max(0.0, self.generator_fuel_wh - fuel_consumed_wh)
            if self.generator_fuel_wh <= 0:
                self.generator_on = False
        
        # UPS discharge
        source = self.get_power_source()
        if source == InfrastructurePowerState.UPS:
            load_w = self.calculate_load_w()
            energy_consumed_wh = load_w * dt / 3600.0 / self.config.ups_efficiency
            self.ups_energy_wh = max(0.0, self.ups_energy_wh - energy_consumed_wh)
            self.load_wh_consumed += energy_consumed_wh
        elif source == InfrastructurePowerState.GENERATOR:
            self.load_wh_consumed += self.calculate_load_w() * dt / 3600.0
        elif source == InfrastructurePowerState.MAINS:
            self.load_wh_consumed += self.calculate_load_w() * dt / 3600.0

    def telemetry(self):
        """Serializable, measured infrastructure power state and load."""
        return {
            "source": self.get_power_source().value,
            "mains_on": bool(self.mains_on),
            "generator_on": bool(self.generator_on),
            "generator_fuel_wh": float(self.generator_fuel_wh),
            "ups_energy_wh": float(self.ups_energy_wh),
            "load_w": float(self.calculate_load_w()),
            "load_wh_consumed": float(self.load_wh_consumed),
            "server_powered": bool(self.server_powered),
            "powered_aps": sum(self.ap_powered.values()),
            "total_aps": len(self.ap_powered),
            "powered_switches": sum(self.switch_powered.values()),
            "powered_ris_controllers": sum(self.ris_controller_powered.values()),
            "powered_rf_chargers": sum(self.rf_charger_powered.values()),
        }
        
    
    def _manage_power_shedding(self, topology=None):
        """Shed load based on priority when power is limited."""
        available_w = self.available_power_w()
        load_w = self.calculate_load_w()
        
        if load_w <= available_w or available_w == float('inf'):
            return  # No shedding needed
        
        # Need to shed load - turn off lowest priority components first
        # Priority 3: RF chargers
        if self.config.rf_charger_priority == 3:
            for ward_id in list(self.rf_charger_powered.keys()):
                if self.rf_charger_powered[ward_id] and load_w > available_w:
                    self.rf_charger_powered[ward_id] = False
                    load_w -= self.config.rf_charger_power_w
        
        # Priority 2: General APs, switches, RIS controllers (non-ICU)
        if load_w > available_w:
            # General ward APs (non-ICU)
            if topology:
                for ward in topology.wards:
                    if ward.config.kind == "general":
                        for ap_id in ward.access_points:
                            key = (ward.id, ap_id)
                            if self.ap_powered.get(key, False) and load_w > available_w:
                                self.ap_powered[key] = False
                                load_w -= self.config.ap_power_w
                        # General ward switch
                        if self.switch_powered.get(ward.id, False) and load_w > available_w:
                            self.switch_powered[ward.id] = False
                            load_w -= self.config.poe_switch_power_w
                        # RIS controller
                        if self.ris_controller_powered.get(ward.id, False) and load_w > available_w:
                            self.ris_controller_powered[ward.id] = False
                            load_w -= self.config.ris_controller_power_w
        
        # Priority 1: ICU APs, server, ICU switch - only shed as last resort
        if load_w > available_w:
            # ICU APs
            if topology:
                for ward in topology.wards:
                    if ward.config.kind == "icu":
                        for ap_id in ward.access_points:
                            key = (ward.id, ap_id)
                            if self.ap_powered.get(key, False) and load_w > available_w:
                                self.ap_powered[key] = False
                                load_w -= self.config.ap_power_w
                        # ICU switch
                        if self.switch_powered.get(ward.id, False) and load_w > available_w:
                            self.switch_powered[ward.id] = False
                            load_w -= self.config.poe_switch_power_w
            
            # Server
            if self.server_powered and load_w > available_w:
                self.server_powered = False
                load_w -= self.config.server_power_w

        if available_w <= 0.0:
            self.ap_powered = {key: False for key in self.ap_powered}
            self.switch_powered = {key: False for key in self.switch_powered}
            self.ris_controller_powered = {key: False for key in self.ris_controller_powered}
            self.rf_charger_powered = {key: False for key in self.rf_charger_powered}
            self.server_powered = False


def create_infrastructure_power_state(topology, config: InfrastructurePowerConfig) -> InfrastructurePowerStateTracker:
    """Initialize infrastructure power state from topology."""
    state = InfrastructurePowerStateTracker(config=config)
    
    # Initialize all components as powered
    for ward in topology.wards:
        for ap_id in ward.access_points:
            state.ap_powered[(ward.id, ap_id)] = True
        state.switch_powered[ward.id] = True
        state.ris_controller_powered[ward.id] = True
        state.rf_charger_powered[ward.id] = True
    
    state.server_powered = True
    return state


@dataclass(frozen=True)
class SimulationConfig:
    interval_s: float = .25
    # Opt-in packet completion events inside a control interval. False keeps
    # historical slot-end delivery and its archived results reproducible.
    event_driven_packets: bool = False
    ward_rate_bps: float = 96_000.
    ap_rate_bps: float = 64_000.
    max_patient_rate_bps: float = 32_000.
    min_patient_rate_bps: float = 250.
    packet_bits: int = 1024
    queue_limit: int = 6
    weights: tuple = (1., 5., 10.)
    deadlines_s: tuple = (8., 4., 2.)
    sampling_intervals_s: tuple = (1.5, .75, .25)
    adaptive_sampling: bool = False
    adaptive_sampling_min_s: tuple = (.50, .30, .15)
    adaptive_trigger_fraction: float = .5
    adaptive_age_target_s: tuple = (.40, .35, .30)
    adaptive_backpressure: bool = False
    adaptive_stale_replacement: bool = False
    adaptive_pending_expiry: bool = True  # deadline-bounded backpressure; False reproduces history
    # Fairness backstop: no patient stream may stay older than this at the
    # server, independent of its priority class. ``None`` keeps class targets.
    patient_aoi_target_s: float | None = None
    # Hard cap on the periodic inter-sample time of any class.
    sampling_interval_cap_s: float | None = None
    # AP association rule used when a ward action does not name one. Measured
    # choices: "balanced" (default), "sinr" (best instantaneous link) and
    # "sticky" (handover hysteresis).
    association_mode: str = "balanced"
    # Global multiplier on every sampling interval. 1.0 is the measured
    # deployment; larger values trade freshness for battery life.
    sampling_scale: float = 1.
    # Sensor power architecture. Historical runs keep the always-on idle draw;
    # ``duty_cycling`` replaces it with a deep-sleep floor plus active time.
    sleep_w: float = 5e-6
    active_w: float = .001
    duty_cycling: bool = False
    sample_active_s: float = .002
    tx_active_extra_s: float = .001
    # Transmission power control: a link with SINR above the target lowers its
    # transmit power and therefore its per-attempt energy. The resulting lower
    # SINR is used for the packet-success probability, so this cannot cheat.
    tx_power_control: bool = False
    tx_target_sinr: float = 10.
    # Association stability: hysteresis, minimum residence time and a switching
    # penalty reduce handovers by keeping a patient on a good-enough AP.
    handover_hysteresis_db: float = 0.
    min_residence_s: float = 0.
    handover_penalty: float = 0.
    # Link interruption after an AP change (disassociation, scan, association).
    # 0 keeps the historical instantaneous handover; dynamic configurations set
    # it from persistent ns-3 measurements (excess undelivered packets per event).
    handover_interruption_s: float = 0.
    # Optional ICU-only overrides allow a Critical stream that approaches its
    # AoI tail to reassociate more freely while general-ward handover stability
    # remains unchanged. None inherits the corresponding global setting.
    icu_handover_hysteresis_db: float | None = None
    icu_min_residence_s: float | None = None
    icu_handover_penalty: float | None = None
    initial_mix: tuple | None = (5, 3, 2)
    priority_change_probability: float = .002
    # Battery capacity per bed. ICU and general wards may use different
    # capacities; if set, general_battery_capacity_j overrides battery_capacity_j
    # for general wards only.
    battery_capacity_j: float = 10.
    general_battery_capacity_j: float | None = None
    initial_battery_j: float = 5.
    cold_start_j: float = .01
    idle_w: float = .0004
    leakage_w: float = 1e-6
    sample_j: float = 80e-6
    processing_j: float = 20e-6
    transmit_j: float = .0003
    reception_j: float = 25e-6
    retransmission_j: float = 15e-6
    backup_power: bool = False
    pmu_efficiency: float = .8
    charge_efficiency: float = .9
    fading_std_db: float = 2.
    rician_k: float = 12.
    lyapunov_violation_target: float = .1
    reuse_channels: int = 1
    reliability_exponent: float = .5
    max_attempts_per_interval: int = 8
    # Receiver sensitivity (ns-3 evidence: ThresholdPreambleDetectionModel ignores
    # frames below -82 dBm whatever their SINR). None preserves the historical
    # SINR-only model. When set, transmit power control keeps the received power
    # at least ``rx_sensitivity_margin_db`` above the floor, and a frame whose
    # received power is below the floor is not decoded.
    rx_sensitivity_dbm: float | None = None
    rx_sensitivity_margin_db: float = 3.
    # Dynamic network conditions (wardrl.hospital.dynamics), shared with persistent ns-3.
    # All rates/spreads default to zero, which keeps every static configuration unchanged.
    dynamic_shadowing_std_db: float = 0.
    dynamic_shadowing_tau_s: float = 5.
    dynamic_update_s: float = 1.
    dynamic_ap_failure_rate_per_s: float = 0.
    dynamic_ap_repair_s: tuple = (10., 30.)
    dynamic_escalation_rate_per_s: float = 0.
    dynamic_escalation_s: tuple = (60., 180.)
    dynamic_nakagami_m: float = 0.
    # Infrastructure power model
    ap_power_w: float = 8.
    switch_power_w: float = 5.
    ris_controller_power_w: float = 3.
    rf_charger_power_w: float = 10.
    server_power_w: float = 50.
    ups_capacity_wh: float = 1000.
    generator_capacity_w: float = 5000.
    ups_charging_efficiency: float = .9
    ups_discharging_efficiency: float = .9

    def __post_init__(self):
        positive = (self.interval_s, self.ward_rate_bps, self.ap_rate_bps,
                    self.max_patient_rate_bps, self.battery_capacity_j,
                    *self.weights, *self.deadlines_s, *self.sampling_intervals_s)
        if any(not isfinite(x) or x <= 0 for x in positive):
            raise ValueError("Rate, timing, priority and capacity values must be positive")
        if any(len(seq) != 3 for seq in (self.weights, self.deadlines_s, self.sampling_intervals_s,
                                         self.adaptive_sampling_min_s, self.adaptive_age_target_s)):
            raise ValueError("Each priority vector must have three entries")
        if self.initial_mix is not None and (len(self.initial_mix) != 3 or any(
                type(x) is not int or x < 0 for x in self.initial_mix) or not sum(self.initial_mix)):
            raise ValueError("Invalid initial priority mix")
        if (type(self.packet_bits) is not int or type(self.queue_limit) is not int
                or min(self.packet_bits, self.queue_limit) < 1):
            raise ValueError("Packet size and queue limit must be positive integers")
        if not 0 <= self.min_patient_rate_bps <= self.max_patient_rate_bps:
            raise ValueError("Invalid minimum patient rate")
        if any(not isfinite(x) or x < 0 for x in (self.idle_w, self.leakage_w, self.sample_j,
                                                self.processing_j, self.transmit_j, self.fading_std_db,
                                                self.reception_j, self.retransmission_j, self.rician_k)):
            raise ValueError("Energy costs and fading spread must be nonnegative")
        if any(not 0 <= x <= 1 for x in (self.priority_change_probability, self.pmu_efficiency,
                                        self.charge_efficiency, self.lyapunov_violation_target)):
            raise ValueError("Invalid probability or efficiency")
        if not 0 <= self.initial_battery_j <= self.battery_capacity_j or not (
                0 <= self.cold_start_j <= self.battery_capacity_j):
            raise ValueError("Invalid initial battery or cold-start level")
        if type(self.reuse_channels) is not int or self.reuse_channels < 1:
            raise ValueError("reuse_channels must be a positive integer")
        if not 0 <= self.reliability_exponent <= 2:
            raise ValueError("Invalid reliability exponent")
        if type(self.max_attempts_per_interval) is not int or self.max_attempts_per_interval < 1:
            raise ValueError("Invalid attempt limit")
        if self.rx_sensitivity_dbm is not None and not (isfinite(self.rx_sensitivity_dbm)
                                                        and isfinite(self.rx_sensitivity_margin_db)
                                                        and self.rx_sensitivity_margin_db >= 0):
            raise ValueError("Invalid receiver sensitivity")
        if not 0 < self.adaptive_trigger_fraction <= 2:
            raise ValueError("adaptive_trigger_fraction must be in (0, 2]")
        dynamic = (self.dynamic_shadowing_std_db, self.dynamic_shadowing_tau_s, self.dynamic_ap_failure_rate_per_s,
                   self.dynamic_escalation_rate_per_s, self.dynamic_nakagami_m,
                   *self.dynamic_ap_repair_s, *self.dynamic_escalation_s)
        if (any(not isfinite(x) or x < 0 for x in dynamic) or not isfinite(self.dynamic_update_s)
                or self.dynamic_update_s <= 0 or len(self.dynamic_ap_repair_s) != 2
                or len(self.dynamic_escalation_s) != 2
                or self.dynamic_ap_repair_s[0] > self.dynamic_ap_repair_s[1]
                or self.dynamic_escalation_s[0] > self.dynamic_escalation_s[1]
                or 0 < self.dynamic_nakagami_m < .5):
            raise ValueError("Invalid dynamic scenario parameters")
        if self.patient_aoi_target_s is not None and not (
                isfinite(self.patient_aoi_target_s) and self.patient_aoi_target_s > 0):
            raise ValueError("patient_aoi_target_s must be positive or None")
        if self.sampling_interval_cap_s is not None and not (
                isfinite(self.sampling_interval_cap_s) and self.sampling_interval_cap_s > 0):
            raise ValueError("sampling_interval_cap_s must be positive or None")
        if self.association_mode not in {"balanced", "sinr", "sticky"}:
            raise ValueError("association_mode must be balanced, sinr or sticky")
        if not (isfinite(self.sampling_scale) and .25 <= self.sampling_scale <= 4.):
            raise ValueError("sampling_scale must be in [0.25, 4]")
        nonnegative = (self.sleep_w, self.active_w, self.sample_active_s,
                       self.tx_active_extra_s, self.tx_target_sinr,
                       self.handover_hysteresis_db, self.min_residence_s,
                       self.handover_penalty, self.handover_interruption_s)
        optional_nonnegative = (self.icu_handover_hysteresis_db,
                                self.icu_min_residence_s,
                                self.icu_handover_penalty)
        if (any(not isfinite(x) or x < 0 for x in nonnegative) or
                any(x is not None and (not isfinite(x) or x < 0)
                    for x in optional_nonnegative)):
            raise ValueError("Sensor-power and handover parameters must be nonnegative")
        if self.active_w < self.sleep_w:
            raise ValueError("active_w must be at least sleep_w")
        if self.tx_power_control and self.tx_target_sinr <= 0:
            raise ValueError("tx_target_sinr must be positive")


def sampling_controls(config, priority, ward_scale=1.):
    """Return the adaptive sampling interval, cooldown and AoI trigger.

    This is the single authoritative formula for the Python training
    environment and the persistent ns-3 evaluator. Keeping it in one place
    prevents the two simulators from drifting apart whenever the workload is
    tuned, which previously changed the ns-3 trigger without changing training.
    """
    priority = int(priority)
    scale = (float(np.clip(ward_scale, .25, 3.)) if isfinite(ward_scale) else 1.)
    scale *= config.sampling_scale
    interval = config.sampling_intervals_s[priority] * scale
    if config.sampling_interval_cap_s is not None:
        interval = min(interval, config.sampling_interval_cap_s)
    cooldown = config.adaptive_sampling_min_s[priority] * scale
    target = config.adaptive_age_target_s[priority] * scale
    if config.patient_aoi_target_s is not None:
        # The individual cap includes one integration tick of transport delay,
        # so a sample triggered at the target still arrives inside the cap.
        target = min(target, max(1e-3, config.patient_aoi_target_s - config.interval_s))
    threshold = min(config.adaptive_trigger_fraction * config.deadlines_s[priority], target)
    return {"interval_s": interval, "cooldown_s": cooldown, "threshold_s": threshold}


def adaptive_sampling_decision(now_s, timer_due_s, latest_generation_s, last_sample_s,
                               interval_s, cooldown_s, threshold_s, queue_pending,
                               retry_cap_s):
    """Canonical adaptive sampler transition shared with the ns-3 trace oracle.

    Times are simulation seconds. The caller owns energy admission and packet
    delivery; ``latest_generation_s`` must therefore advance only after a valid
    server delivery. ``queue_pending`` represents an undelivered application
    sample, not a MAC retry count.
    """
    now_s = float(now_s)
    if now_s + 1e-9 >= float(timer_due_s):
        if queue_pending:
            return False, now_s + min(float(cooldown_s), float(retry_cap_s)), 'backpressure'
        return True, now_s + float(interval_s), 'periodic'
    if (not queue_pending
            and now_s - float(latest_generation_s) + 1e-9 >= float(threshold_s)
            and now_s + 1e-9 >= float(last_sample_s) + float(cooldown_s)):
        return True, now_s + float(cooldown_s), 'age-trigger'
    return False, float(timer_due_s), 'wait'


@dataclass
class Patient:
    priority: int
    battery_j: float
    latest_generation_s: float
    next_sample_s: float
    last_sample_s: float = 0.
    admitted_s: float = 0.
    start_priority: int = 0
    has_delivery: bool = False
    priority_history: deque = field(default_factory=lambda: deque(maxlen=128))
    queue: deque = field(default_factory=deque)
    queue_sequences: deque = field(default_factory=deque)
    pending_expiry_s: dict = field(default_factory=dict)
    ap: int | None = None
    last_service_s: float = 0.
    retry_generation_s: float | None = None
    credit_bits: float = 0.
    offered: int = 0
    attempted: int = 0
    received: int = 0
    buffered_delivered: int = 0
    buffered_attempted: int = 0
    duplicate_deliveries: int = 0
    discarded: int = 0
    expired: int = 0
    handovers: int = 0
    last_handover_s: float = 0.
    link_blocked_until_s: float = 0.
    aoi_integral: float = 0.
    age_duration_s: float = 0.
    peak_aoi_s: float = 0.
    steady_peak_aoi_s: float = 0.
    energy_net_history: deque = field(default_factory=lambda: deque(maxlen=240))
    violations: int = 0
    violation_debt: float = 0.
    # Offline buffering when communication is unavailable
    buffer: deque = field(default_factory=lambda: deque(maxlen=50))  # (priority, sequence, generation_s)
    buffered_count: int = 0
    buffer_overflows: int = 0
    sequence_number: int = 0
    last_delivered_sequence: int = 0
    telemetry: dict = field(default_factory=dict)

    def receive(self, generated_s, received_s):
        if (isfinite(received_s) and self.admitted_s <= generated_s <= received_s
                and (not self.has_delivery or self.latest_generation_s < generated_s)):
            self.latest_generation_s = generated_s
            self.has_delivery = True
            return True
        return False


@dataclass(frozen=True)
class WardAction:
    code: int | None = None
    charging_fraction: float = 1.
    rate_fraction: float = 1.
    active_aps: tuple[int, ...] | None = None
    patient_weights: dict[int, float] | None = None
    associations: dict[int, int] | None = None
    ap_limit: int | None = None
    max_packets: float | None = None
    # Joint-control actions: trade freshness against energy per ward, and pick
    # how patients are attached to the ward access points.
    sampling_scale: float = 1.
    association_mode: str | None = None


class HospitalSimulation:
    def __init__(self, topology=None, config=SimulationConfig(), radio=RadioConfig(), seed=1,
                 rectenna=None, infrastructure_power_config=None):
        self.topology = HospitalTopology() if topology is None else topology
        self.config = config
        self.radio_config = radio
        if rectenna is None:
            rectenna = (CalibratedRectenna.load(DEFAULT_TABLE, radio.charging_hz)
                        if radio.charging_hz == 5.8e9 and DEFAULT_TABLE.is_file()
                        else RectennaParams(1e-6, .002, .55, 1.))
        self.rectenna = rectenna
        streams = np.random.SeedSequence(seed).spawn(4)
        self.conditions, self.fading, self.packet_rng, self.scheduling = map(np.random.default_rng, streams)
        self.time_s = 0.
        self.patients = {}
        self.radios = {}
        self.cross_links = {}
        self.failed_aps = set()
        self.failed_chargers = set()
        self.failed_ris = set()
        self.failed_switches = set()
        self.server_failed = False
        self.events = deque(maxlen=512)
        self.active_aps = {}
        self.ward_controls = {}
        self.transmissions_suspended = False
        self.infrastructure_power = None
        self.mains_on = True
        if infrastructure_power_config is not None:
            self.infrastructure_power = create_infrastructure_power_state(
                self.topology, infrastructure_power_config)
            self.mains_on = infrastructure_power_config.mains_available
        self._synchronize()
        from .dynamics import DynamicScenario, dynamics_enabled
        self.dynamics = (DynamicScenario(self.topology, config, seed, self.icu_bed_ids,
                                         {pid: patient.priority for pid, patient in self.patients.items()})
                         if dynamics_enabled(config) else None)
        self._dynamic_failed = set()
        # Training-only phase shift of the dynamic scenario (0 in every evaluation).
        self.dynamics_offset_s = 0.

    def _apply_dynamics(self, now):
        """Apply the shared dynamic scenario (AP faults, deterioration) for this step."""
        scenario = self.dynamics.advance_to(now + self.dynamics_offset_s)
        failed = scenario.failed_aps()
        for ward_id, ap_id in self._dynamic_failed - failed:
            self.set_component_failure("ap", False, ward_id=ward_id, ap_id=ap_id)
        for ward_id, ap_id in failed - self._dynamic_failed:
            self.set_component_failure("ap", True, ward_id=ward_id, ap_id=ap_id)
        self._dynamic_failed = failed
        for pid in scenario.eligible:
            priority = scenario.priority(pid)
            if pid in self.patients and priority is not None and self.patients[pid].priority != priority:
                self.set_priority(pid, PRIORITIES[priority], "dynamic")

    def set_mains_power(self, available):
        """Set hospital mains state for the next simulation interval."""
        self.mains_on = bool(available)

    def set_component_failure(self, component, failed, ward_id=None, ap_id=None):
        """Inject or clear a modeled infrastructure component fault."""
        if component == "server":
            self.server_failed = bool(failed)
            return
        ward = next((item for item in self.topology.wards if item.id == ward_id), None)
        if ward is None:
            raise ValueError("Unknown ward")
        if component == "ap":
            if ap_id not in ward.access_points:
                raise ValueError("Unknown AP")
            key = (ward_id, ap_id)
            (self.failed_aps.add if failed else self.failed_aps.discard)(key)
            return
        targets = {"rf_charger": self.failed_chargers, "ris": self.failed_ris,
                   "poe_switch": self.failed_switches}
        if component not in targets:
            raise ValueError("Unknown component")
        (targets[component].add if failed else targets[component].discard)(ward_id)

    def _synchronize(self):
        ward_ids = {ward.id for ward in self.topology.wards}
        self.radios = {key: value for key, value in self.radios.items() if key in ward_ids}
        self.active_aps = {key: value for key, value in self.active_aps.items() if key in ward_ids}
        self.ward_controls = {key: value for key, value in self.ward_controls.items() if key in ward_ids}
        bed_ids = {bed.id for ward in self.topology.wards for bed in ward.beds}
        self.patients = {key: value for key, value in self.patients.items() if key in bed_ids}
        self.failed_chargers.intersection_update(ward_ids)
        self.failed_ris.intersection_update(ward_ids)
        self.failed_switches.intersection_update(ward_ids)
        ap_keys = {(ward.id, ap) for ward in self.topology.wards for ap in ward.access_points}
        self.failed_aps.intersection_update(ap_keys)
        if self.infrastructure_power is not None:
            state = self.infrastructure_power
            for ward_id in ward_ids:
                state.switch_powered.setdefault(ward_id, True)
                state.ris_controller_powered.setdefault(ward_id, True)
                state.rf_charger_powered.setdefault(ward_id, True)
            state.switch_powered = {k: v for k, v in state.switch_powered.items() if k in ward_ids}
            state.ris_controller_powered = {k: v for k, v in state.ris_controller_powered.items()
                                            if k in ward_ids}
            state.rf_charger_powered = {k: v for k, v in state.rf_charger_powered.items()
                                        if k in ward_ids}
            for key in ap_keys:
                state.ap_powered.setdefault(key, True)
            state.ap_powered = {k: v for k, v in state.ap_powered.items() if k in ap_keys}
        # Track ICU beds for static critical priority enforcement
        self.icu_bed_ids = {bed.id for ward in self.topology.wards
                            if ward.config.kind == "icu" for bed in ward.beds}
        for ward in self.topology.wards:
            previous = self.radios.get(ward.id)
            if previous is None or previous.ward is not ward:
                self.radios[ward.id] = WardRadio(ward, self.radio_config)
            mix = self.config.initial_mix
            if mix is not None and sum(mix) == len(ward.beds):
                initial = self.conditions.permutation(np.repeat(np.arange(3), mix))
            elif mix is not None:
                initial = self.conditions.choice(3, size=len(ward.beds), p=np.asarray(mix) / sum(mix))
            else:
                initial = np.zeros(len(ward.beds), dtype=int)
            for bed, priority in zip(ward.beds, initial):
                if bed.id not in self.patients:
                    # ICU patients are permanently Critical
                    if bed.id in self.icu_bed_ids:
                        priority = 2  # Critical
                    patient = Patient(int(priority), self.config.initial_battery_j, self.time_s,
                                      self.time_s, admitted_s=self.time_s, start_priority=int(priority),
                                      last_service_s=self.time_s)
                    patient.priority_history.append((self.time_s, PRIORITIES[priority], "initial"))
                    self.patients[bed.id] = patient

        previous_links = self.cross_links
        self.cross_links = {}
        rf = self.radio_config
        for target in self.radios.values():
            aps = np.asarray(tuple(target.ward.access_points.values()))
            for source in self.radios.values():
                if source is target:
                    continue
                key = (source.ward.id, target.ward.id)
                previous = previous_links.get(key)
                if previous is not None and previous[:2] == (source, target):
                    self.cross_links[key] = previous
                    continue
                sensors = np.asarray([bed.sensor for bed in source.ward.beds]).reshape(-1, 3)
                gain = abs(_path(sensors[:, None, :], aps, LIGHT_SPEED / rf.communication_hz)) ** 2
                leakage = abs(_path(source.ward.charger, aps, LIGHT_SPEED / rf.charging_hz)) ** 2
                self.cross_links[key] = (source, target, gain, leakage)

    def change_topology(self, operation, **kwargs):
        # The simulation is synchronous. A caller applies changes between step calls.
        original = self.topology
        # Stage validation on a shallow topology copy. Ward and bed records are
        # immutable, so this does not clone patient or radio state.
        from copy import copy
        staged = copy(original)
        staged._wards = dict(original._wards)
        result = staged.change(operation, **kwargs)
        for ward in staged.wards:
            previous = self.radios.get(ward.id)
            if previous is None or previous.ward is not ward:
                WardRadio(ward, self.radio_config)
        self.topology = staged
        self._synchronize()
        return result

    def set_priority(self, patient_id, priority, source="manual"):
        patient = self.patients[patient_id]
        index = PRIORITIES.index(priority)
        # ICU patients remain permanently Critical; reject any downgrade
        if patient_id in self.icu_bed_ids and index != 2:
            return
        if patient.priority != index:
            patient.priority = index
            patient.next_sample_s = min(patient.next_sample_s, self.time_s)
            patient.priority_history.append((self.time_s, priority, source))

    def _controls(self, ward, action):
        radio = self.radios[ward.id]
        power = self.infrastructure_power
        available = tuple(ap for ap in radio.ap_ids if (ward.id, ap) not in self.failed_aps
                          and ward.id not in self.failed_switches
                          and (power is None or (
                              power.ap_powered.get((ward.id, ap), False)
                              and power.switch_powered.get(ward.id, False))))
        active = available if action.active_aps is None else tuple(ap for ap in available if ap in action.active_aps)
        if ward.config.kind == "icu":
            primary = tuple(ap for ap in available if ap in (1, 2))
            if primary:
                requested_primary = tuple(ap for ap in active if ap in (1, 2))
                active = requested_primary or primary
            else:
                # AP-3 is redundant and becomes active only after both primary
                # radios are failed or unpowered.
                active = (3,) if 3 in available else ()
        if type(action.ap_limit) is int and len(active) > max(1, action.ap_limit):
            weights = np.array([self.config.weights[self.patients[bed.id].priority] for bed in ward.beds])
            indices = [radio.ap_ids.index(ap) for ap in active]
            coverage = np.log1p((abs(radio.reflected[:, :, indices]) ** 2).max(axis=0) * 1e8)
            ranking = np.argsort(-(weights @ coverage), kind="stable")
            active = tuple(active[index] for index in ranking[:max(1, action.ap_limit)])
        code = action.code
        if power is not None and not power.ris_controller_powered.get(ward.id, False):
            # Passive surfaces retain their last programmed phase when the
            # controller loses power. This is an explicit latching-state model.
            code = self.ward_controls.get(ward.id, {}).get("code", code)
        if type(code) is not int or not 0 <= code < len(radio.codebook):
            # Deployment default: the geometry coverage code. This is the same
            # rule the "geometry" supervisor uses, so scheduling baselines
            # (aoi, edf, equal, ...) are compared under an identical passive RIS
            # configuration and only their scheduling differs.
            code = radio.coverage_code()
        fraction = action.charging_fraction
        charging = self.radio_config.max_charging_w * (float(np.clip(fraction, 0, 1))
                                                        if isfinite(fraction) else 0.)
        if ward.id in self.failed_chargers or (power is not None and
                                                not power.rf_charger_powered.get(ward.id, False)):
            charging = 0.
        return code, active, charging

    @staticmethod
    def _buffer_sample(patient, priority, sequence, generated_s):
        if any(item[1] == sequence for item in patient.buffer):
            return
        if len(patient.buffer) >= patient.buffer.maxlen:
            patient.buffer_overflows += 1
            return
        patient.buffer.append((priority, sequence, generated_s))
        patient.buffered_count = len(patient.buffer)

    def _score(self, method, patient, sinr, draw, time, success=1.):
        if method == "random":
            return .01 + draw
        if method == "equal":
            return 1.
        if method == "round_robin":
            return 1. + (time - patient.last_service_s) / self.config.interval_s
        weight = self.config.weights[patient.priority]
        if method == "static_priority":
            return self.config.weights[patient.start_priority]
        deadline = self.config.deadlines_s[patient.priority]
        age = time - patient.latest_generation_s
        if method == "edf":
            return -(patient.queue[-1] + deadline)
        if method == "aoi_reliability":
            # Age/urgency first, then the expected number of attempts a delivery
            # needs. Allocating rate proportional to attempts_needed^(-beta)
            # converts a fixed error probability into a near-deterministic
            # delivery time, which is what the AoI tail actually measures.
            attempts_needed = 1. / max(success, 1e-3)
            return weight * (1. + age / deadline) * (1. + min(len(patient.queue), 4) / 4
                                                     ) * attempts_needed ** self.config.reliability_exponent
        if method == "aoi_sparse":
            # Interference-aware AoI priority. One packet per interval keeps the
            # per-ward airtime duty low, which protects SINR for every ward that
            # shares the 20 MHz channel.
            return weight * (1. + age / deadline) * (1. + min(len(patient.queue), 4) / 4)
        if method == "fair":
            # Individual fairness backstop. The class weight still sets the
            # baseline order, but any stream that approaches the individual AoI
            # cap receives a rapidly growing urgency independent of its class,
            # so a low-priority stream cannot stay old while critical streams
            # are served. The knee keeps the weighted objective unchanged for
            # streams that are comfortably fresh.
            target = self.config.patient_aoi_target_s or .5
            over = max(0., age / target - .6)
            return (weight * (1. + age / deadline) * (1. + 6. * over ** 2)
                    * (1. + min(len(patient.queue), 4) / 4))
        if method == "predictive":
            # One-step lookahead over the next interval. A patient is urgent if
            # (a) it is stale now, (b) it is predicted to be stale or over its
            # deadline before the next scheduling opportunity, and (c) the
            # current channel state makes a successful delivery likely. The
            # success probability replaces the scheduler's usual assumption
            # that every attempt is delivered.
            horizon = age + self.config.interval_s
            risk = 1. + max(0., (horizon - deadline) / max(deadline, 1e-9))
            return (weight * (.25 + success) * (.5 + horizon / deadline) * risk
                    * (1. + min(len(patient.queue), 4) / 4))
        return weight * (1. + age / deadline) * (1. + min(len(patient.queue), 4) / 4) * (
            .15 + min(1., np.log1p(sinr) / 4))

    @staticmethod
    def _allocate(scores, caps, budget, minimum=0., ordered=False):
        guaranteed = np.minimum(caps, minimum)
        guaranteed_sum = guaranteed.sum()
        rates = guaranteed * min(1., budget / guaranteed_sum) if guaranteed_sum else guaranteed
        remaining = max(0., budget - rates.sum())
        if ordered:
            indices = np.argsort(-scores, kind="stable")
            demand = (caps - rates)[indices]
            preceding = np.cumsum(demand) - demand
            rates[indices] += np.minimum(demand, np.maximum(0., remaining - preceding))
            return rates
        eligible = caps > rates
        while remaining > 1e-9 and eligible.any():
            weights = np.where(eligible, scores, 0.)
            assigned = np.minimum(caps - rates, remaining * weights / weights.sum())
            rates += assigned
            if assigned.sum() <= 1e-9:
                break
            remaining -= assigned.sum()
            eligible = caps - rates > 1e-9
        return rates

    def step(self, policy="aoi", actions=None):
        if policy not in POLICIES:
            raise ValueError("Unknown scheduling policy")
        actions = actions or {}
        config = self.config
        now = self.time_s
        end = now + config.interval_s
        if getattr(self, "dynamics", None) is not None:
            self._apply_dynamics(now)
        if self.infrastructure_power is not None:
            self.infrastructure_power.step(config.interval_s, self.mains_on, self.topology)
        wards = self.topology.wards
        controls = {ward.id: self._controls(ward, actions.get(ward.id, WardAction())) for ward in wards}
        self.active_aps = {key: value[1] for key, value in controls.items()}
        self.ward_controls = {key: {"code": value[0], "charging_w": value[2]} for key, value in controls.items()}
        traffic = {ward.id: np.array([self.patients[bed.id].telemetry.get("used_airtime_fraction", 0.)
                                      for bed in ward.beds]) for ward in wards}
        for ward in wards:
            self._step_ward(ward, controls, actions.get(ward.id, WardAction()), policy, now, end, traffic)
        self.time_s = end
        return self.snapshot()

    def _step_ward(self, ward, controls, action, policy, now, end, traffic):
        config = self.config
        rf = self.radio_config
        radio = self.radios[ward.id]
        code, active, charge_w = controls[ward.id]
        dt = config.interval_s
        communication_fraction = 1. - rf.charging_duty if rf.coexistence == "time_switching" else 1.
        charging_fraction = rf.charging_duty if rf.coexistence == "time_switching" else 1.
        leak = 0. if rf.coexistence == "time_switching" else (
            1. if abs(rf.charging_hz - rf.communication_hz) < rf.bandwidth_hz / 2
            else 10 ** (-rf.adjacent_isolation_db / 10))
        noise = noise_power_w(rf.bandwidth_hz, 7.)
        sensitivity_w = (None if config.rx_sensitivity_dbm is None
                         else 1e-3 * 10 ** (config.rx_sensitivity_dbm / 10))

        def detected(index, ap_index):
            # Frames below the receiver floor are not detected (always true when disabled).
            if sensitivity_w is None or ap_index is None:
                return True
            return rf.sensor_power_w * power_scale[index] * gains[index, ap_index] >= sensitivity_w
        interference = charge_w * radio.charger_gain[code] * leak
        wall_gain = 10 ** (-rf.interward_wall_db / 10)
        channel = (ward.id - 1) % config.reuse_channels
        for other in self.topology.wards:
            if other.id == ward.id:
                continue
            # Co-channel reuse planning: only wards on the same RF channel share
            # the 20 MHz band. With reuse_channels=1 every ward co-channel,
            # which preserves the historical model exactly.
            if config.reuse_channels > 1 and (other.id - 1) % config.reuse_channels != channel:
                continue
            other_charge = controls[other.id][2]
            # Previous-slot duty provides a causal approximation to overlapping ward traffic.
            duty = traffic[other.id]
            _, _, gain, leakage = self.cross_links[other.id, ward.id]
            interference += wall_gain * (
                other_charge * 10 ** (rf.charger_gain_db / 10) * leak * leakage
                + rf.sensor_power_w * (duty @ gain))
        count = len(ward.beds)
        fading = 10 ** (self.fading.normal(0, config.fading_std_db, (count, len(radio.ap_ids))) / 10)
        k = config.rician_k
        diffuse = (self.fading.standard_normal(fading.shape) + 1j * self.fading.standard_normal(fading.shape))
        rician = (np.sqrt(k) + diffuse / np.sqrt(2)) / np.sqrt(k + 1)
        if ward.id in self.failed_ris:
            gains = np.abs(radio.blocked_direct * rician) ** 2 * fading
        else:
            gains = np.abs(radio.communication(code) * rician) ** 2 * fading
        shadow = (self.dynamics.ward_shadow_linear(ward.id, [bed.id for bed in ward.beds], radio.ap_ids) if getattr(self, "dynamics", None) is not None
                  else None)
        if shadow is not None:
            gains = gains * shadow
        sinr = rf.sensor_power_w * gains / (noise + interference)
        if ward.id in self.failed_ris:
            best_static_gain = np.abs(radio.blocked_direct) ** 2
        else:
            alternative_fields = radio.reflected + radio.blocked_direct if rf.direct else radio.reflected
            best_static_gain = (np.abs(alternative_fields) ** 2).max(axis=0)
        if shadow is not None:
            best_static_gain = best_static_gain * shadow
        best_snr = (rf.sensor_power_w * best_static_gain / noise).max(axis=1)
        active_indices = [radio.ap_ids.index(ap) for ap in active]
        best_candidate_sinr = ((rf.sensor_power_w * best_static_gain[:, active_indices] /
                                (noise + interference[active_indices])).max(axis=1)
                               if active_indices else np.zeros(count))
        patients = [self.patients[bed.id] for bed in ward.beds]
        draws = self.scheduling.random(count)
        delivery_draws = self.packet_rng.random((count, config.queue_limit))
        rates = np.zeros(count)
        caps = np.zeros(count)
        achievable = np.zeros(count)
        scores = np.ones(count)
        spending = np.zeros(count)
        loads = dict.fromkeys(active, 0)
        outage = np.zeros(count, dtype=bool)
        desired = action.associations or {}
        patient_weights = action.patient_weights or {}
        sampling_energy = config.sample_j + config.processing_j
        if config.duty_cycling:
            # The sample front end is awake only for the acquisition itself.
            sampling_energy += config.active_w * config.sample_active_s
        transmission_energy = config.transmit_j + config.reception_j
        if config.duty_cycling:
            transmission_energy += config.active_w * config.tx_active_extra_s
        power_scale = np.ones(count)
        transition_draws = self.conditions.random(count)
        for index, (bed, patient) in enumerate(zip(ward.beds, patients)):
            # ICU patients have static Critical priority; skip synthetic transitions
            if bed.id not in self.icu_bed_ids:
                if transition_draws[index] < config.priority_change_probability:
                    new = int(self.conditions.choice([i for i in range(3) if i != patient.priority]))
                    self.set_priority(bed.id, PRIORITIES[new], "synthetic")
            floor_w = config.sleep_w if config.duty_cycling else config.idle_w
            spending[index] = (floor_w * dt if config.backup_power
                               else min(patient.battery_j, floor_w * dt))
            ready = patient.battery_j >= config.cold_start_j or config.backup_power
            controls = sampling_controls(config, patient.priority, action.sampling_scale)
            interval = controls["interval_s"]
            cooldown = controls["cooldown_s"]
            threshold = controls["threshold_s"]
            if config.adaptive_backpressure and config.adaptive_pending_expiry:
                while patient.queue and patient.pending_expiry_s.get(patient.queue_sequences[0], patient.queue[0] + config.deadlines_s[patient.priority]) <= now + 1e-9:
                    expired_generation = patient.queue.popleft()
                    patient.pending_expiry_s.pop(patient.queue_sequences.popleft(), None)
                    patient.discarded += 1
                    patient.expired += 1
                    if patient.retry_generation_s == expired_generation:
                        patient.retry_generation_s = None
                    self.events.append({"time_s": now, "ward": ward.id, "bed": bed.id,
                                        "kind": "application_expired", "generation_s": expired_generation})
            sample_due, next_sample_s, trigger_reason = adaptive_sampling_decision(
                now, patient.next_sample_s, patient.latest_generation_s, patient.last_sample_s,
                interval, cooldown, threshold if config.adaptive_sampling else float('inf'),
                bool(config.adaptive_backpressure and patient.queue), config.interval_s)
            if sample_due:
                patient.next_sample_s = next_sample_s
                if ready and (config.backup_power
                              or patient.battery_j >= spending[index] + sampling_energy):
                    spending[index] += sampling_energy
                    patient.offered += 1
                    if config.adaptive_stale_replacement and patient.queue:
                        patient.discarded += len(patient.queue)
                        patient.queue.clear()
                        patient.queue_sequences.clear()
                        patient.pending_expiry_s.clear()
                    elif len(patient.queue) == config.queue_limit:
                        patient.queue.popleft()
                        patient.pending_expiry_s.pop(patient.queue_sequences.popleft(), None)
                        patient.discarded += 1
                    patient.sequence_number += 1
                    sequence = patient.sequence_number
                    patient.queue.append(now)
                    patient.queue_sequences.append(sequence)
                    if config.adaptive_backpressure and config.adaptive_pending_expiry:
                        patient.pending_expiry_s[sequence] = now + config.deadlines_s[patient.priority]
                    patient.last_sample_s = now
                    patient.next_sample_s = now + interval
                    if (not active or self.transmissions_suspended
                            or self.server_failed
                            or (self.infrastructure_power is not None
                                and not self.infrastructure_power.server_powered)):
                        self._buffer_sample(patient, PRIORITIES[patient.priority], sequence, now)
                else:
                    outage[index] = True
            else:
                patient.next_sample_s = next_sample_s
                if (trigger_reason == 'age-trigger' and ready and (config.backup_power
                        or patient.battery_j >= spending[index] + sampling_energy)):
                    spending[index] += sampling_energy
                    patient.offered += 1
                    patient.sequence_number += 1
                    sequence = patient.sequence_number
                    patient.queue.append(now)
                    patient.queue_sequences.append(sequence)
                    patient.last_sample_s = now
                    if (not active or self.transmissions_suspended
                            or self.server_failed
                            or (self.infrastructure_power is not None
                                and not self.infrastructure_power.server_powered)):
                        self._buffer_sample(patient, PRIORITIES[patient.priority], sequence, now)
                elif trigger_reason == 'age-trigger':
                    outage[index] = True
        association_mode = (action.association_mode
                            if action.association_mode in {"balanced", "sinr", "sticky"}
                            else config.association_mode)
        
        # ICU ward: AP-1/AP-2 are preferred active radios and AP-3 is the
        # redundant radio. ``active`` was already filtered by AP/switch power
        # and physical-failure state, so failover can never select an unpowered
        # or failed AP.
        if ward.config.kind == "icu":
            # ICU has 3 installed APs; AP-3 is selected only when neither
            # primary AP is available.
            preferred_active = {ap for ap in active if ap <= 2}
            if preferred_active:
                active = tuple(sorted(preferred_active))
        
        association_order = sorted(range(count), key=lambda i: (
            -self.config.weights[patients[i].priority],
            -(now - patients[i].latest_generation_s), ward.beds[i].id))
        for index in association_order:
            bed, patient = ward.beds[index], patients[index]
            ready = patient.battery_j >= config.cold_start_j or config.backup_power
            previous = patient.ap
            icu_critical = ward.config.kind == "icu" and patient.priority == 2
            hysteresis_db = (config.icu_handover_hysteresis_db
                             if icu_critical and config.icu_handover_hysteresis_db is not None
                             else config.handover_hysteresis_db)
            residence_s = (config.icu_min_residence_s
                           if icu_critical and config.icu_min_residence_s is not None
                           else config.min_residence_s)
            handover_cost = (config.icu_handover_penalty
                             if icu_critical and config.icu_handover_penalty is not None
                             else config.handover_penalty)
            if active:
                def quality(ap, index=index):
                    local = np.log1p(sinr[index, radio.ap_ids.index(ap)])
                    if (sensitivity_w is not None and rf.sensor_power_w * gains[index, radio.ap_ids.index(ap)]
                            < sensitivity_w * 10 ** (config.rx_sensitivity_margin_db / 10)):
                        # As in ns-3, a station cannot hold an association with an AP
                        # whose frames arrive below the preamble-detection floor
                        # (with the TPC margin). Such APs rank below every usable one.
                        return -1e6 + local
                    if association_mode == "sinr":
                        # Best instantaneous link; may concentrate load.
                        value = local * (1.15 if ap == previous else 1.)
                    elif association_mode == "sticky":
                        # Strong hysteresis: fewer handovers, at some SINR cost.
                        value = local / (1 + loads[ap]) * (2.5 if ap == previous else 1.)
                    else:
                        value = local / (1 + loads[ap]) * (1.15 if ap == previous else 1.)
                    if hysteresis_db and ap == previous:
                        # Require a new AP to beat the current one by this margin.
                        # The quality is log1p(SINR), so adding dB*ln(10)/10 is a
                        # true decibel margin in the high-SINR regime.
                        value += hysteresis_db * 0.2302585093
                    if handover_cost and ap != previous:
                        value -= handover_cost
                    return value
                suggested = desired.get(bed.id)
                if self.topology.config.mode == "static" and previous in active:
                    # Static plan: the association decided when the ward was
                    # commissioned is kept for the whole run. A dynamic plan is
                    # free to reassociate every interval.
                    patient.ap = previous
                elif (residence_s and previous in active
                      and now - patient.last_handover_s < residence_s):
                    # Minimum residence time: no handover just after a switch.
                    patient.ap = previous
                else:
                    patient.ap = suggested if suggested in active else max(active, key=quality)
                loads[patient.ap] += max(1, len(patient.queue))
                if previous is not None and patient.ap != previous:
                    patient.last_handover_s = now
                    patient.handovers += 1
                    if config.handover_interruption_s:
                        patient.link_blocked_until_s = now + config.handover_interruption_s
            else:
                # All operational APs have failed or lost power. In particular,
                # never use ICU AP-3 as a logical fallback when it is itself
                # unpowered; the server path is unavailable in that case.
                patient.ap = None
            if not patient.queue or patient.ap is None or self.transmissions_suspended:
                continue
            if now < patient.link_blocked_until_s:
                # Re-association in progress: the station cannot send data frames.
                continue
            signal = sinr[index, radio.ap_ids.index(patient.ap)]
            if config.tx_power_control:
                # Turn the power down until the link sits at the SINR target,
                # never below 5 % of nominal. The success probability is then
                # computed from this lower effective SINR.
                nominal_rx = rf.sensor_power_w * gains[index, radio.ap_ids.index(patient.ap)]
                nominal_rx_dbm = 10 * np.log10(max(nominal_rx, 1e-30) / 1e-3)
                power_scale[index] = receiver_aware_power_scale(
                    signal, nominal_rx_dbm, config.tx_target_sinr,
                    config.rx_sensitivity_dbm if sensitivity_w is not None else None,
                    config.rx_sensitivity_margin_db, .05)
                signal = signal * power_scale[index]
            tx_cost = (config.transmit_j * power_scale[index] + config.reception_j
                       + (config.active_w * config.tx_active_extra_s if config.duty_cycling else 0.))
            if not ready or (not config.backup_power and patient.battery_j < spending[index] + tx_cost):
                outage[index] = True
                continue
            achievable[index] = capacity_bps(signal, rf.bandwidth_hz) * .2
            caps[index] = min(config.max_patient_rate_bps, achievable[index])
            tx_cost = (config.transmit_j * power_scale[index] + config.reception_j
                       + (config.active_w * config.tx_active_extra_s if config.duty_cycling else 0.))
            if policy in {"round_robin", "edf", "aoi_sparse"}:
                # Demand-capped access: at most one packet attempt per patient
                # per interval. Prevents self-inflicted co-channel interference.
                caps[index] = min(caps[index], config.packet_bits / dt)
            if action.max_packets is not None and isfinite(action.max_packets):
                # Learned airtime discipline. Bounded to a positive fraction of an
                # interval per packet so the action cannot disable a patient.
                caps[index] = min(caps[index], max(.05, float(action.max_packets)) * config.packet_bits / dt)
            multiplier = patient_weights.get(bed.id, 1.)
            multiplier = float(np.clip(multiplier, .1, 10.)) if isfinite(multiplier) else 1.
            fairness = (now - patient.last_service_s) / max(config.deadlines_s)
            expected = (bpsk_packet_success(signal, config.packet_bits)
                        if detected(index, radio.ap_ids.index(patient.ap)) else 0.)
            scores[index] = self._score(policy, patient, signal, draws[index], now, expected) * multiplier
            if policy in {"aoi", "aoi_reliability"}:
                scores[index] += fairness + patient.violation_debt / 10
        portion = float(np.clip(action.rate_fraction, 0., 1.)) if isfinite(action.rate_fraction) else 0.
        budget = config.ward_rate_bps * portion * communication_fraction
        # First reserve per-AP demand, then project the joint ward budget.
        ordered = policy in {"round_robin", "edf"}
        for ap in active:
            mask = np.array([patient.ap == ap for patient in patients], dtype=bool)
            caps[mask] = self._allocate(scores[mask], caps[mask], config.ap_rate_bps * communication_fraction,
                                        config.min_patient_rate_bps, ordered)
        rates = self._allocate(scores, caps, budget, config.min_patient_rate_bps, ordered)
        airtime = np.divide(rates, achievable, out=np.zeros_like(rates), where=achievable > 0)
        scale = min(1., communication_fraction / airtime.sum()) if airtime.any() else 1.
        rates *= scale
        airtime *= scale
        service_order = association_order if config.event_driven_packets else range(count)
        channel_cursor = now
        channel_end = now + dt * communication_fraction
        for index in service_order:
            bed, patient = ward.beds[index], patients[index]
            start_battery = patient.battery_j
            prior_age = now - patient.latest_generation_s
            patient.credit_bits = min(config.packet_bits - 1., patient.credit_bits) + rates[index] * dt
            received = 0
            delay = None
            aoi_cursor = now
            interval_aoi_area = 0.
            interval_peak = prior_age
            ap_index = radio.ap_ids.index(patient.ap) if patient.ap is not None else None
            signal = float(sinr[index, ap_index]) if ap_index is not None else 0.
            if config.tx_power_control:
                signal = signal * power_scale[index]
            while (rates[index] > 0 and patient.credit_bits >= config.packet_bits and patient.queue
                   and received < min(config.queue_limit, config.max_attempts_per_interval)):
                attempt_time = end
                if config.event_driven_packets:
                    if achievable[index] <= 0:
                        break
                    attempt_time = channel_cursor + config.packet_bits / achievable[index]
                    if attempt_time > channel_end + 1e-12:
                        break
                    channel_cursor = attempt_time
                generated = patient.queue[-1]
                sequence = patient.queue_sequences[-1]
                cost = tx_cost + (config.retransmission_j if generated == patient.retry_generation_s else 0.)
                if not config.backup_power and spending[index] + cost > start_battery:
                    outage[index] = True
                    break
                patient.credit_bits -= config.packet_bits
                spending[index] += cost
                patient.attempted += 1
                patient.last_service_s = attempt_time
                server_available = (not self.server_failed and (self.infrastructure_power is None
                                    or self.infrastructure_power.server_powered))
                ap_powered = (self.infrastructure_power is None
                              or self.infrastructure_power.ap_powered.get((ward.id, patient.ap), False))
                link_available = server_available and ap_powered and patient.ap is not None
                success = (link_available and detected(index, ap_index) and delivery_draws[index, received]
                           < bpsk_packet_success(signal, config.packet_bits))
                received += 1
                self.events.append({"time_s": attempt_time, "ward": ward.id, "bed": bed.id, "ap": patient.ap,
                                    "kind": "packet", "delivered": bool(success), "generation_s": generated})
                patient.retry_generation_s = None if success else generated
                if success:
                    patient.discarded += len(patient.queue) - 1
                    patient.queue.clear()
                    patient.queue_sequences.clear()
                    patient.pending_expiry_s.clear()
                    old_generation = patient.latest_generation_s
                    valid_update = (sequence > patient.last_delivered_sequence
                                    and patient.receive(generated, attempt_time))
                    if valid_update:
                        if config.event_driven_packets:
                            before = max(0., aoi_cursor - old_generation)
                            at_event = max(0., attempt_time - old_generation)
                            interval_aoi_area += .5 * (before + at_event) * (attempt_time - aoi_cursor)
                            interval_peak = max(interval_peak, at_event)
                            aoi_cursor = attempt_time
                        patient.received += 1  # live, unique server updates only
                        patient.last_delivered_sequence = sequence
                    else:
                        patient.duplicate_deliveries += 1
                    # Preserve offline records as a separate eventual-delivery
                    # count. They do not inflate live PDR or reset freshness.
                    if patient.buffer:
                        patient.buffer = deque((item for item in patient.buffer
                                                if item[1] != sequence), maxlen=patient.buffer.maxlen)
                        patient.buffered_count = len(patient.buffer)
                    delay = attempt_time - generated
                else:
                    # Any failed uplink keeps the sampled timestamp locally.
                    # This covers both a wireless link failure and an offline
                    # server; live PDR/AoI only change on a valid server receipt.
                    self._buffer_sample(patient, PRIORITIES[patient.priority], sequence, generated)
            # Current live data is served first. Historical buffered records use
            # only residual packet credit in this interval, consume TX energy
            # and airtime, and are counted separately from live delivery/AoI.
            server_available = (not self.server_failed and (self.infrastructure_power is None
                                or self.infrastructure_power.server_powered))
            ap_powered = (self.infrastructure_power is None or
                          self.infrastructure_power.ap_powered.get((ward.id, patient.ap), False))
            residual_attempt = min(config.queue_limit, config.max_attempts_per_interval)
            if (patient.buffer and server_available and ap_powered and patient.ap is not None
                    and patient.credit_bits >= config.packet_bits
                    and received < residual_attempt):
                buffer_time = end
                if config.event_driven_packets:
                    buffer_time = (channel_cursor + config.packet_bits / achievable[index]
                                   if achievable[index] > 0 else end + 1.)
                if config.event_driven_packets and buffer_time > channel_end + 1e-12:
                    pass
                elif not config.backup_power and spending[index] + tx_cost > start_battery:
                    outage[index] = True
                else:
                    if config.event_driven_packets:
                        channel_cursor = buffer_time
                    priority, sequence, generated = patient.buffer[0]
                    patient.credit_bits -= config.packet_bits
                    spending[index] += tx_cost
                    patient.buffered_attempted += 1
                    received += 1
                    success = (detected(index, ap_index) and delivery_draws[index, received - 1]
                               < bpsk_packet_success(signal, config.packet_bits))
                    self.events.append({"time_s": buffer_time, "ward": ward.id, "bed": bed.id,
                        "ap": patient.ap, "kind": "buffered_packet", "delivered": bool(success),
                        "sequence": sequence, "generation_s": generated})
                    if success:
                        patient.buffer.popleft()
                        patient.buffered_delivered += 1
                    patient.buffered_count = len(patient.buffer)
            rf_w = (0. if ward.id in self.failed_ris else
                    charge_w * 10 ** (rf.charger_gain_db / 10) * radio.energy_gain[code, index])
            dc_w = self.rectenna.dc_power_w(rf_w)
            stored = dc_w * dt * charging_fraction * config.pmu_efficiency * config.charge_efficiency
            # Finite-buffer retention is a small per-interval storage cost and
            # must be charged before computing the battery balance.
            buffer_energy = config.processing_j * len(patient.buffer) * 1e-3
            spending[index] += buffer_energy
            battery_spend = min(start_battery, spending[index])
            balance = start_battery + stored - battery_spend
            leakage = min(balance, config.leakage_w * dt)
            overflow = max(0., balance - leakage - config.battery_capacity_j)
            patient.battery_j = balance - leakage - overflow
            net = patient.battery_j - start_battery
            patient.energy_net_history.append(float(net))
            mean_net_w = (float(np.mean(patient.energy_net_history)) / dt
                          if patient.energy_net_history else 0.)
            remaining_lifetime_s = (patient.battery_j / -mean_net_w
                                    if mean_net_w < -1e-12 else None)
            if config.event_driven_packets:
                before = max(0., aoi_cursor - patient.latest_generation_s)
                at_end = max(0., end - patient.latest_generation_s)
                interval_aoi_area += .5 * (before + at_end) * (end - aoi_cursor)
                interval_peak = max(interval_peak, at_end)
                interval_mean_aoi = interval_aoi_area / dt
                patient.aoi_integral += interval_aoi_area
            else:
                interval_mean_aoi = prior_age + dt / 2
                patient.aoi_integral += interval_mean_aoi * dt
            patient.age_duration_s += dt
            patient.peak_aoi_s = max(patient.peak_aoi_s,
                                     interval_peak if config.event_driven_packets else prior_age + dt)
            if now >= 2.:
                # Steady-state peak: the cold-start convergence is excluded so
                # the operational tail is not hidden by the first second.
                patient.steady_peak_aoi_s = max(
                    patient.steady_peak_aoi_s,
                    interval_peak if config.event_driven_packets else prior_age + dt)
            age = end - patient.latest_generation_s
            violation = age > config.deadlines_s[patient.priority]
            patient.violations += int(violation)
            debt = patient.violation_debt
            patient.violation_debt = min(10., max(0., debt + int(violation) - config.lyapunov_violation_target))
            used_airtime = (min(communication_fraction, (received * config.packet_bits) / (achievable[index] * dt))
                            if received and achievable[index] > 0 else 0.)
            selected_success = (bpsk_packet_success(signal, config.packet_bits)
                                if detected(index, ap_index) else 0.)
            patient.telemetry = {
                "decode_outage_proxy": bpsk_packet_success(float(best_snr[index]), config.packet_bits) < .5,
                "code_recovery_proxy": selected_success < .5 <= bpsk_packet_success(
                    float(best_candidate_sinr[index]), config.packet_bits),
                "packet_success_probability": selected_success,
                "used_airtime_fraction": float(used_airtime),
                "interval_mean_aoi_s": interval_mean_aoi,
                "deadline_debt": patient.violation_debt,
                "deadline_drift": debt * (int(violation) - config.lyapunov_violation_target) / 10,
                "allocated_bps": float(rates[index]), "goodput_bps": config.packet_bits / dt if delay is not None else 0.,
                "delay_s": delay, "sinr": signal, "tx_power_scale": float(power_scale[index]),
                "airtime_fraction": float(airtime[index]),
                "shannon_bps": capacity_bps(signal, rf.bandwidth_hz),
                # The receiver sees effective EIRP after transmit-power control;
                # report the same power used in SINR and packet-success calculations.
                "received_signal_w": (float(rf.sensor_power_w * power_scale[index] * gains[index, ap_index])
                                      if ap_index is not None else 0.),
                "channel_gain": float(gains[index, ap_index]) if ap_index is not None else 0.,
                "interference_w": float(interference[ap_index]) if ap_index is not None else 0.,
                "rf_w": float(rf_w), "dc_w": float(dc_w * charging_fraction),
                "stored_j": float(stored), "battery_net_j": float(net), "overflow_j": float(overflow),
                "estimated_remaining_battery_s": (float(remaining_lifetime_s)
                                                  if remaining_lifetime_s is not None else None),
                "consumed_j": float(spending[index]), "battery_consumed_j": float(battery_spend),
                "backup_j": float(spending[index] - battery_spend), "leakage_j": float(leakage),
                "outage": bool(outage[index]), "energy_balance": "charging" if net > 1e-10 else
                "discharging" if net < -1e-10 else "neutral",
                "battery_full": bool(patient.battery_j >= config.battery_capacity_j),
                "battery_low": bool(patient.battery_j < .1 * config.battery_capacity_j),
                "buffered_count": patient.buffered_count,
                "buffered_attempted": patient.buffered_attempted,
                "buffer_overflows": patient.buffer_overflows,
                "buffered_delivered": patient.buffered_delivered,
                "duplicate_deliveries": patient.duplicate_deliveries,
                "buffered_energy_j": buffer_energy,
            }

    def snapshot(self):
        rows = []
        for ward in self.topology.wards:
            for bed in ward.beds:
                patient = self.patients[bed.id]
                # Use per-ward battery capacity
                capacity_j = (self.config.general_battery_capacity_j
                              if ward.config.kind == "general" and self.config.general_battery_capacity_j is not None
                              else self.config.battery_capacity_j)
                rows.append({"id": bed.id, "ward": ward.id, "ward_kind": ward.config.kind,
                             "priority": PRIORITIES[patient.priority],
                             "ap": patient.ap, "queue": len(patient.queue),
                             "priority_weight": self.config.weights[patient.priority],
                             "battery_j": float(patient.battery_j),
                             "battery_fraction": float(patient.battery_j / capacity_j),
                             "aoi_s": self.time_s - patient.latest_generation_s,
                             "mean_aoi_s": patient.aoi_integral / max(patient.age_duration_s, 1e-9),
                             "peak_aoi_s": patient.peak_aoi_s,
                             "steady_peak_aoi_s": patient.steady_peak_aoi_s,
                             "deadline_s": self.config.deadlines_s[patient.priority],
                             "violations": patient.violations, "offered": patient.offered,
                             "attempted": patient.attempted, "received": patient.received,
                             "discarded": patient.discarded, "expired": patient.expired, "handovers": patient.handovers,
                             "buffered_count": patient.buffered_count,
                             "buffer_overflows": patient.buffer_overflows,
                             "buffered_delivered": patient.buffered_delivered,
                             "duplicate_deliveries": patient.duplicate_deliveries,
                             "priority_history": list(patient.priority_history),
                             **patient.telemetry})
        ages = [row["aoi_s"] for row in rows]
        weights = [self.config.weights[self.patients[row["id"]].priority] for row in rows]
        priority_metrics = {}
        for index, name in enumerate(PRIORITIES):
            subset = [row for row in rows if self.patients[row["id"]].priority == index]
            if not subset:
                priority_metrics[name] = {"patients": 0}
                continue
            priority_metrics[name] = {
                "patients": len(subset),
                "mean_aoi_s": float(np.mean([row["aoi_s"] for row in subset])),
                "mean_interval_aoi_s": float(np.mean([row.get("interval_mean_aoi_s", 0.) for row in subset])),
                "p95_aoi_s": float(np.percentile([row["aoi_s"] for row in subset], 95)),
                "peak_aoi_s": float(np.max([row["peak_aoi_s"] for row in subset])),
                "deadline_violation_fraction": float(np.mean(
                    [row["aoi_s"] > self.config.deadlines_s[index] for row in subset])),
                "offered": int(sum(row["offered"] for row in subset)),
                "received": int(sum(row["received"] for row in subset)),
            }
        return {"time_s": self.time_s, "patients": rows, "active_aps": self.active_aps,
                "component_failures": {"aps": sorted(self.failed_aps),
                                       "rf_chargers": sorted(self.failed_chargers),
                                       "ris_panels": sorted(self.failed_ris),
                                       "poe_switches": sorted(self.failed_switches),
                                       "server": self.server_failed},
                "ward_controls": self.ward_controls,
                "installed_ap_count": sum(len(ward.access_points) for ward in self.topology.wards),
                "max_charging_w": self.radio_config.max_charging_w,
                "reuse_channels": self.config.reuse_channels,
                "ward_channels": {ward.id: (ward.id - 1) % self.config.reuse_channels
                                  for ward in self.topology.wards},
                "priority_metrics": priority_metrics,
                "infrastructure_power": (self.infrastructure_power.telemetry()
                                          if self.infrastructure_power is not None else None),
                "rectenna_model": "ngspice_lookup" if isinstance(self.rectenna, CalibratedRectenna) else "analytical",
                "metrics": {"mean_aoi_s": float(np.mean(ages)) if ages else 0.,
                            "max_aoi_s": max(ages, default=0.),
                            "p95_aoi_s": float(np.percentile(ages, 95)) if ages else 0.,
                            "weighted_aoi_s": float(np.average(ages, weights=weights)) if ages else 0.,
                            "weighted_interval_mean_aoi_s": float(np.average(
                                [row.get("interval_mean_aoi_s", 0.) for row in rows], weights=weights)) if rows else 0.,
                            "delivered": sum(row["received"] for row in rows),
                            "ward_mean_aoi_s": {
                                ward.id: float(np.mean([self.time_s - self.patients[bed.id].latest_generation_s
                                                       for bed in ward.beds])) if ward.beds else 0.
                                for ward in self.topology.wards}}}
