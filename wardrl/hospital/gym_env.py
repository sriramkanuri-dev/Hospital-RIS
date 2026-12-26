"""Gymnasium interface to the shared hospital simulation.

``HospitalGymEnv`` wraps :class:`wardrl.hospital.sim.HospitalSimulation` with the
same observation encoder (:func:`wardrl.hospital.learning.observe`) and reward
(:func:`wardrl.hospital.learning.reward`) used by MAPPO/MAHDRL training, so the
DQN, DDPG and QMIX baselines optimise the same task as the existing policy.

Action semantics are the packet-simulator-compatible heads (the subset that
``persistent_hospital.HospitalController`` also executes): per ward a shared
passive RIS code, charger duty, sampling scale and AP-association mode. Full
ward airtime, unit patient weights and every installed AP are kept, exactly as
``HierarchicalPolicy.decision(compatible=True)``. Sensor transmit power is not
an action: the simulator transmits at ``RadioConfig.sensor_power_w`` (0.05 W,
16.99 dBm) and transmit power control can only scale it down, so the 17 dBm cap
holds for every action.

This environment is the Python simulator; it is not an ns-3 backend. The
``ward_action`` contract is shared with the persistent ns-3 runner.
"""
from __future__ import annotations

import math

from dataclasses import replace

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from .learning import observe, reward
from .radio import MAX_CODES, safe_ris_codes
from .settings import HospitalSettings
from .sim import WardAction
from .topology import HospitalConfig, WardConfig

CHARGING_CHOICES = (.25, .6, 1.)          # HierarchicalPolicy charging head
SAMPLING_CHOICES = (.75, 1., 1.6)         # HierarchicalPolicy.sampling_choices
ASSOCIATION_CHOICES = ("balanced", "sinr", "sticky")
WARD_ACTION_NVEC = (MAX_CODES, len(CHARGING_CHOICES), len(SAMPLING_CHOICES), len(ASSOCIATION_CHOICES))
PATIENT_FEATURES = 12
WARD_FEATURES = 6
CAP_DBM = 17.0


def small_settings(wards=2, beds=4):
    """A small topology for smoke tests (not a research configuration)."""
    return HospitalSettings(topology=HospitalConfig(wards=(WardConfig(beds=beds),) * wards))


def ward_action(code, charging_index, sampling_index, association_index, code_count):
    """Map one ward's discrete action to the shared ``WardAction`` contract.

    A code outside the ward's codebook folds into range, so every vector of the
    action space is executable.
    """
    return WardAction(code=int(code) % int(code_count),
                      charging_fraction=CHARGING_CHOICES[int(charging_index)],
                      sampling_scale=SAMPLING_CHOICES[int(sampling_index)],
                      association_mode=ASSOCIATION_CHOICES[int(association_index)])


def continuous_ward_action(charging_fraction, sampling_scale, code=None):
    """Continuous controls for DDPG, clipped to the simulator's valid ranges."""
    return WardAction(code=code, charging_fraction=float(np.clip(charging_fraction, 0., 1.)),
                      sampling_scale=float(np.clip(sampling_scale, SAMPLING_CHOICES[0], SAMPLING_CHOICES[-1])))


class HospitalGymEnv(gym.Env):
    """Single-environment Gymnasium API over all wards of the shared simulation.

    Observation: ``Box`` of shape ``(wards, max_beds * 12 + 6)``; row ``w`` is
    ward ``w``'s patient features (zero padded) followed by its six ward
    features, after the shared finite/bounded sanitisation (range [-10, 10]).
    Action: ``MultiDiscrete`` of shape ``(wards, 4)``, see ``WARD_ACTION_NVEC``;
    with ``action_mode="continuous"`` a ``Box`` of shape ``(wards, 2)`` holding
    charger duty in [0, 1] and sampling scale in [0.75, 1.6].
    Reward: ``learning.reward`` (the same scalar as training).
    Termination: every sensor battery is empty. Truncation: ``max_steps``.
    """

    metadata = {"render_modes": []}

    def __init__(self, settings: HospitalSettings | None = None, max_steps=200, action_mode="discrete",
                 freshness=False, joint=False, ris_switch_penalty=0.0, assoc_switch_penalty=0.0,
                 ris_min_rssi_dbm: float | None = None):
        super().__init__()
        if action_mode not in {"discrete", "continuous"}:
            raise ValueError("action_mode must be 'discrete' or 'continuous'")
        self.settings = settings or small_settings()
        self.max_steps = int(max_steps)
        self.action_mode = action_mode
        self.freshness, self.joint = bool(freshness), bool(joint)
        self.ris_switch_penalty = float(ris_switch_penalty)
        self.assoc_switch_penalty = float(assoc_switch_penalty)
        self.ris_min_rssi_dbm = None if ris_min_rssi_dbm is None else float(ris_min_rssi_dbm)
        self._last_ris_codes = {}
        self._last_assoc_modes = {}
        probe = self.settings.simulation(seed=0)
        self.ward_ids = [ward.id for ward in probe.topology.wards]
        self.max_beds = max(len(ward.beds) for ward in probe.topology.wards)
        self.code_counts = [len(probe.radios[w].codebook) for w in self.ward_ids]
        self.safe_codes = {
            w: set(safe_ris_codes(probe.radios[w], min_rssi_dbm=self.ris_min_rssi_dbm,
                                  sensor_power_w=self.settings.radio.sensor_power_w))
            for w in self.ward_ids
        } if self.ris_min_rssi_dbm is not None else {}
        self.fallback_codes = {
            w: int(probe.radios[w].coverage_code()) for w in self.ward_ids
        } if self.ris_min_rssi_dbm is not None else {}
        self.n_agents = len(self.ward_ids)
        self.agent_obs_dim = self.max_beds * PATIENT_FEATURES + WARD_FEATURES
        self.observation_space = spaces.Box(-10., 10., (self.n_agents, self.agent_obs_dim), np.float32)
        if action_mode == "discrete":
            self.action_space = spaces.MultiDiscrete(np.tile(WARD_ACTION_NVEC, (self.n_agents, 1)))
        else:
            low = np.tile([0., SAMPLING_CHOICES[0]], (self.n_agents, 1)).astype(np.float32)
            high = np.tile([1., SAMPLING_CHOICES[-1]], (self.n_agents, 1)).astype(np.float32)
            self.action_space = spaces.Box(low, high, dtype=np.float32)
        self.simulation = None
        self.snapshot = None
        self.steps = 0

    # ----- helpers -----
    def _encode(self, snapshot):
        out = np.zeros(self.observation_space.shape, np.float32)
        for row, item in enumerate(observe(self.simulation, snapshot)):
            features = item[2].numpy()
            out[row, :features.size] = features.reshape(-1)[: self.max_beds * PATIENT_FEATURES]
            out[row, self.max_beds * PATIENT_FEATURES:] = item[3].numpy()
        return out

    def actions_from(self, action):
        action = np.asarray(action)
        if action.shape != self.action_space.shape:
            raise ValueError(f"action shape {action.shape} != {self.action_space.shape}")
        if self.action_mode == "discrete":
            if not self.action_space.contains(action.astype(np.int64)):
                raise ValueError("discrete action outside the MultiDiscrete bounds")
            return {w: ward_action(*action[i], self.code_counts[i]) for i, w in enumerate(self.ward_ids)}
        return {w: continuous_ward_action(*action[i]) for i, w in enumerate(self.ward_ids)}

    def global_state(self, observation=None):
        """Centralised state for QMIX: the concatenated agent observations."""
        observation = self._encode(self.snapshot) if observation is None else observation
        return np.asarray(observation, np.float32).reshape(-1)

    # ----- Gymnasium API -----
    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if seed is None:
            seed = int(self.np_random.integers(0, 2 ** 31 - 1))
        self.simulation = self.settings.simulation(seed=int(seed))
        self.snapshot = self.simulation.snapshot()
        self.steps = 0
        self._last_ris_codes = {}
        self._last_assoc_modes = {}
        return self._encode(self.snapshot), {"time_s": self.simulation.time_s, "seed": int(seed)}

    def step(self, action):
        if self.simulation is None:
            raise RuntimeError("call reset() before step()")
        # A dict of ward id -> WardAction (for example from mahdrl_actions) is
        # executed unchanged; arrays use this environment's action space.
        actions = action if isinstance(action, dict) else self.actions_from(action)
        ris_masked_overrides = 0
        if self.ris_min_rssi_dbm is not None:
            masked_actions = {}
            for w, act in actions.items():
                code = getattr(act, "code", None)
                if code is not None and int(code) not in self.safe_codes.get(w, set()):
                    act = replace(act, code=self.fallback_codes[w])
                    ris_masked_overrides += 1
                masked_actions[w] = act
            actions = masked_actions
        result = self.simulation.step(actions=actions)
        score = float(reward(result, self.snapshot, self.freshness, joint=self.joint))
        ris_switches = 0
        assoc_switches = 0
        for w, act in actions.items():
            code = getattr(act, "code", None)
            if code is not None:
                code = int(code)
                if w in self._last_ris_codes and self._last_ris_codes[w] != code:
                    ris_switches += 1
                self._last_ris_codes[w] = code
            assoc = getattr(act, "association_mode", None)
            if assoc is not None:
                if w in self._last_assoc_modes and self._last_assoc_modes[w] != assoc:
                    assoc_switches += 1
                self._last_assoc_modes[w] = assoc
        if self.ris_switch_penalty > 0.0 and ris_switches:
            score -= self.ris_switch_penalty * ris_switches
        if self.assoc_switch_penalty > 0.0 and assoc_switches:
            score -= self.assoc_switch_penalty * assoc_switches
        self.snapshot = result
        self.steps += 1
        patients = result["patients"]
        terminated = bool(patients) and all(row["battery_fraction"] <= 0. for row in patients)
        truncated = self.steps >= self.max_steps
        attempted = sum(row["attempted"] for row in patients)
        info = {"time_s": result["time_s"], "steps": self.steps, "ris_switches": ris_switches,
                "assoc_switches": assoc_switches, "ris_masked_overrides": ris_masked_overrides,
                "pdr": (sum(row["received"] for row in patients) / attempted) if attempted else 1.,
                "max_tx_dbm": 10 * math.log10(self.settings.radio.sensor_power_w * 1e3)}
        if not math.isfinite(score):
            raise FloatingPointError("non-finite reward")
        return self._encode(result), score, terminated, truncated, info


def load_mahdrl(path, compatible=True):
    """Load an existing hierarchical MAHDRL/MAPPO checkpoint for this environment.

    ``compatible=True`` pins the heads ns-3 cannot execute (airtime, patient
    weights, AP limit, packet cap) to the neutral values used by the persistent
    runner, so the policy acts on the same semantics as this action space.
    """
    from .learning import HierarchicalPolicy
    from .train import load_local_checkpoint  # narrow NumPy-metadata allowlist, weights_only
    state = load_local_checkpoint(path)
    config = state["config"]
    model = HierarchicalPolicy(config.get("packet_options", 0), config.get("joint_control", False))
    model.load_state_dict(state["model"])
    model.eval()
    model.geometry_prior_enabled = config.get("experiment") in {"guided", "freshness", "curriculum"}
    model.compatible_actions = bool(compatible)
    return model


def mahdrl_actions(model, env, greedy=True):
    """Greedy hierarchical decision on the environment's current simulation state."""
    import torch
    with torch.no_grad():
        observation = observe(env.simulation, env.snapshot, getattr(model, "geometry_prior_enabled", False))
        return model.decision(observation, greedy=greedy)[0]
