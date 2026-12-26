"""Safety-constrained Residual MAHDRL-DDM controller (experimental).

Architecture
------------
Uses the preserved frozen ``v1-ddm-150ep-doubleq`` MAHDRL-DDM policy as the
fixed reference (``requires_grad=False``) and learns incremental residual
improvements strictly inside a physics-derived feasible-action set:

* **Discrete head (RIS code x AP-association mode):** masked residual Q-values
  ``Q_res(o_i, a_ref_i, c_i)`` over the ``N_DISCRETE = 17 x 3 = 51`` categorical
  choices. Categorical actions are NEVER shifted by numerical offsets; instead,
  infeasible RIS codes (below ``min_rssi_dbm`` under the joint dual-RIS channel)
  receive ``-inf`` logits before argmax/exploration.
* **Continuous head (charger duty, sampling scale):** zero-initialized bounded
  residual ``delta_actor(o_i) in [-delta_scale, +delta_scale]`` added to the
  frozen reference continuous output and clipped to valid bounds
  ``[0, 1] x [0.75, 1.6]``. Sensor transmit power is never controlled and stays
  capped at ``16.99 dBm <= 17.0 dBm``.
* **Mixing & stability:** Double-Q with Polyak target updates and normalized
  monotonic ``QMixer(norm="softmax")``.
* **Safety fallback & replay accounting:** if a proposed discrete action fails
  the feasible mask, it falls back to the frozen reference action (if feasible)
  or the ward's max-min ``coverage_code()``. The *actually executed* action is
  always stored in the replay buffer, and intervention/fallback counts are
  logged per step.

Hardware-independent: zero chipset dependencies.
Does not modify or replace the accepted default configuration.
"""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import torch
from torch import nn

from .gym_env import ASSOCIATION_CHOICES, continuous_ward_action
from .mahdrl_hybrid import (
    CONT_HIGH,
    CONT_LOW,
    MAHDRLDDMAgent,
    N_DISCRETE,
    decode_discrete,
)
from .radio import MAX_CODES, safe_ris_codes
from .rl_baselines import AgentConfig, QMixer, _Base, mlp, seed_everything

RESIDUAL_CONTROLLER_ID = "residual-mahdrl-ddm"


def build_discrete_feasibility_mask(settings, min_rssi_dbm: float = -78.0) -> tuple[np.ndarray, np.ndarray, list[set[int]]]:
    """Build boolean mask ``(n_agents, N_DISCRETE)`` and fallback discrete indices.

    Uses ``radio.communication(code)`` so dual-RIS wards account for the joint
    coherent superposition of both passive panels plus the blocked direct path.
    """
    probe = settings.simulation(seed=0)
    n_agents = len(probe.topology.wards)
    mask = np.zeros((n_agents, N_DISCRETE), dtype=bool)
    fallback_idx = np.zeros(n_agents, dtype=np.int64)
    safe_sets: list[set[int]] = []
    n_assoc = len(ASSOCIATION_CHOICES)
    for i, ward in enumerate(probe.topology.wards):
        radio = probe.radios[ward.id]
        safe = set(safe_ris_codes(radio, min_rssi_dbm=min_rssi_dbm,
                                  sensor_power_w=settings.radio.sensor_power_w))
        safe_sets.append(safe)
        fb_code = int(radio.coverage_code())
        # Default fallback association = 'sinr' (index 1)
        fallback_idx[i] = fb_code * n_assoc + 1
        for d in range(N_DISCRETE):
            code, _ = decode_discrete(d)
            if code < len(radio.codebook) and code in safe:
                mask[i, d] = True
        if not mask[i].any():
            mask[i, fallback_idx[i]] = True
    return mask, fallback_idx, safe_sets


class ResidualCritic(nn.Module):
    """Residual discrete Q_i(o_i, ref_onehot_i, c_i) with zero-initialized output layer."""

    def __init__(self, obs_dim: int, n_agents: int):
        super().__init__()
        self.n_agents = n_agents
        self.net = mlp(obs_dim + n_agents + N_DISCRETE + len(CONT_LOW), N_DISCRETE)
        # Zero-init final linear layer so initial policy preserves reference Q ranking.
        nn.init.zeros_(self.net[-1].weight)
        nn.init.zeros_(self.net[-1].bias)

    def forward(self, obs: torch.Tensor, ref_index: torch.Tensor, cont: torch.Tensor) -> torch.Tensor:
        eye = torch.eye(self.n_agents, device=obs.device).expand(*obs.shape[:-1], self.n_agents)
        ref_oh = nn.functional.one_hot(ref_index.long(), num_classes=N_DISCRETE).float()
        return self.net(torch.cat((obs, eye, ref_oh, cont), dim=-1))


class ResidualActor(nn.Module):
    """Zero-initialized bounded residual continuous adjustment delta_mu(o_i)."""

    def __init__(self, obs_dim: int, n_agents: int, delta_scale: tuple[float, float] = (0.15, 0.15)):
        super().__init__()
        self.n_agents = n_agents
        self.net = mlp(obs_dim + n_agents, len(CONT_LOW))
        nn.init.zeros_(self.net[-1].weight)
        nn.init.zeros_(self.net[-1].bias)
        self.register_buffer("delta_scale", torch.tensor(delta_scale, dtype=torch.float32))
        self.register_buffer("low", torch.tensor(CONT_LOW, dtype=torch.float32))
        self.register_buffer("high", torch.tensor(CONT_HIGH, dtype=torch.float32))

    def forward(self, obs: torch.Tensor, ref_cont: torch.Tensor) -> torch.Tensor:
        eye = torch.eye(self.n_agents, device=obs.device).expand(*obs.shape[:-1], self.n_agents)
        delta = torch.tanh(self.net(torch.cat((obs, eye), dim=-1))) * self.delta_scale
        return torch.clamp(ref_cont + delta, self.low, self.high)


class ResidualMAHDRLDDMAgent(_Base):
    """Safety-constrained Residual MAHDRL-DDM wrapping a frozen reference checkpoint."""

    kind = RESIDUAL_CONTROLLER_ID

    def __init__(self, config: AgentConfig, reference_dir: str | Path,
                 discrete_mask: np.ndarray | None = None,
                 fallback_discrete: np.ndarray | None = None,
                 delta_scale: tuple[float, float] = (0.15, 0.15)):
        # Enforce softmax mixer normalization and Double-Q for numerical stability.
        if config.mixer_norm == "none":
            config = replace(config, mixer_norm="softmax")
        super().__init__(config)
        seed_everything(config.seed)
        n, d = config.n_agents, config.obs_dim

        # Frozen reference policy (never updated by gradients)
        self.reference = MAHDRLDDMAgent(AgentConfig(n_agents=n, obs_dim=d, seed=0, device=str(self.device)))
        self.reference.load(Path(reference_dir) / "agent.pt")
        for mod in self.reference.modules().values():
            mod.eval()
            for p in mod.parameters():
                p.requires_grad_(False)

        self.critic = ResidualCritic(d, n).to(self.device)
        self.target_critic = ResidualCritic(d, n).to(self.device)
        self.actor = ResidualActor(d, n, delta_scale=delta_scale).to(self.device)
        self.target_actor = ResidualActor(d, n, delta_scale=delta_scale).to(self.device)
        self.mixer = QMixer(n, n * d, norm="softmax").to(self.device)
        self.target_mixer = QMixer(n, n * d, norm="softmax").to(self.device)
        for target, source in (
            (self.target_critic, self.critic),
            (self.target_actor, self.actor),
            (self.target_mixer, self.mixer),
        ):
            target.load_state_dict(source.state_dict())

        self.critic_optimizer = torch.optim.Adam(
            list(self.critic.parameters()) + list(self.mixer.parameters()), lr=config.lr
        )
        self.actor_optimizer = torch.optim.Adam(self.actor.parameters(), lr=config.lr)
        self.low, self.high = np.float32(CONT_LOW), np.float32(CONT_HIGH)

        if discrete_mask is None:
            discrete_mask = np.ones((n, N_DISCRETE), dtype=bool)
        if fallback_discrete is None:
            fallback_discrete = np.zeros(n, dtype=np.int64)
        self.discrete_mask = np.asarray(discrete_mask, dtype=bool)
        self.fallback_discrete = np.asarray(fallback_discrete, dtype=np.int64)
        self._mask_t = torch.as_tensor(self.discrete_mask, dtype=torch.bool, device=self.device)

        # Telemetry counters
        self.total_interventions = 0
        self.total_fallbacks = 0
        self.total_actions = 0

    def modules(self):
        return {
            "critic": self.critic, "target_critic": self.target_critic,
            "actor": self.actor, "target_actor": self.target_actor,
            "mixer": self.mixer, "target_mixer": self.target_mixer,
        }

    @property
    def epsilon(self) -> float:
        c = self.config
        frac = min(1., self.steps / max(1, c.epsilon_decay_steps))
        return c.epsilon_start + frac * (c.epsilon_end - c.epsilon_start)

    def _reference_action(self, obs_t: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        with torch.no_grad():
            ref_cont = self.reference.actor(obs_t)
            ref_q = self.reference.critic(obs_t, ref_cont)
            ref_idx = ref_q.argmax(-1)
        return ref_idx, ref_cont

    def _apply_safety_layer(self, proposed_idx: np.ndarray, ref_idx: np.ndarray) -> tuple[np.ndarray, int, int]:
        """Mask unsafe categorical actions; fall back to reference (if feasible) or coverage_code."""
        safe_idx = proposed_idx.copy()
        interventions = 0
        fallbacks = 0
        for i in range(self.config.n_agents):
            self.total_actions += 1
            if not self.discrete_mask[i, int(safe_idx[i])]:
                interventions += 1
                if self.discrete_mask[i, int(ref_idx[i])]:
                    safe_idx[i] = int(ref_idx[i])
                else:
                    safe_idx[i] = int(self.fallback_discrete[i])
                    fallbacks += 1
        self.total_interventions += interventions
        self.total_fallbacks += fallbacks
        return safe_idx, interventions, fallbacks

    def act(self, obs, greedy: bool = False, use_safety_mask: bool = True):
        """Return (executed_discrete_idx, executed_cont, info_dict)."""
        obs_t = self._tensor(obs)
        ref_idx_t, ref_cont_t = self._reference_action(obs_t)
        with torch.no_grad():
            cont_t = self.actor(obs_t, ref_cont_t)
            q_res = self.critic(obs_t, ref_idx_t, cont_t)
            if use_safety_mask:
                # Mask infeasible discrete actions to -inf before argmax.
                q_masked = q_res.masked_fill(~self._mask_t, float("-inf"))
                idx_np = q_masked.argmax(-1).cpu().numpy().astype(np.int64)
            else:
                idx_np = q_res.argmax(-1).cpu().numpy().astype(np.int64)
            cont_np = cont_t.cpu().numpy().astype(np.float32)
            ref_idx_np = ref_idx_t.cpu().numpy().astype(np.int64)

        if not greedy:
            n = self.config.n_agents
            explore = self.rng.random(n) < self.epsilon
            for i in range(n):
                if explore[i]:
                    if use_safety_mask:
                        valid = np.flatnonzero(self.discrete_mask[i])
                        idx_np[i] = int(self.rng.choice(valid))
                    else:
                        idx_np[i] = int(self.rng.integers(0, N_DISCRETE))
            cont_np = cont_np + self.rng.normal(0., self.config.noise_std, cont_np.shape) * (self.high - self.low)
            cont_np = np.clip(cont_np, self.low, self.high).astype(np.float32)
            self.steps += 1

        interventions, fallbacks = 0, 0
        if use_safety_mask:
            idx_np, interventions, fallbacks = self._apply_safety_layer(idx_np, ref_idx_np)
        return idx_np, cont_np, {
            "ref_index": ref_idx_np,
            "interventions": interventions,
            "fallbacks": fallbacks,
        }

    def ward_actions(self, env, index, cont):
        out = {}
        wards = list(env.simulation.topology.wards) if getattr(env, "simulation", None) is not None else env.wards
        for i, ward in enumerate(wards):
            code, association = decode_discrete(index[i])
            item = replace(continuous_ward_action(*cont[i], code=code % env.code_counts[i]),
                           association_mode=ASSOCIATION_CHOICES[association])
            if not hasattr(env, "simulation") or env.simulation is None:
                item = replace(item, rate_fraction=1., patient_weights={}, ap_limit=len(ward.access_points),
                               max_packets=1.)
            out[ward.id] = item
        return out

    def remember(self, obs, executed_index, executed_cont, reward, next_obs, done):
        """Always store the *actually executed* (post-safety) action in replay."""
        self.buffer.add(
            np.asarray(obs, np.float32),
            np.asarray(executed_index, np.int64),
            np.asarray(executed_cont, np.float32),
            np.float32(reward),
            np.asarray(next_obs, np.float32),
            np.float32(done),
        )

    def _soft(self, target, source, tau: float):
        with torch.no_grad():
            for t, s in zip(target.parameters(), source.parameters()):
                t.mul_(1.0 - tau).add_(s, alpha=tau)

    def update(self):
        if len(self.buffer) < self.config.batch_size:
            return None
        obs, index, cont, reward, next_obs, done = self.buffer.sample(self.config.batch_size)
        batch = len(obs)
        state = self._tensor(obs.reshape(batch, -1))
        next_state = self._tensor(next_obs.reshape(batch, -1))
        obs_t, next_obs_t = self._tensor(obs), self._tensor(next_obs)
        index_t, cont_t = self._tensor(index, torch.long), self._tensor(cont)
        reward_t, done_t = self._tensor(reward), self._tensor(done)

        ref_idx_t, ref_cont_t = self._reference_action(obs_t)
        next_ref_idx_t, next_ref_cont_t = self._reference_action(next_obs_t)

        q_taken = self.critic(obs_t, ref_idx_t, cont_t).gather(-1, index_t.unsqueeze(-1)).squeeze(-1)
        q_tot = self.mixer(q_taken, state)
        with torch.no_grad():
            next_cont = self.target_actor(next_obs_t, next_ref_cont_t)
            next_q_online = self.critic(next_obs_t, next_ref_idx_t, next_cont).masked_fill(
                ~self._mask_t.unsqueeze(0), float("-inf")
            )
            best = next_q_online.argmax(-1, keepdim=True)
            next_q = self.target_critic(next_obs_t, next_ref_idx_t, next_cont).gather(-1, best).squeeze(-1)
            target = reward_t + self.config.gamma * (1.0 - done_t) * self.target_mixer(next_q, next_state)

        critic_loss = nn.functional.smooth_l1_loss(q_tot, target)
        self.critic_optimizer.zero_grad()
        critic_loss.backward()
        grad_norm = float(nn.utils.clip_grad_norm_(
            list(self.critic.parameters()) + list(self.mixer.parameters()), 10.0
        ))
        self.critic_optimizer.step()

        # Actor step through frozen critic + normalized softmax mixer on masked greedy action
        new_cont = self.actor(obs_t, ref_cont_t)
        q_all = self.critic(obs_t, ref_idx_t, new_cont).masked_fill(~self._mask_t.unsqueeze(0), float("-inf"))
        greedy = q_all.detach().argmax(-1, keepdim=True)
        q_greedy = self.critic(obs_t, ref_idx_t, new_cont).gather(-1, greedy).squeeze(-1)
        actor_loss = -self.mixer(q_greedy, state).mean()
        self.actor_optimizer.zero_grad()
        actor_loss.backward()
        nn.utils.clip_grad_norm_(self.actor.parameters(), 10.0)
        self.actor_optimizer.step()
        self.critic_optimizer.zero_grad()

        tau = float(self.config.target_tau if self.config.target_tau > 0.0 else self.config.tau)
        for target_m, source_m in (
            (self.target_critic, self.critic),
            (self.target_actor, self.actor),
            (self.target_mixer, self.mixer),
        ):
            self._soft(target_m, source_m, tau)
        self.updates += 1
        return {
            "critic_loss": float(critic_loss),
            "actor_loss": float(actor_loss),
            "q_tot_mean": float(q_tot.mean().item()),
            "grad_norm": grad_norm,
        }
