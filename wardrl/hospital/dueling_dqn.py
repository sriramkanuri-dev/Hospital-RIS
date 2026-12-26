"""Experimental Double Dueling DQN with Prioritized Experience Replay (PER).

Built separately from ``rl_baselines.DQNAgent`` so all historical baselines and
checkpoints remain bit-identical and untouched.

Key features:
* **Dueling architecture:** ``Q_i(o_i, a) = V(o_i) + (A(o_i, a) - mean_valid(A))``
  so state value learning decouples from choosing among 459 composite actions.
* **Prioritized Experience Replay (PER):** proportional TD-error priorities with
  importance-sampling weights annealed from ``beta_start=0.4`` to ``1.0``.
* **Consistent feasible-action masking:** applied identically during
  exploration, greedy inference, AND Double-Q Bellman target computation.
* **Polyak soft target updates** + gradient norm clipping (``10.0``).
"""
from __future__ import annotations

import numpy as np
import torch
from torch import nn

from .rl_baselines import AgentConfig, N_WARD_ACTIONS, _Base, decode_ward_action, seed_everything


class DuelingQNetwork(nn.Module):
    """Parameter-shared per-agent Dueling Q-network with agent-id one-hot."""

    def __init__(self, obs_dim: int, n_agents: int, n_actions: int = N_WARD_ACTIONS, hidden: int = 64):
        super().__init__()
        self.n_agents = n_agents
        self.n_actions = n_actions
        self.trunk = nn.Sequential(
            nn.Linear(obs_dim + n_agents, hidden), nn.ReLU(),
            nn.Linear(hidden, hidden), nn.ReLU(),
        )
        self.value = nn.Linear(hidden, 1)
        self.advantage = nn.Linear(hidden, n_actions)

    def forward(self, obs: torch.Tensor) -> torch.Tensor:
        eye = torch.eye(self.n_agents, device=obs.device).expand(*obs.shape[:-1], self.n_agents)
        h = self.trunk(torch.cat((obs, eye), dim=-1))
        v = self.value(h)
        a = self.advantage(h)
        return v + (a - a.mean(dim=-1, keepdim=True))


class PrioritizedReplayBuffer:
    """Proportional Prioritized Experience Replay with IS correction."""

    def __init__(self, capacity: int, alpha: float = 0.6, eps: float = 1e-5, seed: int = 0):
        self.capacity = int(capacity)
        self.alpha = float(alpha)
        self.eps = float(eps)
        self.items = []
        self.priorities = np.zeros(self.capacity, dtype=np.float64)
        self.position = 0
        self.max_priority = 1.0
        self.rng = np.random.default_rng(seed)

    def __len__(self) -> int:
        return len(self.items)

    def add(self, *transition):
        if len(self.items) < self.capacity:
            self.items.append(transition)
        else:
            self.items[self.position] = transition
        self.priorities[self.position] = self.max_priority
        self.position = (self.position + 1) % self.capacity

    def sample(self, batch_size: int, beta: float = 0.4):
        n = len(self.items)
        prios = self.priorities[:n] ** self.alpha
        probs = prios / np.maximum(prios.sum(), 1e-12)
        indices = self.rng.choice(n, size=int(batch_size), p=probs)
        weights = (n * probs[indices]) ** (-float(beta))
        weights = (weights / np.maximum(weights.max(), 1e-12)).astype(np.float32)
        columns = list(zip(*(self.items[i] for i in indices)))
        return [np.stack(c) for c in columns], indices, weights

    def update_priorities(self, indices: np.ndarray, td_errors: np.ndarray):
        for idx, err in zip(indices, np.abs(td_errors)):
            p = float(err) + self.eps
            self.priorities[int(idx)] = p
            if p > self.max_priority:
                self.max_priority = p


class DoubleDuelingPERDQNAgent(_Base):
    """Double Dueling DQN with Prioritized Experience Replay & feasible masking."""

    kind = "dueling-per-dqn"

    def __init__(
        self,
        config: AgentConfig,
        action_mask: np.ndarray | None = None,
        use_per: bool = True,
        per_alpha: float = 0.6,
        beta_start: float = 0.4,
        beta_steps: int = 30_000,
    ):
        super().__init__(config)
        seed_everything(config.seed)
        self.use_per = bool(use_per)
        self.beta_start = float(beta_start)
        self.beta_steps = max(1, int(beta_steps))
        self.buffer = PrioritizedReplayBuffer(
            config.buffer_capacity, alpha=per_alpha if use_per else 0.0, seed=config.seed
        )
        self.q = DuelingQNetwork(config.obs_dim, config.n_agents).to(self.device)
        self.target = DuelingQNetwork(config.obs_dim, config.n_agents).to(self.device)
        self.target.load_state_dict(self.q.state_dict())
        self.optimizer = torch.optim.Adam(self.q.parameters(), lr=config.lr)

        if action_mask is None:
            action_mask = np.ones((config.n_agents, N_WARD_ACTIONS), dtype=bool)
        self.action_mask = np.asarray(action_mask, dtype=bool)
        self._mask_t = torch.as_tensor(self.action_mask, dtype=torch.bool, device=self.device)

    def modules(self):
        return {"q": self.q, "target": self.target}

    @property
    def epsilon(self) -> float:
        c = self.config
        frac = min(1., self.steps / max(1, c.epsilon_decay_steps))
        return c.epsilon_start + frac * (c.epsilon_end - c.epsilon_start)

    @property
    def beta(self) -> float:
        frac = min(1., self.updates / self.beta_steps)
        return self.beta_start + frac * (1.0 - self.beta_start)

    def act(self, obs, greedy: bool = False):
        with torch.no_grad():
            q = self.q(self._tensor(obs)).masked_fill(~self._mask_t, float("-inf"))
            index = q.argmax(-1).cpu().numpy().astype(np.int64)
        if not greedy:
            explore = self.rng.random(self.config.n_agents) < self.epsilon
            for i in range(self.config.n_agents):
                if explore[i]:
                    valid = np.flatnonzero(self.action_mask[i])
                    index[i] = int(self.rng.choice(valid))
            self.steps += 1
        return np.stack([decode_ward_action(i) for i in index]), index

    def remember(self, obs, executed_index, reward, next_obs, done):
        self.buffer.add(
            np.asarray(obs, np.float32),
            np.asarray(executed_index, np.int64),
            np.float32(reward),
            np.asarray(next_obs, np.float32),
            np.float32(done),
        )

    def update(self):
        if len(self.buffer) < self.config.batch_size:
            return None
        (obs, index, reward, next_obs, done), indices, is_w = self.buffer.sample(
            self.config.batch_size, beta=self.beta
        )
        obs_t, next_obs_t = self._tensor(obs), self._tensor(next_obs)
        index_t = self._tensor(index, torch.long)
        reward_t, done_t = self._tensor(reward), self._tensor(done)
        is_w_t = self._tensor(is_w)

        q_taken = self.q(obs_t).gather(-1, index_t.unsqueeze(-1)).squeeze(-1)
        with torch.no_grad():
            # Consistent feasible-action mask in Double-Q Bellman target.
            online_next = self.q(next_obs_t).masked_fill(~self._mask_t.unsqueeze(0), float("-inf"))
            best = online_next.argmax(-1, keepdim=True)
            next_q = self.target(next_obs_t).gather(-1, best).squeeze(-1)
            target = reward_t[:, None] + self.config.gamma * (1.0 - done_t[:, None]) * next_q

        td_err = q_taken - target
        per_sample = nn.functional.smooth_l1_loss(q_taken, target, reduction="none").mean(dim=1)
        loss = (is_w_t * per_sample).mean()

        self.optimizer.zero_grad()
        loss.backward()
        grad_norm = float(nn.utils.clip_grad_norm_(self.q.parameters(), 10.0))
        self.optimizer.step()

        if self.use_per:
            self.buffer.update_priorities(indices, td_err.detach().abs().mean(dim=1).cpu().numpy())

        self.updates += 1
        tau = float(self.config.target_tau)
        if tau > 0.0:
            with torch.no_grad():
                for pt, p in zip(self.target.parameters(), self.q.parameters()):
                    pt.mul_(1.0 - tau).add_(p, alpha=tau)
        elif self.updates % self.config.target_update == 0:
            self.target.load_state_dict(self.q.state_dict())

        return {
            "td_loss": float(loss),
            "q_mean": float(q_taken.mean().item()),
            "grad_norm": grad_norm,
            "is_weight_mean": float(is_w.mean()),
        }
