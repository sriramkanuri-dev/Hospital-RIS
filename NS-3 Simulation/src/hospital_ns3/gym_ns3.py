"""Live persistent-ns-3 Gymnasium environment (controller-in-the-loop).

``Ns3HospitalGymEnv`` runs ``persistent_hospital.main`` in a worker thread with a
bridge object in place of the MAHDRL policy. At every controller barrier the
persistent controller builds the training-encoder observation and the shared
training reward exactly as for the frozen MAHDRL checkpoint, then calls
``bridge.decision``; the bridge hands the observation to ``step()`` and returns
the agent's ``WardAction``s to ns-3. All 110 patients, every channel group and
all persistent Wi-Fi MAC/association state are simulated by ns-3; the Python
controller's safety rules (TPC at <= 16.99 dBm, AP-feasibility guards, the
selected RIS policy) still apply after the agent's action.

Episode = one persistent ns-3 run of ``duration`` seconds. ``reset(seed)``
aborts any running episode (the adapter's ``finally`` kills every ns-3 child)
and starts a new run with ``--seed``. The last decision is followed by
``truncated=True``. ``step_timeout_s`` bounds every wait; on timeout the episode
is aborted and ``TimeoutError`` is raised.

Default flags are the accepted Issue 06 configuration; with
``--ris-policy=geometry-live-minimax`` the agent's RIS code is replaced by the
live minimax safety rule, so use ``ris_policy='controller'`` to let the agent's
RIS code reach ns-3.
"""
from __future__ import annotations

from dataclasses import replace
import itertools
import math
import os
import queue
import tempfile
import threading
from pathlib import Path

import gymnasium as gym
import numpy as np
from gymnasium import spaces

from wardrl.hospital.gym_env import (PATIENT_FEATURES, SAMPLING_CHOICES, WARD_ACTION_NVEC, WARD_FEATURES,
                                     continuous_ward_action, ward_action)
from wardrl.hospital.settings import HospitalSettings

NS3_ATTRIBUTES_ENV = 'HOSPITAL_NS3_ATTRIBUTES'
ROOT = Path(__file__).resolve().parents[3]          # project root
DEFAULT_CONFIG = (ROOT / 'outputs/guided-experiments-10000/icu-110-candidate/final-optimization/candidates/'
                  'dynamic-20261214/config/hospital_v2_dynamic_50j_rxfloor.json')
ISSUE06_FLAGS = (
    '--interval=0.05', '--sampling-profile=priority-adaptive', '--control-interval=0.25',
    '--server-arp-prefill', '--channels=3', '--propagation=reflected', '--controller=mahdrl',
    '--reward-profile=curriculum-joint', '--tpc=on', '--charger=off', '--mahdrl-association=parity',
    '--mahdrl-rate-allocation=on', '--mahdrl-ap-activation=on', '--mahdrl-packet-caps=off',
    '--mahdrl-service-allocation=off', '--watchdog-ticks=3',
    '--ns3-attribute=ns3::HospitalStaWifiMac::MakeBeforeBreak=true',
    '--ns3-attribute=ns3::HospitalStaWifiMac::MbbMinPredictedRxDbm=-82',
    '--ns3-attribute=ns3::StaWifiMac::AssocRequestTimeout=0.1s',
    '--residence-guard=on', '--ris-association-aware=on', '--icu-redundancy=failover',
    '--failover-no-delivery-timeout=0.25')


class EpisodeAborted(RuntimeError):
    """Raised inside the ns-3 controller thread to stop a run (children are killed)."""


_END = object()


class _Bridge:
    """Stands in for ``HierarchicalPolicy`` inside ``HospitalController.mahdrl``."""

    geometry_prior_enabled = False

    def __init__(self, env):
        self.env = env
        self.controller = None

    def attach(self, controller):
        self.controller = controller
        self.env.controller = controller

    def decision(self, observations, greedy=True, **_):
        env = self.env
        if env._abort.is_set():
            raise EpisodeAborted('episode aborted')
        controller = self.controller
        info = {'time_s': float(controller.last_time) - 1., 'tick': controller.tick_rows,
                'max_tx_dbm': max(controller.power.values()),
                'enabled_sensors': int(sum(controller.enabled.values())),
                'battery_min_j': float(min(controller.ledger.battery.values()))}
        env.last_raw_observation = observations   # training-encoder tuples (for HierarchicalPolicy agents)
        env._to_env.put(('obs', env._encode(observations), float(controller.shared_reward), info))
        while True:
            try:
                item = env._to_sim.get(timeout=.5)
                break
            except queue.Empty:
                if env._abort.is_set():
                    raise EpisodeAborted('episode aborted')
        if item is _END or env._abort.is_set():
            raise EpisodeAborted('episode aborted')
        return (item,)


class Ns3HospitalGymEnv(gym.Env):
    metadata = {'render_modes': []}

    def __init__(self, config=DEFAULT_CONFIG, duration=60., extra_flags=(), ris_policy='geometry-live-minimax',
                 output_dir=None, step_timeout_s=300., binary=None, sampling_override=None):
        super().__init__()
        # Equal-workload evaluation: every controller's sampling_scale is replaced by this value (None = adaptive).
        self.sampling_override = None if sampling_override is None else float(sampling_override)
        self.controller = None
        self.config = Path(config)
        self.duration = float(duration)
        self.extra_flags = tuple(extra_flags)
        self.ris_policy = ris_policy
        self.step_timeout_s = float(step_timeout_s)
        self.binary = binary
        self._tmp = None
        if output_dir is None:
            self._tmp = tempfile.TemporaryDirectory(prefix='ns3-gym-')
            output_dir = self._tmp.name
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        settings = HospitalSettings.load(self.config)
        probe = settings.simulation(seed=0)
        self.wards = list(probe.topology.wards)
        self.ward_ids = [w.id for w in self.wards]
        self.n_agents = len(self.wards)
        self.n_patients = sum(len(w.beds) for w in self.wards)
        self.max_beds = max(len(w.beds) for w in self.wards)
        self.code_counts = [len(probe.radios[w].codebook) for w in self.ward_ids]
        self.agent_obs_dim = self.max_beds * PATIENT_FEATURES + WARD_FEATURES
        self.observation_space = spaces.Box(-10., 10., (self.n_agents, self.agent_obs_dim), np.float32)
        self.action_space = spaces.MultiDiscrete(np.tile(WARD_ACTION_NVEC, (self.n_agents, 1)))
        # DDPG contract (same as HospitalGymEnv(action_mode='continuous')): charger duty, sampling scale per ward.
        self.continuous_action_space = spaces.Box(
            np.tile([0., SAMPLING_CHOICES[0]], (self.n_agents, 1)).astype(np.float32),
            np.tile([1., SAMPLING_CHOICES[-1]], (self.n_agents, 1)).astype(np.float32), dtype=np.float32)
        self._thread = None
        self._episodes = itertools.count()
        self._last_obs = None
        self.last_raw_observation = None
        self.episode_output = None

    # ----- contract helpers -----
    def _encode(self, observations):
        out = np.zeros(self.observation_space.shape, np.float32)
        index = {w: i for i, w in enumerate(self.ward_ids)}
        for item in observations:
            row = index[int(item[0])]
            features = np.nan_to_num(item[2].numpy(), nan=0., posinf=10., neginf=-10.).clip(-10., 10.)
            ward = np.nan_to_num(item[3].numpy(), nan=0., posinf=10., neginf=-10.).clip(-10., 10.)
            out[row, :features.size] = features.reshape(-1)
            out[row, self.max_beds * PATIENT_FEATURES:] = ward
        return out

    def actions_from(self, action):
        action = np.asarray(action)
        if np.issubdtype(action.dtype, np.floating) and action.shape == self.continuous_action_space.shape:
            return self._continuous_actions(action)
        if action.shape != self.action_space.shape or not self.action_space.contains(action.astype(np.int64)):
            raise ValueError('action outside the MultiDiscrete space')
        out = {}
        for i, ward in enumerate(self.wards):
            # ns-3-compatible neutral heads, as HierarchicalPolicy.decision(compatible=True).
            out[ward.id] = replace(ward_action(*action[i], self.code_counts[i]), rate_fraction=1.,
                                   patient_weights={}, ap_limit=len(ward.access_points), max_packets=1.)
        return out

    def _continuous_actions(self, action):
        """DDPG actions: no RIS or association head, so the ward's current RIS code is held (no phase change)
        and the controller's association logic is used; heads ns-3 cannot execute stay neutral."""
        low, high = self.continuous_action_space.low, self.continuous_action_space.high
        action = np.clip(action.astype(np.float32), low, high)
        codes = getattr(self.controller, 'codes', {}) or {}
        out = {}
        for i, ward in enumerate(self.wards):
            hold = int(codes.get(ward.id, 0))
            out[ward.id] = replace(continuous_ward_action(*action[i], code=hold), rate_fraction=1.,
                                   patient_weights={}, ap_limit=len(ward.access_points), max_packets=1.)
        return out

    def _apply_overrides(self, actions):
        if self.sampling_override is None:
            return actions
        return {w: replace(a, sampling_scale=self.sampling_override) for w, a in actions.items()}

    # ----- episode management -----
    def _argv(self, seed, output):
        argv = [f'--config={self.config}', f'--output={output}', f'--seed={int(seed)}',
                f'--duration={self.duration:g}', *ISSUE06_FLAGS, f'--ris-policy={self.ris_policy}',
                *self.extra_flags]
        if self.binary is not None:
            argv.append(f'--binary={self.binary}')
        return argv

    def _worker(self, argv):
        from . import persistent_hospital
        # main() publishes --ns3-attribute values through os.environ for its ns-3 children. Run in-process, that
        # would leak into later episodes and into the caller's process, so the caller's value is restored afterwards
        # (the same isolation a subprocess run gets).
        saved = os.environ.get(NS3_ATTRIBUTES_ENV)
        try:
            result = persistent_hospital.main(argv, model=_Bridge(self))
            self._to_env.put(('done', str(result)))
        except EpisodeAborted:
            self._to_env.put(('aborted', None))
        except BaseException as error:      # surfaced to the caller of step()/reset()
            self._to_env.put(('error', error))
        finally:
            if saved is None:
                os.environ.pop(NS3_ATTRIBUTES_ENV, None)
            else:
                os.environ[NS3_ATTRIBUTES_ENV] = saved

    def _stop_episode(self):
        if self._thread is None:
            return
        self._abort.set()
        self._to_sim.put(_END)
        self._thread.join(timeout=120)
        if self._thread.is_alive():
            raise RuntimeError('ns-3 episode thread did not stop')
        self._thread = None

    def _wait(self):
        try:
            message = self._to_env.get(timeout=self.step_timeout_s)
        except queue.Empty:
            self._stop_episode()
            raise TimeoutError(f'no ns-3 controller barrier within {self.step_timeout_s:g} s')
        if message[0] == 'error':
            self._thread.join(timeout=60); self._thread = None
            raise RuntimeError('persistent ns-3 episode failed') from message[1]
        return message

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self._stop_episode()
        if seed is None:
            seed = int(self.np_random.integers(1, 2 ** 31 - 1))
        if int(seed) <= 0:
            raise ValueError('ns-3 requires a positive seed (the binary rejects seed 0)')
        self._abort = threading.Event()
        self._to_env, self._to_sim = queue.Queue(), queue.Queue()
        self.episode_output = self.output_dir / f'episode-{next(self._episodes):04d}-seed{int(seed)}'
        self._thread = threading.Thread(target=self._worker, args=(self._argv(seed, self.episode_output),),
                                        daemon=True, name='ns3-gym-episode')
        self._thread.start()
        message = self._wait()
        if message[0] != 'obs':
            raise RuntimeError(f'episode ended before the first decision: {message[0]}')
        _, obs, _, info = message
        self._last_obs = obs
        return obs, {**info, 'seed': int(seed), 'n_patients': self.n_patients}

    def step(self, action):
        if self._thread is None:
            raise RuntimeError('call reset() before step()')
        actions = action if isinstance(action, dict) else self.actions_from(action)
        self._to_sim.put(self._apply_overrides(actions))
        message = self._wait()
        if message[0] == 'obs':
            _, obs, score, info = message
            if not math.isfinite(score):
                raise FloatingPointError('non-finite reward')
            self._last_obs = obs
            terminated = info['enabled_sensors'] == 0
            return obs, score, terminated, False, info
        self._thread.join(timeout=120); self._thread = None
        return self._last_obs, 0., False, True, {'episode_output': message[1], 'end': message[0]}

    def close(self):
        self._stop_episode()
        if self._tmp is not None:
            self._tmp.cleanup(); self._tmp = None
