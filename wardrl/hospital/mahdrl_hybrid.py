"""Abstract-level DQN + DDPG + mixing-network MAHDRL controller ("MAHDRL-DDM").

Provenance and labelling
------------------------
**Proposed MAHDRL variant, not an exact reproduction.** The cited paper
(Chen et al., IEEE JSAC 2024, DOI 10.1109/JSAC.2023.3345399) is closed access; only
its abstract was read. The abstract says DQN solves discrete sub-problems, DDPG
continuous sub-problems and a mixing network captures agent interactions, for
joint user selection, RIS phase shift and beam coordination. It does not state
which decision uses which algorithm, the mixer, observations, reward or training
procedure; those choices below are this project's (see docs/MAHDRL_PAPER_AUDIT.md).
This controller is distinct from the existing hierarchical PPO controller
(``learning.HierarchicalPolicy``, identified as ``hierarchical-ppo``), which is unchanged.

Mapping to this task (one agent per ward, parameters shared, agent id one-hot):
* DQN part: discrete decision = shared passive RIS code (17) x AP-association
  mode (balanced/sinr/sticky) -- the user-selection/association analogue.
* DDPG part: continuous decision = charger duty [0, 1] and sampling scale
  [0.75, 1.6]. There is no beamforming or transmit-power action: the RIS is
  passive and sensor transmit power stays capped at 16.99 dBm (<= 17 dBm).
* Mixing network: per-agent Q_i(o_i, d_i, c_i) are combined by a monotonic
  QMIX hypernetwork mixer conditioned on the global state. Centralised training
  (mixer, global state); decentralised execution (each ward acts on o_i only).

Updates: TD target r + gamma * Q_tot'(s', max_d Q_i'(o_i', d, mu'(o_i'))) for
the agent critics and mixer; DDPG actor maximises Q_tot(s, Q_i(o_i, d_i*, mu(o_i)))
with the greedy discrete choice held fixed (monotonicity makes per-agent
maximisation consistent with Q_tot).
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import torch
from torch import nn

from .gym_env import ASSOCIATION_CHOICES, continuous_ward_action
from .radio import MAX_CODES
from .rl_baselines import AgentConfig, QMixer, _Base, mlp, seed_everything

CONTROLLER_ID = "mahdrl-ddm"          # never relabel hierarchical-ppo as this
N_DISCRETE = MAX_CODES * len(ASSOCIATION_CHOICES)
CONT_LOW = (0., .75)
CONT_HIGH = (1., 1.6)


def decode_discrete(index):
    code, association = np.unravel_index(int(index), (MAX_CODES, len(ASSOCIATION_CHOICES)))
    return int(code), int(association)


class HybridAgentCritic(nn.Module):
    """Q_i(o_i, c_i) over the discrete set; shared across wards with an id one-hot."""

    def __init__(self, obs_dim, n_agents):
        super().__init__()
        self.n_agents = n_agents
        self.net = mlp(obs_dim + n_agents + len(CONT_LOW), N_DISCRETE)

    def forward(self, obs, cont):
        eye = torch.eye(self.n_agents, device=obs.device).expand(*obs.shape[:-1], self.n_agents)
        return self.net(torch.cat((obs, eye, cont), -1))


class HybridAgentActor(nn.Module):
    """Decentralised DDPG actor mu(o_i) with outputs inside the continuous bounds."""

    def __init__(self, obs_dim, n_agents):
        super().__init__()
        self.n_agents = n_agents
        self.net = mlp(obs_dim + n_agents, len(CONT_LOW))
        self.register_buffer("low", torch.tensor(CONT_LOW))
        self.register_buffer("high", torch.tensor(CONT_HIGH))

    def forward(self, obs):
        eye = torch.eye(self.n_agents, device=obs.device).expand(*obs.shape[:-1], self.n_agents)
        raw = torch.tanh(self.net(torch.cat((obs, eye), -1)))
        return self.low + (raw + 1) * .5 * (self.high - self.low)


class MAHDRLDDMAgent(_Base):
    kind = CONTROLLER_ID

    def __init__(self, config: AgentConfig):
        super().__init__(config)
        seed_everything(config.seed)
        n, d = config.n_agents, config.obs_dim
        self.critic, self.target_critic = HybridAgentCritic(d, n).to(self.device), HybridAgentCritic(d, n).to(self.device)
        self.actor, self.target_actor = HybridAgentActor(d, n).to(self.device), HybridAgentActor(d, n).to(self.device)
        self.mixer, self.target_mixer = QMixer(n, n * d, norm=config.mixer_norm).to(self.device), QMixer(n, n * d, norm=config.mixer_norm).to(self.device)
        for target, source in ((self.target_critic, self.critic), (self.target_actor, self.actor),
                               (self.target_mixer, self.mixer)):
            target.load_state_dict(source.state_dict())
        self.critic_optimizer = torch.optim.Adam(list(self.critic.parameters()) + list(self.mixer.parameters()),
                                                 lr=config.lr)
        self.actor_optimizer = torch.optim.Adam(self.actor.parameters(), lr=config.lr)
        self.low, self.high = np.float32(CONT_LOW), np.float32(CONT_HIGH)

    def modules(self):
        return {"critic": self.critic, "target_critic": self.target_critic, "actor": self.actor,
                "target_actor": self.target_actor, "mixer": self.mixer, "target_mixer": self.target_mixer}

    @property
    def epsilon(self):
        c = self.config
        frac = min(1., self.steps / max(1, c.epsilon_decay_steps))
        return c.epsilon_start + frac * (c.epsilon_end - c.epsilon_start)

    def act(self, obs, greedy=False):
        """Decentralised: ward i uses only obs[i]. Returns (discrete index, continuous)."""
        with torch.no_grad():
            o = self._tensor(obs)
            cont = self.actor(o)
            index = self.critic(o, cont).argmax(-1).cpu().numpy()
            cont = cont.cpu().numpy()
        if not greedy:
            n = self.config.n_agents
            explore = self.rng.random(n) < self.epsilon
            index = np.where(explore, self.rng.integers(0, N_DISCRETE, n), index)
            cont = cont + self.rng.normal(0., self.config.noise_std, cont.shape) * (self.high - self.low)
            self.steps += 1
        return index.astype(np.int64), np.clip(cont, self.low, self.high).astype(np.float32)

    def ward_actions(self, env, index, cont):
        """WardAction per ward (Python or live-ns-3 Gymnasium env, executed as a dict)."""
        out = {}
        wards = list(env.simulation.topology.wards) if getattr(env, "simulation", None) is not None else env.wards
        for i, ward in enumerate(wards):
            code, association = decode_discrete(index[i])
            item = replace(continuous_ward_action(*cont[i], code=code % env.code_counts[i]),
                           association_mode=ASSOCIATION_CHOICES[association])
            if not hasattr(env, "simulation") or env.simulation is None:
                # Live ns-3: keep the heads ns-3 cannot execute neutral (compatible mode).
                item = replace(item, rate_fraction=1., patient_weights={}, ap_limit=len(ward.access_points),
                               max_packets=1.)
            out[ward.id] = item
        return out

    def remember(self, obs, index, cont, reward, next_obs, done):
        self.buffer.add(np.asarray(obs, np.float32), np.asarray(index, np.int64), np.asarray(cont, np.float32),
                        np.float32(reward), np.asarray(next_obs, np.float32), np.float32(done))

    def _soft(self, target, source):
        with torch.no_grad():
            for t, s in zip(target.parameters(), source.parameters()):
                t.mul_(1 - self.config.tau).add_(self.config.tau * s)

    def update(self):
        if len(self.buffer) < self.config.batch_size:
            return None
        obs, index, cont, reward, next_obs, done = self.buffer.sample(self.config.batch_size)
        batch = len(obs)
        state, next_state = self._tensor(obs.reshape(batch, -1)), self._tensor(next_obs.reshape(batch, -1))
        obs, next_obs = self._tensor(obs), self._tensor(next_obs)
        index, cont = self._tensor(index, torch.long), self._tensor(cont)
        reward, done = self._tensor(reward), self._tensor(done)
        q_taken = self.critic(obs, cont).gather(-1, index.unsqueeze(-1)).squeeze(-1)
        with torch.no_grad():
            next_cont = self.target_actor(next_obs)
            if self.config.double_q:
                # Double-Q over the discrete set: online critic selects, target critic evaluates.
                best = self.critic(next_obs, next_cont).argmax(-1, keepdim=True)
                next_q = self.target_critic(next_obs, next_cont).gather(-1, best).squeeze(-1)
            else:
                next_q = self.target_critic(next_obs, next_cont).max(-1).values
            target = reward + self.config.gamma * (1 - done) * self.target_mixer(next_q, next_state)
        critic_loss = nn.functional.smooth_l1_loss(self.mixer(q_taken, state), target)
        self.critic_optimizer.zero_grad(); critic_loss.backward()
        nn.utils.clip_grad_norm_(list(self.critic.parameters()) + list(self.mixer.parameters()), 10.)
        self.critic_optimizer.step()
        # DDPG actor step through the (frozen) critic and monotonic mixer.
        new_cont = self.actor(obs)
        q_all = self.critic(obs, new_cont)
        greedy = q_all.detach().argmax(-1, keepdim=True)
        actor_loss = -self.mixer(q_all.gather(-1, greedy).squeeze(-1), state).mean()
        self.actor_optimizer.zero_grad(); actor_loss.backward()
        nn.utils.clip_grad_norm_(self.actor.parameters(), 10.)
        self.actor_optimizer.step()
        self.critic_optimizer.zero_grad()          # actor pass must not leak into critic/mixer grads
        for target, source in ((self.target_critic, self.critic), (self.target_actor, self.actor),
                               (self.target_mixer, self.mixer)):
            self._soft(target, source)
        self.updates += 1
        return float(critic_loss), float(actor_loss)


def smoke_train_ddm(env, steps=40, seed=0, device="auto", **overrides):
    """Short interaction loop on either Gymnasium env (smoke only; no performance claim)."""
    obs, _ = env.reset(seed=seed)
    config = AgentConfig(n_agents=env.n_agents, obs_dim=env.agent_obs_dim, seed=seed, device=device,
                         batch_size=overrides.pop("batch_size", 8), **overrides)
    agent = MAHDRLDDMAgent(config)
    losses, rewards = [], []
    for _ in range(int(steps)):
        index, cont = agent.act(obs)
        next_obs, score, terminated, truncated, _ = env.step(agent.ward_actions(env, index, cont))
        agent.remember(obs, index, cont, score, next_obs, terminated)
        loss = agent.update()
        if loss is not None:
            losses.append(loss)
        rewards.append(score)
        obs = next_obs
        if terminated or truncated:
            obs, _ = env.reset()
    return agent, losses, rewards
