"""DQN, DDPG and QMIX baselines for :class:`wardrl.hospital.gym_env.HospitalGymEnv`.

These are reference implementations for comparison with the existing hierarchical
MAPPO/MAHDRL policy (``learning.HierarchicalPolicy``), which they do not replace.
No performance claim is attached to an untrained or smoke-trained model.

* ``DQNAgent``: parameter-shared per-ward deep Q-network (independent learners)
  over the composite discrete ward action (RIS code x charger x sampling x
  association), with replay, a target network and epsilon-greedy exploration.
* ``DDPGAgent``: centralised actor/critic over the continuous ward controls
  (charger duty, sampling scale) with target networks, soft updates, Gaussian
  exploration and bound-respecting outputs.
* ``QMIXAgent``: the same per-agent Q-networks with a monotonic hypernetwork
  mixer conditioned on the global state (centralised training, decentralised
  execution: acting uses only each ward's own observation).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import torch
from torch import nn

from .gym_env import WARD_ACTION_NVEC

N_WARD_ACTIONS = int(np.prod(WARD_ACTION_NVEC))


def resolve_device(device="auto"):
    """``auto`` selects CUDA when available, otherwise CPU."""
    if device == "auto":
        return torch.device("cuda" if torch.cuda.is_available() else "cpu")
    return torch.device(device)


def seed_everything(seed):
    np.random.seed(seed)
    torch.manual_seed(seed)


def decode_ward_action(index):
    """Composite index -> (code, charging, sampling, association)."""
    return np.array(np.unravel_index(int(index), WARD_ACTION_NVEC), dtype=np.int64)


def encode_ward_action(vector):
    return int(np.ravel_multi_index(tuple(int(v) for v in vector), WARD_ACTION_NVEC))


def mlp(inputs, outputs, hidden=64):
    return nn.Sequential(nn.Linear(inputs, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU(),
                         nn.Linear(hidden, outputs))


class ReplayBuffer:
    """Fixed-capacity uniform replay with a seeded sampler."""

    def __init__(self, capacity, seed=0):
        self.capacity = int(capacity)
        self.items = []
        self.position = 0
        self.rng = np.random.default_rng(seed)

    def __len__(self):
        return len(self.items)

    def add(self, *transition):
        if len(self.items) < self.capacity:
            self.items.append(transition)
        else:
            self.items[self.position] = transition
        self.position = (self.position + 1) % self.capacity

    def sample(self, batch_size):
        index = self.rng.integers(0, len(self.items), size=int(batch_size))
        columns = list(zip(*(self.items[i] for i in index)))
        return [np.stack(column) for column in columns]


@dataclass
class AgentConfig:
    n_agents: int
    obs_dim: int
    gamma: float = .98
    lr: float = 1e-3
    batch_size: int = 32
    buffer_capacity: int = 10_000
    target_update: int = 50           # hard updates (DQN/QMIX)
    target_tau: float = 0.0           # optional Polyak soft update rate for DQN/QMIX (0 = hard updates)
    tau: float = .01                  # soft updates (DDPG)
    epsilon_start: float = 1.
    epsilon_end: float = .05
    epsilon_decay_steps: int = 1_000
    double_q: bool = True             # online argmax, target evaluates (DQN, MAHDRL-DDM; QMIX always)
    mixer_norm: str = "none"          # "none" (legacy V1/V2 compat) or "softmax" (bounded monotonic gain <= 1)
    noise_std: float = .1
    action_low: tuple = (0., .75)
    action_high: tuple = (1., 1.6)
    seed: int = 0
    device: str = "auto"


class _Base:
    kind = "base"

    def __init__(self, config: AgentConfig):
        self.config = config
        self.device = resolve_device(config.device)
        self.buffer = ReplayBuffer(config.buffer_capacity, config.seed)
        self.rng = np.random.default_rng(config.seed)
        self.updates = 0
        self.steps = 0

    def modules(self):
        raise NotImplementedError

    def optimizers(self):
        return {name: value for name, value in vars(self).items() if isinstance(value, torch.optim.Optimizer)}

    def save(self, path):
        state = {"kind": self.kind, "config": asdict(self.config), "updates": self.updates, "steps": self.steps,
                 "modules": {name: module.state_dict() for name, module in self.modules().items()},
                 "optimizers": {name: opt.state_dict() for name, opt in self.optimizers().items()}}
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        torch.save(state, path)

    def load(self, path):
        state = torch.load(path, map_location=self.device, weights_only=True)
        if state["kind"] != self.kind:
            raise ValueError(f"checkpoint kind {state['kind']} != {self.kind}")
        for name, module in self.modules().items():
            module.load_state_dict(state["modules"][name])
        for name, opt in self.optimizers().items():
            if name in state.get("optimizers", {}):
                opt.load_state_dict(state["optimizers"][name])
        self.updates, self.steps = int(state["updates"]), int(state["steps"])
        return self

    def _tensor(self, value, dtype=torch.float32):
        return torch.as_tensor(np.asarray(value), dtype=dtype, device=self.device)


class AgentQNetwork(nn.Module):
    """Per-agent Q over the composite ward action; agent id one-hot appended."""

    def __init__(self, obs_dim, n_agents, n_actions=N_WARD_ACTIONS):
        super().__init__()
        self.n_agents = n_agents
        self.net = mlp(obs_dim + n_agents, n_actions)

    def forward(self, obs):                      # obs: (..., n_agents, obs_dim)
        eye = torch.eye(self.n_agents, device=obs.device).expand(*obs.shape[:-1], self.n_agents)
        return self.net(torch.cat((obs, eye), dim=-1))


class DQNAgent(_Base):
    kind = "dqn"

    def __init__(self, config: AgentConfig):
        super().__init__(config)
        seed_everything(config.seed)
        self.q = AgentQNetwork(config.obs_dim, config.n_agents).to(self.device)
        self.target = AgentQNetwork(config.obs_dim, config.n_agents).to(self.device)
        self.target.load_state_dict(self.q.state_dict())
        self.optimizer = torch.optim.Adam(self.q.parameters(), lr=config.lr)

    def modules(self):
        return {"q": self.q, "target": self.target}

    @property
    def epsilon(self):
        c = self.config
        frac = min(1., self.steps / max(1, c.epsilon_decay_steps))
        return c.epsilon_start + frac * (c.epsilon_end - c.epsilon_start)

    def act(self, obs, greedy=False):
        """Decentralised: each ward picks from its own Q-values."""
        with torch.no_grad():
            q = self.q(self._tensor(obs))
        index = q.argmax(-1).cpu().numpy()
        if not greedy:
            explore = self.rng.random(self.config.n_agents) < self.epsilon
            index = np.where(explore, self.rng.integers(0, N_WARD_ACTIONS, self.config.n_agents), index)
            self.steps += 1
        return np.stack([decode_ward_action(i) for i in index]), index

    def remember(self, obs, index, reward, next_obs, done, state=None, next_state=None):
        self.buffer.add(np.asarray(obs, np.float32), np.asarray(index, np.int64), np.float32(reward),
                        np.asarray(next_obs, np.float32), np.float32(done))

    def _q_taken(self, obs, index):
        return self.q(obs).gather(-1, index.unsqueeze(-1)).squeeze(-1)

    def update(self):
        if len(self.buffer) < self.config.batch_size:
            return None
        obs, index, reward, next_obs, done = self.buffer.sample(self.config.batch_size)
        obs, next_obs = self._tensor(obs), self._tensor(next_obs)
        index = self._tensor(index, torch.long)
        reward, done = self._tensor(reward), self._tensor(done)
        q = self._q_taken(obs, index)                                   # (B, n)
        with torch.no_grad():
            if self.config.double_q:
                # Double DQN: plain max over 459 noisy composite actions diverged (Q > 0 with all rewards < 0).
                best = self.q(next_obs).argmax(-1, keepdim=True)
                next_q = self.target(next_obs).gather(-1, best).squeeze(-1)
            else:
                next_q = self.target(next_obs).max(-1).values
            target = reward[:, None] + self.config.gamma * (1 - done[:, None]) * next_q
        loss = nn.functional.smooth_l1_loss(q, target)
        self.optimizer.zero_grad(); loss.backward()
        nn.utils.clip_grad_norm_(self.q.parameters(), 10.)
        self.optimizer.step()
        self.updates += 1
        if self.config.target_tau > 0.0:
            tau = float(self.config.target_tau)
            with torch.no_grad():
                for pt, p in zip(self.target.parameters(), self.q.parameters()):
                    pt.mul_(1.0 - tau).add_(p, alpha=tau)
        elif self.updates % self.config.target_update == 0:
            self.target.load_state_dict(self.q.state_dict())
        return float(loss)


class QMixer(nn.Module):
    """Monotonic mixing network: hypernetwork weights pass through ``abs`` (legacy) or ``softmax`` (bounded)."""

    def __init__(self, n_agents, state_dim, embed=32, norm="none"):
        super().__init__()
        if norm not in {"none", "softmax"}:
            raise ValueError(f"unknown QMixer norm {norm!r}")
        self.n_agents, self.embed, self.norm = n_agents, embed, norm
        self.hyper_w1 = nn.Linear(state_dim, n_agents * embed)
        self.hyper_b1 = nn.Linear(state_dim, embed)
        self.hyper_w2 = nn.Linear(state_dim, embed)
        self.hyper_b2 = nn.Sequential(nn.Linear(state_dim, embed), nn.ReLU(), nn.Linear(embed, 1))

    def forward(self, agent_q, state):           # agent_q: (B, n), state: (B, S)
        raw_w1 = self.hyper_w1(state).view(-1, self.n_agents, self.embed)
        raw_w2 = self.hyper_w2(state)
        if self.norm == "softmax":
            # Strictly positive convex weights: guarantees monotonicity and gain <= 1.0 (prevents Q_tot explosion).
            w1 = torch.softmax(raw_w1, dim=1)
            w2 = torch.softmax(raw_w2, dim=1).unsqueeze(-1)
        else:
            w1 = torch.abs(raw_w1)
            w2 = torch.abs(raw_w2).unsqueeze(-1)
        hidden = nn.functional.elu(torch.bmm(agent_q.unsqueeze(1), w1).squeeze(1) + self.hyper_b1(state))
        return torch.bmm(hidden.unsqueeze(1), w2).squeeze(-1).squeeze(-1) + self.hyper_b2(state).squeeze(-1)


class QMIXAgent(DQNAgent):
    kind = "qmix"

    def __init__(self, config: AgentConfig):
        super().__init__(config)
        state_dim = config.n_agents * config.obs_dim
        self.mixer = QMixer(config.n_agents, state_dim, norm=config.mixer_norm).to(self.device)
        self.target_mixer = QMixer(config.n_agents, state_dim, norm=config.mixer_norm).to(self.device)
        self.target_mixer.load_state_dict(self.mixer.state_dict())
        self.optimizer = torch.optim.Adam(list(self.q.parameters()) + list(self.mixer.parameters()), lr=config.lr)

    def modules(self):
        return {**super().modules(), "mixer": self.mixer, "target_mixer": self.target_mixer}

    def update(self):
        if len(self.buffer) < self.config.batch_size:
            return None
        obs, index, reward, next_obs, done = self.buffer.sample(self.config.batch_size)
        state = self._tensor(obs.reshape(len(obs), -1)); next_state = self._tensor(next_obs.reshape(len(obs), -1))
        obs, next_obs = self._tensor(obs), self._tensor(next_obs)
        index = self._tensor(index, torch.long)
        reward, done = self._tensor(reward), self._tensor(done)
        q_total = self.mixer(self._q_taken(obs, index), state)
        with torch.no_grad():
            # Double-Q style: online agents pick, target agents evaluate.
            best = self.q(next_obs).argmax(-1, keepdim=True)
            next_q = self.target(next_obs).gather(-1, best).squeeze(-1)
            target = reward + self.config.gamma * (1 - done) * self.target_mixer(next_q, next_state)
        loss = nn.functional.smooth_l1_loss(q_total, target)
        self.optimizer.zero_grad(); loss.backward()
        nn.utils.clip_grad_norm_(list(self.q.parameters()) + list(self.mixer.parameters()), 10.)
        self.optimizer.step()
        self.updates += 1
        if self.config.target_tau > 0.0:
            tau = float(self.config.target_tau)
            with torch.no_grad():
                for pt, p in zip(self.target.parameters(), self.q.parameters()):
                    pt.mul_(1.0 - tau).add_(p, alpha=tau)
                for pt, p in zip(self.target_mixer.parameters(), self.mixer.parameters()):
                    pt.mul_(1.0 - tau).add_(p, alpha=tau)
        elif self.updates % self.config.target_update == 0:
            self.target.load_state_dict(self.q.state_dict())
            self.target_mixer.load_state_dict(self.mixer.state_dict())
        return float(loss)


class Actor(nn.Module):
    def __init__(self, state_dim, n_agents, low, high):
        super().__init__()
        self.n_agents = n_agents
        self.net = mlp(state_dim, n_agents * len(low))
        self.register_buffer("low", torch.tensor(low, dtype=torch.float32))
        self.register_buffer("high", torch.tensor(high, dtype=torch.float32))

    def forward(self, state):
        raw = torch.tanh(self.net(state)).view(*state.shape[:-1], self.n_agents, len(self.low))
        return self.low + (raw + 1) * .5 * (self.high - self.low)


class Critic(nn.Module):
    def __init__(self, state_dim, action_dim):
        super().__init__()
        self.net = mlp(state_dim + action_dim, 1)

    def forward(self, state, action):
        return self.net(torch.cat((state, action.flatten(-2)), -1)).squeeze(-1)


class DDPGAgent(_Base):
    kind = "ddpg"

    def __init__(self, config: AgentConfig):
        super().__init__(config)
        seed_everything(config.seed)
        state_dim = config.n_agents * config.obs_dim
        action_dim = config.n_agents * len(config.action_low)
        make_actor = lambda: Actor(state_dim, config.n_agents, config.action_low, config.action_high).to(self.device)
        self.actor, self.target_actor = make_actor(), make_actor()
        self.critic = Critic(state_dim, action_dim).to(self.device)
        self.target_critic = Critic(state_dim, action_dim).to(self.device)
        self.target_actor.load_state_dict(self.actor.state_dict())
        self.target_critic.load_state_dict(self.critic.state_dict())
        self.actor_optimizer = torch.optim.Adam(self.actor.parameters(), lr=config.lr)
        self.critic_optimizer = torch.optim.Adam(self.critic.parameters(), lr=config.lr)
        self.low = np.asarray(config.action_low, np.float32)
        self.high = np.asarray(config.action_high, np.float32)

    def modules(self):
        return {"actor": self.actor, "target_actor": self.target_actor,
                "critic": self.critic, "target_critic": self.target_critic}

    def act(self, obs, greedy=False):
        with torch.no_grad():
            action = self.actor(self._tensor(np.asarray(obs, np.float32).reshape(-1))).cpu().numpy()
        if not greedy:
            action = action + self.rng.normal(0., self.config.noise_std, action.shape) * (self.high - self.low)
            self.steps += 1
        return np.clip(action, self.low, self.high).astype(np.float32)

    def remember(self, obs, action, reward, next_obs, done):
        self.buffer.add(np.asarray(obs, np.float32).reshape(-1), np.asarray(action, np.float32), np.float32(reward),
                        np.asarray(next_obs, np.float32).reshape(-1), np.float32(done))

    def _soft(self, target, source):
        with torch.no_grad():
            for t, s in zip(target.parameters(), source.parameters()):
                t.mul_(1 - self.config.tau).add_(self.config.tau * s)

    def update(self):
        if len(self.buffer) < self.config.batch_size:
            return None
        state, action, reward, next_state, done = map(self._tensor, self.buffer.sample(self.config.batch_size))
        with torch.no_grad():
            target = reward + self.config.gamma * (1 - done) * self.target_critic(next_state, self.target_actor(next_state))
        critic_loss = nn.functional.mse_loss(self.critic(state, action), target)
        self.critic_optimizer.zero_grad(); critic_loss.backward(); self.critic_optimizer.step()
        actor_loss = -self.critic(state, self.actor(state)).mean()
        self.actor_optimizer.zero_grad(); actor_loss.backward(); self.actor_optimizer.step()
        self._soft(self.target_actor, self.actor); self._soft(self.target_critic, self.critic)
        self.updates += 1
        return float(critic_loss), float(actor_loss)


AGENTS = {"dqn": DQNAgent, "qmix": QMIXAgent, "ddpg": DDPGAgent}


def smoke_train(kind, env, steps=40, seed=0, device="auto", **overrides):
    """Short interaction + update loop for smoke tests only (no performance claim)."""
    obs, _ = env.reset(seed=seed)
    config = AgentConfig(n_agents=env.n_agents, obs_dim=env.agent_obs_dim, seed=seed, device=device,
                         batch_size=overrides.pop("batch_size", 8), **overrides)
    agent = AGENTS[kind](config)
    losses, rewards = [], []
    for _ in range(int(steps)):
        if kind == "ddpg":
            action = agent.act(obs)
            next_obs, score, terminated, truncated, _ = env.step(action)
            agent.remember(obs, action, score, next_obs, terminated)
        else:
            action, index = agent.act(obs)
            next_obs, score, terminated, truncated, _ = env.step(action)
            agent.remember(obs, index, score, next_obs, terminated)
        loss = agent.update()
        if loss is not None:
            losses.append(loss)
        rewards.append(score)
        obs = next_obs
        if terminated or truncated:
            obs, _ = env.reset()
    return agent, losses, rewards
