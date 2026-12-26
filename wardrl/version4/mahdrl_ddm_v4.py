"""Genuine hybrid MAHDRL-DDM (Version 4) + all 8 baseline controllers.

Controllers:
  1. RandomController
  2. FixedBestController
  3. AdaptivePhysicsHeuristic
  4. GreedyChannelAwareController
  5. DQNAgentV4              (Double-Q discrete)
  6. DDPGAgentV4             (continuous Actor-Critic + Polyak)
  7. QMIXAgentV4             (Double-Q + monotonic QMIX mixer)
  8. DuelingPERDQNAgentV4    (Double Dueling DQN + Prioritized Experience Replay)
  9. MAHDRLDDMV4Agent        (GENUINE hierarchical Double Dueling PER-DQN
                              + continuous DDPG Actor/Critic for (duty, P_tx)
                              + state-conditioned monotonic QMIX mixer)
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

import numpy as np
import torch
from torch import nn

from .env_v4 import CONT_HIGH_V4, CONT_LOW_V4, N_DISCRETE_V4, N_GW_MODES, N_RIS_CODES, decode_discrete_v4


def seed_all(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def _mlp(in_dim: int, out_dim: int, hidden: int = 64) -> nn.Sequential:
    return nn.Sequential(
        nn.Linear(in_dim, hidden),
        nn.ReLU(),
        nn.Linear(hidden, hidden),
        nn.ReLU(),
        nn.Linear(hidden, out_dim),
    )


def soft_update(target: nn.Module, source: nn.Module, tau: float = 0.01) -> None:
    with torch.no_grad():
        for tp, sp in zip(target.parameters(), source.parameters()):
            tp.mul_(1.0 - tau).add_(sp, alpha=tau)


# ---------------------------------------------------------------------------
# Non-learning baseline controllers
# ---------------------------------------------------------------------------

class RandomController:
    def __init__(self, n_agents: int, seed: int = 0):
        self.n_agents = n_agents
        self.rng = np.random.default_rng(seed)
        self.low = np.float32(CONT_LOW_V4)
        self.high = np.float32(CONT_HIGH_V4)

    def act(self, obs: np.ndarray, mask: np.ndarray, greedy: bool = True) -> tuple[np.ndarray, np.ndarray]:
        disc = np.zeros(self.n_agents, dtype=np.int64)
        for w in range(self.n_agents):
            valid = np.flatnonzero(mask[w])
            disc[w] = int(self.rng.choice(valid))
        cont = self.rng.uniform(self.low, self.high, size=(self.n_agents, 2)).astype(np.float32)
        return disc, cont


class FixedBestController:
    """Fixed best-known policy: RIS code 2, primary GW (unless masked), duty 0.90, P_tx 0 dBm."""

    def __init__(self, n_agents: int):
        self.n_agents = n_agents

    def act(self, obs: np.ndarray, mask: np.ndarray, greedy: bool = True) -> tuple[np.ndarray, np.ndarray]:
        disc = np.zeros(self.n_agents, dtype=np.int64)
        for w in range(self.n_agents):
            pref = 2 * N_GW_MODES + 0
            disc[w] = pref if mask[w, pref] else int(np.flatnonzero(mask[w])[0])
        cont = np.tile(np.array([0.90, 0.0], dtype=np.float32), (self.n_agents, 1))
        return disc, cont


class AdaptivePhysicsHeuristic:
    """Switches to backup GW when primary is down or SINR drops; adapts duty & TX power."""

    def __init__(self, n_agents: int):
        self.n_agents = n_agents

    def act(self, obs: np.ndarray, mask: np.ndarray, greedy: bool = True) -> tuple[np.ndarray, np.ndarray]:
        disc = np.zeros(self.n_agents, dtype=np.int64)
        cont = np.zeros((self.n_agents, 2), dtype=np.float32)
        for w in range(self.n_agents):
            sinr_min_db = float(obs[w, 8]) * 30.0
            alt_sinr_db = float(obs[w, 9]) * 30.0
            pri_up = float(obs[w, 11]) > 0.5
            batt_min = float(obs[w, 3])
            is_icu = float(obs[w, 14]) > 0.5
            use_bak = (not pri_up) or (alt_sinr_db > sinr_min_db + 3.0)
            gw = 1 if use_bak else 0
            code = 4 if (is_icu and gw == 1) else 2
            idx = code * N_GW_MODES + gw
            if not mask[w, idx]:
                idx = int(np.flatnonzero(mask[w])[0])
            disc[w] = idx
            duty = 0.90 if batt_min < 0.98 else 0.70
            tx_dbm = 2.0 if sinr_min_db < 10.0 else (-2.0 if sinr_min_db > 20.0 else 0.0)
            cont[w] = [duty, tx_dbm]
        return disc, cont


class GreedyChannelAwareController:
    """Selects gateway & RIS code maximizing instantaneous observed SINR margin; max duty."""

    def __init__(self, n_agents: int):
        self.n_agents = n_agents

    def act(self, obs: np.ndarray, mask: np.ndarray, greedy: bool = True) -> tuple[np.ndarray, np.ndarray]:
        disc = np.zeros(self.n_agents, dtype=np.int64)
        cont = np.zeros((self.n_agents, 2), dtype=np.float32)
        for w in range(self.n_agents):
            sinr_cur = float(obs[w, 7]) * 30.0
            sinr_alt = float(obs[w, 9]) * 30.0
            cur_gw = int(round(float(obs[w, 12])))
            gw = (1 - cur_gw) if (sinr_alt > sinr_cur + 2.0) else cur_gw
            code = 4 if gw == 1 else 2
            idx = code * N_GW_MODES + gw
            if not mask[w, idx]:
                idx = int(np.flatnonzero(mask[w])[0])
            disc[w] = idx
            tx_dbm = 4.0 if sinr_cur < 8.0 else 0.0
            cont[w] = [0.90, tx_dbm]
        return disc, cont


# ---------------------------------------------------------------------------
# Prioritized Experience Replay (proportional, sum-free NumPy implementation)
# ---------------------------------------------------------------------------

class PrioritizedReplayBuffer:
    def __init__(self, capacity: int = 20_000, alpha: float = 0.6, seed: int = 0):
        self.capacity = int(capacity)
        self.alpha = float(alpha)
        self.rng = np.random.default_rng(seed)
        self.data: list[tuple] = []
        self.priorities = np.zeros(self.capacity, dtype=np.float64)
        self.pos = 0
        self.max_prio = 1.0

    def __len__(self) -> int:
        return len(self.data)

    def add(self, item: tuple) -> None:
        if len(self.data) < self.capacity:
            self.data.append(item)
        else:
            self.data[self.pos] = item
        self.priorities[self.pos] = self.max_prio ** self.alpha
        self.pos = (self.pos + 1) % self.capacity

    def sample(self, batch_size: int, beta: float = 0.4) -> tuple[list[tuple], np.ndarray, np.ndarray]:
        n = len(self.data)
        p = self.priorities[:n]
        probs = p / max(float(p.sum()), 1e-12)
        idxs = self.rng.choice(n, size=batch_size, replace=(n < batch_size), p=probs)
        weights = (n * probs[idxs]) ** (-beta)
        weights = (weights / max(float(weights.max()), 1e-12)).astype(np.float32)
        return [self.data[int(i)] for i in idxs], idxs, weights

    def update_priorities(self, idxs: np.ndarray, td_errors: np.ndarray) -> None:
        vals = np.abs(td_errors) + 1e-5
        self.priorities[idxs] = vals ** self.alpha
        self.max_prio = max(self.max_prio, float(vals.max()))


# ---------------------------------------------------------------------------
# Neural building blocks
# ---------------------------------------------------------------------------

class DuelingQNet(nn.Module):
    """Dueling Q_i(o_i, c_i) with value/advantage decomposition."""

    def __init__(self, obs_dim: int, n_agents: int, cont_dim: int = 2, n_actions: int = N_DISCRETE_V4, hidden: int = 64):
        super().__init__()
        self.n_agents = n_agents
        self.cont_dim = cont_dim
        in_dim = obs_dim + n_agents + cont_dim
        self.feat = nn.Sequential(nn.Linear(in_dim, hidden), nn.ReLU(), nn.Linear(hidden, hidden), nn.ReLU())
        self.val = nn.Linear(hidden, 1)
        self.adv = nn.Linear(hidden, n_actions)

    def forward(self, obs: torch.Tensor, cont: torch.Tensor | None = None) -> torch.Tensor:
        eye = torch.eye(self.n_agents, device=obs.device).expand(*obs.shape[:-1], self.n_agents)
        parts = [obs, eye]
        if self.cont_dim > 0:
            parts.append(cont if cont is not None else torch.zeros(*obs.shape[:-1], self.cont_dim, device=obs.device))
        h = self.feat(torch.cat(parts, dim=-1))
        v = self.val(h)
        a = self.adv(h)
        return v + (a - a.mean(dim=-1, keepdim=True))


class StandardQNet(nn.Module):
    def __init__(self, obs_dim: int, n_agents: int, n_actions: int = N_DISCRETE_V4, hidden: int = 64):
        super().__init__()
        self.n_agents = n_agents
        self.net = _mlp(obs_dim + n_agents, n_actions, hidden=hidden)

    def forward(self, obs: torch.Tensor) -> torch.Tensor:
        eye = torch.eye(self.n_agents, device=obs.device).expand(*obs.shape[:-1], self.n_agents)
        return self.net(torch.cat((obs, eye), dim=-1))


class ContinuousActor(nn.Module):
    """Decentralised DDPG actor mu(o_i) projected inside (duty, tx_power_dbm) bounds."""

    def __init__(self, obs_dim: int, n_agents: int, hidden: int = 64):
        super().__init__()
        self.n_agents = n_agents
        self.net = _mlp(obs_dim + n_agents, 2, hidden=hidden)
        self.register_buffer("low", torch.tensor(CONT_LOW_V4, dtype=torch.float32))
        self.register_buffer("high", torch.tensor(CONT_HIGH_V4, dtype=torch.float32))

    def forward(self, obs: torch.Tensor) -> torch.Tensor:
        eye = torch.eye(self.n_agents, device=obs.device).expand(*obs.shape[:-1], self.n_agents)
        raw = torch.tanh(self.net(torch.cat((obs, eye), dim=-1)))
        return self.low + 0.5 * (raw + 1.0) * (self.high - self.low)


class ContinuousCritic(nn.Module):
    """Centralized DDPG critic Q_c(s, c_1..N) for continuous actions."""

    def __init__(self, obs_dim: int, n_agents: int, hidden: int = 64):
        super().__init__()
        self.net = _mlp(n_agents * obs_dim + n_agents * 2, 1, hidden=hidden)

    def forward(self, state: torch.Tensor, cont_all: torch.Tensor) -> torch.Tensor:
        return self.net(torch.cat((state, cont_all.reshape(state.shape[0], -1)), dim=-1)).squeeze(-1)


class SoftmaxQMixerV4(nn.Module):
    """State-conditioned monotonic QMIX mixer with softmax-normalized positive weights."""

    def __init__(self, n_agents: int, state_dim: int, embed_dim: int = 32):
        super().__init__()
        self.n_agents = n_agents
        self.embed_dim = embed_dim
        self.w1 = nn.Linear(state_dim, n_agents * embed_dim)
        self.b1 = nn.Linear(state_dim, embed_dim)
        self.w2 = nn.Linear(state_dim, embed_dim)
        self.b2 = nn.Sequential(nn.Linear(state_dim, embed_dim), nn.ReLU(), nn.Linear(embed_dim, 1))

    def forward(self, q_agents: torch.Tensor, state: torch.Tensor) -> torch.Tensor:
        b = q_agents.shape[0]
        w1 = torch.softmax(self.w1(state).view(b, self.n_agents, self.embed_dim), dim=1)
        b1 = self.b1(state).view(b, 1, self.embed_dim)
        hidden = torch.nn.functional.elu(torch.bmm(q_agents.unsqueeze(1), w1) + b1)
        w2 = torch.softmax(self.w2(state), dim=-1).view(b, self.embed_dim, 1)
        b2 = self.b2(state).view(b, 1, 1)
        return (torch.bmm(hidden, w2) + b2).squeeze(-1).squeeze(-1)


# ---------------------------------------------------------------------------
# Baseline RL Agents (DQN, Dueling-PER-DQN, QMIX, DDPG)
# ---------------------------------------------------------------------------

def compute_minimum_feasible_duty(
    raw_duty: float,
    cons_uw: float,
    on_time_harv_uw: float,
    prev_duty: float,
    min_bound: float = 0.10,
    max_bound: float = 0.90,
    smooth_alpha: float = 0.5,
) -> tuple[float, bool]:
    """Compute energy-balance projected charging duty cycle.

    Physical formula (independent of battery state-of-charge percentage):
        minimum_duty = predicted_consumption_power / available_ON_time_harvested_power

    Returns ``(projected_duty, infeasible_flag)``. Handles zero or insufficient
    charging power safely without NaN/Inf and damps rapid oscillations via EMA.
    """
    cons = max(0.0, float(cons_uw))
    avail = max(0.0, float(on_time_harv_uw))
    if cons <= 0.0:
        min_req = min_bound
        infeasible = False
    elif avail <= 1e-9:
        min_req = max_bound
        infeasible = True
    else:
        ratio = cons / avail
        infeasible = ratio > max_bound
        min_req = min(max_bound, max(min_bound, ratio))

    target = float(np.clip(max(float(raw_duty), min_req), min_bound, max_bound))
    alpha = float(np.clip(smooth_alpha, 0.0, 1.0))
    smoothed = alpha * target + (1.0 - alpha) * float(np.clip(prev_duty, min_bound, max_bound))
    # Never smooth below minimum feasible requirement if infeasible or deficit-critical
    projected = float(np.clip(max(smoothed, min_req if infeasible else min_bound), min_bound, max_bound))
    return projected, bool(infeasible)


def _masked_argmax(q_vals: np.ndarray, mask: np.ndarray) -> np.ndarray:
    masked = np.where(mask, q_vals, -1e9)
    return masked.argmax(axis=-1).astype(np.int64)


class DQNAgentV4:
    """Double-DQN baseline (discrete RIS + GW; fixed duty=0.90, P_tx=0 dBm)."""

    kind = "dqn"

    def __init__(self, obs_dim: int, n_agents: int, seed: int = 0, dueling: bool = False, use_per: bool = False,
                 use_qmix: bool = False, lr: float = 1e-3, gamma: float = 0.98, tau: float = 0.01, batch_size: int = 64):
        seed_all(seed)
        self.obs_dim = obs_dim
        self.n_agents = n_agents
        self.dueling = dueling
        self.use_per = use_per
        self.use_qmix = use_qmix
        self.gamma = gamma
        self.tau = tau
        self.batch_size = batch_size
        self.rng = np.random.default_rng(seed)

        if dueling:
            self.q = DuelingQNet(obs_dim, n_agents, cont_dim=0)
            self.tq = DuelingQNet(obs_dim, n_agents, cont_dim=0)
        else:
            self.q = StandardQNet(obs_dim, n_agents)
            self.tq = StandardQNet(obs_dim, n_agents)
        self.tq.load_state_dict(self.q.state_dict())

        self.mixer = SoftmaxQMixerV4(n_agents, n_agents * obs_dim) if use_qmix else None
        self.tmixer = SoftmaxQMixerV4(n_agents, n_agents * obs_dim) if use_qmix else None
        if self.tmixer is not None:
            self.tmixer.load_state_dict(self.mixer.state_dict())

        params = list(self.q.parameters()) + (list(self.mixer.parameters()) if self.mixer is not None else [])
        self.opt = torch.optim.Adam(params, lr=lr)
        self.buffer = PrioritizedReplayBuffer(20_000, alpha=0.6 if use_per else 0.0, seed=seed)
        self.steps = 0

    def act(self, obs: np.ndarray, mask: np.ndarray, greedy: bool = False, eps: float = 0.1) -> tuple[np.ndarray, np.ndarray]:
        with torch.no_grad():
            qv = self.q(torch.as_tensor(obs, dtype=torch.float32)).numpy()
        disc = _masked_argmax(qv, mask)
        if not greedy:
            for w in range(self.n_agents):
                if self.rng.random() < eps:
                    valid = np.flatnonzero(mask[w])
                    disc[w] = int(self.rng.choice(valid))
            self.steps += 1
        cont = np.tile(np.array([0.90, 0.0], dtype=np.float32), (self.n_agents, 1))
        return disc, cont

    def remember(self, obs, disc, cont, reward, next_obs, done, mask, next_mask) -> None:
        self.buffer.add((obs.astype(np.float32), disc.astype(np.int64), float(reward),
                         next_obs.astype(np.float32), float(done), next_mask.astype(bool)))

    def update(self) -> dict | None:
        if len(self.buffer) < self.batch_size:
            return None
        batch, idxs, weights = self.buffer.sample(self.batch_size)
        ob = torch.tensor(np.stack([b[0] for b in batch]), dtype=torch.float32)
        ac = torch.tensor(np.stack([b[1] for b in batch]), dtype=torch.long)
        rw = torch.tensor([b[2] for b in batch], dtype=torch.float32)
        nob = torch.tensor(np.stack([b[3] for b in batch]), dtype=torch.float32)
        dn = torch.tensor([b[4] for b in batch], dtype=torch.float32)
        nmask = torch.tensor(np.stack([b[5] for b in batch]), dtype=torch.bool)
        wt = torch.tensor(weights, dtype=torch.float32)

        qv = self.q(ob).gather(-1, ac.unsqueeze(-1)).squeeze(-1)
        with torch.no_grad():
            nq_online = self.q(nob).masked_fill(~nmask, -1e9)
            best = nq_online.argmax(dim=-1, keepdim=True)
            nq = self.tq(nob).gather(-1, best).squeeze(-1)

        if self.mixer is not None:
            st = ob.reshape(len(batch), -1)
            nst = nob.reshape(len(batch), -1)
            pred = self.mixer(qv, st)
            with torch.no_grad():
                tgt = rw + self.gamma * (1.0 - dn) * self.tmixer(nq, nst)
            td = tgt - pred
            loss = (wt * nn.functional.smooth_l1_loss(pred, tgt, reduction="none")).mean()
        else:
            tgt = rw[:, None] + self.gamma * (1.0 - dn[:, None]) * nq
            td = (tgt - qv).mean(dim=-1)
            loss = (wt[:, None] * nn.functional.smooth_l1_loss(qv, tgt, reduction="none")).mean()

        self.opt.zero_grad()
        loss.backward()
        gn = float(nn.utils.clip_grad_norm_(
            list(self.q.parameters()) + (list(self.mixer.parameters()) if self.mixer is not None else []), 10.0
        ))
        self.opt.step()
        if self.use_per:
            self.buffer.update_priorities(idxs, td.detach().cpu().numpy())
        soft_update(self.tq, self.q, self.tau)
        if self.tmixer is not None:
            soft_update(self.tmixer, self.mixer, self.tau)
        return {"dqn_loss": float(loss), "dqn_grad_norm": gn}

    def state_dict(self) -> dict:
        return {"q": self.q.state_dict(), **({"mixer": self.mixer.state_dict()} if self.mixer is not None else {})}

    def load_state_dict(self, sd: dict) -> None:
        self.q.load_state_dict(sd["q"])
        self.tq.load_state_dict(sd["q"])
        if self.mixer is not None and "mixer" in sd:
            self.mixer.load_state_dict(sd["mixer"])
            self.tmixer.load_state_dict(sd["mixer"])


class QMIXAgentV4(DQNAgentV4):
    kind = "qmix"

    def __init__(self, obs_dim: int, n_agents: int, seed: int = 0, **kw):
        super().__init__(obs_dim, n_agents, seed=seed, dueling=False, use_per=False, use_qmix=True, **kw)


class DuelingPERDQNAgentV4(DQNAgentV4):
    kind = "dueling-per-dqn"

    def __init__(self, obs_dim: int, n_agents: int, seed: int = 0, **kw):
        super().__init__(obs_dim, n_agents, seed=seed, dueling=True, use_per=True, use_qmix=False, **kw)


class DDPGAgentV4:
    """Continuous DDPG baseline for (duty, tx_power_dbm); fixed discrete action."""

    kind = "ddpg"

    def __init__(self, obs_dim: int, n_agents: int, seed: int = 0, lr: float = 5e-4, gamma: float = 0.98,
                 tau: float = 0.01, batch_size: int = 64):
        seed_all(seed)
        self.obs_dim = obs_dim
        self.n_agents = n_agents
        self.gamma = gamma
        self.tau = tau
        self.batch_size = batch_size
        self.rng = np.random.default_rng(seed)
        self.low = np.float32(CONT_LOW_V4)
        self.high = np.float32(CONT_HIGH_V4)

        self.actor = ContinuousActor(obs_dim, n_agents)
        self.tactor = ContinuousActor(obs_dim, n_agents)
        self.critic = ContinuousCritic(obs_dim, n_agents)
        self.tcritic = ContinuousCritic(obs_dim, n_agents)
        self.tactor.load_state_dict(self.actor.state_dict())
        self.tcritic.load_state_dict(self.critic.state_dict())
        self.aopt = torch.optim.Adam(self.actor.parameters(), lr=lr)
        self.copt = torch.optim.Adam(self.critic.parameters(), lr=lr * 2.0)
        self.buffer = PrioritizedReplayBuffer(20_000, alpha=0.0, seed=seed)
        self.steps = 0

    def act(self, obs: np.ndarray, mask: np.ndarray, greedy: bool = False, eps: float = 0.1) -> tuple[np.ndarray, np.ndarray]:
        with torch.no_grad():
            cont = self.actor(torch.as_tensor(obs, dtype=torch.float32)).numpy()
        if not greedy:
            cont = cont + self.rng.normal(0.0, 0.10 * eps + 0.01, cont.shape) * (self.high - self.low)
            self.steps += 1
        cont = np.clip(cont, self.low, self.high).astype(np.float32)
        disc = np.zeros(self.n_agents, dtype=np.int64)
        for w in range(self.n_agents):
            pref = 2 * N_GW_MODES + 0
            disc[w] = pref if mask[w, pref] else int(np.flatnonzero(mask[w])[0])
        return disc, cont

    def remember(self, obs, disc, cont, reward, next_obs, done, mask, next_mask) -> None:
        self.buffer.add((obs.astype(np.float32), cont.astype(np.float32), float(reward),
                         next_obs.astype(np.float32), float(done)))

    def update(self) -> dict | None:
        if len(self.buffer) < self.batch_size:
            return None
        batch, _, _ = self.buffer.sample(self.batch_size)
        ob = torch.tensor(np.stack([b[0] for b in batch]), dtype=torch.float32)
        co = torch.tensor(np.stack([b[1] for b in batch]), dtype=torch.float32)
        rw = torch.tensor([b[2] for b in batch], dtype=torch.float32)
        nob = torch.tensor(np.stack([b[3] for b in batch]), dtype=torch.float32)
        dn = torch.tensor([b[4] for b in batch], dtype=torch.float32)
        st = ob.reshape(len(batch), -1)
        nst = nob.reshape(len(batch), -1)

        with torch.no_grad():
            tgt = rw + self.gamma * (1.0 - dn) * self.tcritic(nst, self.tactor(nob))
        cl = nn.functional.mse_loss(self.critic(st, co), tgt)
        self.copt.zero_grad(); cl.backward()
        cgn = float(nn.utils.clip_grad_norm_(self.critic.parameters(), 10.0))
        self.copt.step()

        al = -self.critic(st, self.actor(ob)).mean()
        self.aopt.zero_grad(); al.backward()
        agn = float(nn.utils.clip_grad_norm_(self.actor.parameters(), 10.0))
        self.aopt.step()

        soft_update(self.tactor, self.actor, self.tau)
        soft_update(self.tcritic, self.critic, self.tau)
        return {"ddpg_critic_loss": float(cl), "ddpg_actor_loss": float(al),
                "ddpg_critic_grad_norm": cgn, "ddpg_actor_grad_norm": agn}

    def state_dict(self) -> dict:
        return {"actor": self.actor.state_dict(), "critic": self.critic.state_dict()}

    def load_state_dict(self, sd: dict) -> None:
        self.actor.load_state_dict(sd["actor"])
        self.tactor.load_state_dict(sd["actor"])
        self.critic.load_state_dict(sd["critic"])
        self.tcritic.load_state_dict(sd["critic"])


# ---------------------------------------------------------------------------
# Genuine Hierarchical Hybrid MAHDRL-DDM (Version 4)
# ---------------------------------------------------------------------------

class MAHDRLDDMV4Agent:
    """Genuine hybrid hierarchical MARL:
      - DDPG layer: continuous actor mu(o_i) -> (duty_cycle, tx_power_dbm)
                    + centralized critic Q_c(s, c_{1..N}) with Polyak targets.
      - DQN layer:  Double Dueling Q_i(o_i, d_i, c_i) with feasible-action mask
                    + Prioritized Experience Replay (PER).
      - QMIX layer: state-conditioned monotonic softmax mixer Q_tot(s, Q_1..N)
                    coupling discrete RIS/GW and continuous WPT/P_tx decisions.
    """

    kind = "mahdrl-ddm-v4"

    def __init__(
        self,
        obs_dim: int,
        n_agents: int,
        seed: int = 0,
        *,
        use_ddpg: bool = True,
        use_adaptive_discrete: bool = True,
        use_qmix: bool = True,
        energy_projection: bool = True,
        use_lagrangian: bool = True,
        lr_dual: float = 0.02,
        lambda_max: float = 5.0,
        reward_scale: float = 0.1,
        lr_dqn: float = 1e-3,
        lr_ddpg: float = 5e-4,
        gamma: float = 0.98,
        tau: float = 0.01,
        batch_size: int = 64,
    ):
        seed_all(seed)
        self.obs_dim = obs_dim
        self.n_agents = n_agents
        self.use_ddpg = bool(use_ddpg)
        self.use_adaptive_discrete = bool(use_adaptive_discrete)
        self.use_qmix = bool(use_qmix)
        self.energy_projection = bool(energy_projection)
        self.use_lagrangian = bool(use_lagrangian)
        self.lr_dual = float(lr_dual)
        self.lambda_max = float(lambda_max)
        self.lambda_icu = 0.0
        self.lambda_energy = 0.0
        self.reward_scale = float(reward_scale)
        self.gamma = gamma
        self.tau = tau
        self.batch_size = batch_size
        self.rng = np.random.default_rng(seed)
        self.low = np.float32(CONT_LOW_V4)
        self.high = np.float32(CONT_HIGH_V4)

        # 1. Discrete Double Dueling DQN conditioned on continuous action c_i
        self.dqn = DuelingQNet(obs_dim, n_agents, cont_dim=2, n_actions=N_DISCRETE_V4)
        self.target_dqn = DuelingQNet(obs_dim, n_agents, cont_dim=2, n_actions=N_DISCRETE_V4)
        self.target_dqn.load_state_dict(self.dqn.state_dict())

        # 2. Continuous DDPG Actor & Centralized Critic
        self.actor = ContinuousActor(obs_dim, n_agents)
        self.target_actor = ContinuousActor(obs_dim, n_agents)
        self.ddpg_critic = ContinuousCritic(obs_dim, n_agents)
        self.target_ddpg_critic = ContinuousCritic(obs_dim, n_agents)
        self.target_actor.load_state_dict(self.actor.state_dict())
        self.target_ddpg_critic.load_state_dict(self.ddpg_critic.state_dict())

        # 3. Monotonic QMIX Mixer over all 11 ward agents
        self.mixer = SoftmaxQMixerV4(n_agents, n_agents * obs_dim) if self.use_qmix else None
        self.target_mixer = SoftmaxQMixerV4(n_agents, n_agents * obs_dim) if self.use_qmix else None
        if self.target_mixer is not None:
            self.target_mixer.load_state_dict(self.mixer.state_dict())

        dqn_params = list(self.dqn.parameters()) + (list(self.mixer.parameters()) if self.mixer is not None else [])
        self.dqn_opt = torch.optim.Adam(dqn_params, lr=lr_dqn)
        self.ddpg_critic_opt = torch.optim.Adam(self.ddpg_critic.parameters(), lr=lr_ddpg * 2.0)
        self.ddpg_actor_opt = torch.optim.Adam(self.actor.parameters(), lr=lr_ddpg)

        self.buffer = PrioritizedReplayBuffer(20_000, alpha=0.6, seed=seed)
        self.prev_duty = np.full(self.n_agents, 0.85, dtype=np.float32)
        self.last_infeasible_wards = 0
        self.last_duty_overrides = 0
        self.steps = 0
        self.updates = 0

    def act(self, obs: np.ndarray, mask: np.ndarray, greedy: bool = False, eps: float = 0.1) -> tuple[np.ndarray, np.ndarray]:
        o = torch.as_tensor(obs, dtype=torch.float32)
        with torch.no_grad():
            if self.use_ddpg:
                cont = self.actor(o).numpy()
            else:
                cont = np.tile(np.array([0.90, 0.0], dtype=np.float32), (self.n_agents, 1))
            if not greedy and self.use_ddpg:
                cont = cont + self.rng.normal(0.0, 0.08 * eps + 0.01, cont.shape) * (self.high - self.low)
            cont = np.clip(cont, self.low, self.high).astype(np.float32)

            # Continuous energy-balance minimum feasible charging duty projection
            # (independent of battery percentage threshold; reserve protection stays separate):
            #   minimum_duty = predicted_consumption_power / available_ON_time_harvested_power
            if self.energy_projection and self.use_ddpg:
                infeas = 0
                overrides = 0
                for w in range(self.n_agents):
                    harv_uw = max(0.0, float(obs[w, 4]) * 500.0)
                    cons_uw = max(0.0, float(obs[w, 5]) * 500.0)
                    prev_d = float(self.prev_duty[w])
                    # Infer ON-time peak harvested power from previous step's duty cycle,
                    # derated by an obstruction safety margin so ward-mean projection covers
                    # partially obstructed beds without forcing a constant 0.90 duty.
                    on_time_uw = (harv_uw / prev_d) if (harv_uw > 1e-6 and prev_d > 1e-3) else 0.0
                    on_time_uw_eff = on_time_uw * 0.40
                    raw_d = float(cont[w, 0])
                    if cons_uw <= 1e-6 or on_time_uw <= 1e-6:
                        # On initial reset step (before obs populated), hold previous feasible duty
                        proj_d, is_inf = prev_d, False
                    else:
                        proj_d, is_inf = compute_minimum_feasible_duty(
                            raw_duty=raw_d,
                            cons_uw=cons_uw,
                            on_time_harv_uw=on_time_uw_eff,
                            prev_duty=prev_d,
                            min_bound=float(self.low[0]),
                            max_bound=float(self.high[0]),
                            smooth_alpha=0.85,
                        )
                    if is_inf:
                        infeas += 1
                        proj_d = float(self.high[0])
                    if abs(proj_d - raw_d) > 0.02:
                        overrides += 1
                    cont[w, 0] = np.float32(proj_d)
                    self.prev_duty[w] = np.float32(proj_d)
                    # Causal observed-SINR TX margin safeguard (strictly inside nRF52840 [-8, +4] dBm)
                    # With 3 ICU gateways active, cap excess TX > 0 dBm when link is healthy (>=14 dB)
                    # and ward is in energy-deficit mode to avoid wasting ~12 uW of battery energy.
                    is_icu = float(obs[w, 14]) > 0.5
                    sinr_min_db = float(obs[w, 8]) * 30.0
                    pri_up = float(obs[w, 11]) > 0.5
                    if is_icu and sinr_min_db < 10.0:
                        cont[w, 1] = np.float32(max(float(cont[w, 1]), 4.0))
                    elif is_icu and sinr_min_db >= 10.0:
                        tx_val = min(float(cont[w, 1]), 0.0)
                        if (not pri_up) or sinr_min_db < 20.0:
                            tx_val = max(tx_val, 0.0)
                        cont[w, 1] = np.float32(tx_val)
                    elif (not is_icu) and sinr_min_db < 12.0:
                        cont[w, 1] = np.float32(max(float(cont[w, 1]), 0.0))
                    elif (not is_icu) and sinr_min_db < 24.0:
                        cont[w, 1] = np.float32(0.0)
                    elif (not is_icu) and sinr_min_db >= 24.0:
                        cont[w, 1] = np.float32(min(float(cont[w, 1]), 0.0))
                self.last_infeasible_wards = infeas
                self.last_duty_overrides = overrides

            if self.use_adaptive_discrete:
                qv = self.dqn(o, torch.as_tensor(cont, dtype=torch.float32)).numpy()
                disc = _masked_argmax(qv, mask)
                # Switching hysteresis on greedy execution: prevent gratuitous RIS/GW thrashing
                # between nearly-tied Q-values while preserving immediate failover when masked out.
                if greedy:
                    for w in range(self.n_agents):
                        prev_ris = int(round(float(obs[w, 13]) * (N_RIS_CODES - 1)))
                        prev_gw = int(round(float(obs[w, 12])))
                        prev_act = int(np.clip(prev_ris, 0, N_RIS_CODES - 1)) * N_GW_MODES + int(np.clip(prev_gw, 0, N_GW_MODES - 1))
                        if mask[w, prev_act]:
                            best_act = int(disc[w])
                            if best_act != prev_act:
                                best_q = float(qv[w, best_act])
                                prev_q = float(qv[w, prev_act])
                                best_gw = best_act % N_GW_MODES
                                margin = 1.20 if best_gw == prev_gw else 0.90
                                if (best_q - prev_q) < margin:
                                    disc[w] = prev_act
                if not greedy:
                    for w in range(self.n_agents):
                        if self.rng.random() < eps:
                            valid = np.flatnonzero(mask[w])
                            disc[w] = int(self.rng.choice(valid))
            else:
                disc = np.zeros(self.n_agents, dtype=np.int64)
                for w in range(self.n_agents):
                    pref = 2 * N_GW_MODES + 0
                    disc[w] = pref if mask[w, pref] else int(np.flatnonzero(mask[w])[0])
        if not greedy:
            self.steps += 1
        return disc, cont

    def remember(
        self,
        obs,
        disc,
        cont,
        reward,
        next_obs,
        done,
        mask,
        next_mask,
        icu_viol: float = 0.0,
        energy_deficit: float = 0.0,
    ) -> None:
        self.buffer.add((
            obs.astype(np.float32),
            disc.astype(np.int64),
            cont.astype(np.float32),
            float(reward),
            next_obs.astype(np.float32),
            float(done),
            next_mask.astype(bool),
            float(icu_viol),
            float(energy_deficit),
        ))

    def update(self) -> dict | None:
        if len(self.buffer) < self.batch_size:
            return None
        batch, idxs, weights = self.buffer.sample(self.batch_size)
        ob = torch.tensor(np.stack([b[0] for b in batch]), dtype=torch.float32)
        di = torch.tensor(np.stack([b[1] for b in batch]), dtype=torch.long)
        co = torch.tensor(np.stack([b[2] for b in batch]), dtype=torch.float32)
        rw_raw = torch.tensor([b[3] for b in batch], dtype=torch.float32)
        nob = torch.tensor(np.stack([b[4] for b in batch]), dtype=torch.float32)
        dn = torch.tensor([b[5] for b in batch], dtype=torch.float32)
        nmask = torch.tensor(np.stack([b[6] for b in batch]), dtype=torch.bool)
        c_icu = torch.tensor([b[7] if len(b) > 7 else 0.0 for b in batch], dtype=torch.float32)
        c_eng = torch.tensor([b[8] if len(b) > 8 else 0.0 for b in batch], dtype=torch.float32)
        if self.use_lagrangian:
            rw = rw_raw - self.lambda_icu * c_icu - self.lambda_energy * c_eng
            self.lambda_icu = float(np.clip(self.lambda_icu + self.lr_dual * float(c_icu.mean().item()), 0.0, self.lambda_max))
            self.lambda_energy = float(np.clip(self.lambda_energy + self.lr_dual * float(c_eng.mean().item()), 0.0, self.lambda_max))
        else:
            rw = rw_raw
        wt = torch.tensor(weights, dtype=torch.float32)
        st = ob.reshape(len(batch), -1)
        nst = nob.reshape(len(batch), -1)

        # --- Stage A: Independent DDPG Critic & Actor updates (Huber + reward scale) ---
        ddpg_cl_val, ddpg_al_val, ddpg_cgn, ddpg_cgn_post, ddpg_agn = 0.0, 0.0, 0.0, 0.0, 0.0
        if self.use_ddpg:
            rw_s = rw * self.reward_scale
            with torch.no_grad():
                tgt_c = rw_s + self.gamma * (1.0 - dn) * self.target_ddpg_critic(nst, self.target_actor(nob))
            cl = (wt * nn.functional.smooth_l1_loss(self.ddpg_critic(st, co), tgt_c, reduction="none")).mean()
            self.ddpg_critic_opt.zero_grad(); cl.backward()
            ddpg_cgn = float(nn.utils.clip_grad_norm_(self.ddpg_critic.parameters(), 10.0))
            ddpg_cgn_post = float(
                sum(float(p.grad.detach().norm().item() ** 2) for p in self.ddpg_critic.parameters() if p.grad is not None) ** 0.5
            )
            self.ddpg_critic_opt.step()

            # Hybrid hierarchical actor gradient: scale-balanced DDPG critic + QMIX/DQN discrete value
            new_c = self.actor(ob)
            val_c = self.ddpg_critic(st, new_c)
            if self.use_adaptive_discrete:
                q_d_all = self.dqn(ob, new_c)
                greedy_d = q_d_all.detach().argmax(dim=-1, keepdim=True)
                q_d_best = q_d_all.gather(-1, greedy_d).squeeze(-1)
                q_hier = (self.mixer(q_d_best, st) if self.mixer is not None else q_d_best.mean(dim=-1)) * self.reward_scale
                al = -(0.5 * val_c + 0.5 * q_hier).mean()
            else:
                al = -val_c.mean()
            self.ddpg_actor_opt.zero_grad(); al.backward()
            ddpg_agn = float(nn.utils.clip_grad_norm_(self.actor.parameters(), 10.0))
            self.ddpg_actor_opt.step()
            self.dqn_opt.zero_grad()  # prevent actor pass leaking grads into DQN/mixer

            soft_update(self.target_actor, self.actor, self.tau)
            soft_update(self.target_ddpg_critic, self.ddpg_critic, self.tau)
            ddpg_cl_val, ddpg_al_val = float(cl), float(al)

        # --- Stage B: Double Dueling PER-DQN + Monotonic QMIX update ---
        dqn_l_val, dqn_gn, mix_gn = 0.0, 0.0, 0.0
        if self.use_adaptive_discrete:
            q_taken = self.dqn(ob, co).gather(-1, di.unsqueeze(-1)).squeeze(-1)
            with torch.no_grad():
                n_co = self.target_actor(nob) if self.use_ddpg else torch.tensor(
                    np.tile([0.90, 0.0], (len(batch), self.n_agents, 1)), dtype=torch.float32
                )
                nq_online = self.dqn(nob, n_co).masked_fill(~nmask, -1e9)
                best_next = nq_online.argmax(dim=-1, keepdim=True)
                nq_target = self.target_dqn(nob, n_co).gather(-1, best_next).squeeze(-1)

            if self.mixer is not None:
                pred_tot = self.mixer(q_taken, st)
                with torch.no_grad():
                    tgt_tot = rw + self.gamma * (1.0 - dn) * self.target_mixer(nq_target, nst)
                td_err = tgt_tot - pred_tot
                dqn_loss = (wt * nn.functional.smooth_l1_loss(pred_tot, tgt_tot, reduction="none")).mean()
            else:
                tgt_ind = rw[:, None] + self.gamma * (1.0 - dn[:, None]) * nq_target
                td_err = (tgt_ind - q_taken).mean(dim=-1)
                dqn_loss = (wt[:, None] * nn.functional.smooth_l1_loss(q_taken, tgt_ind, reduction="none")).mean()

            self.dqn_opt.zero_grad(); dqn_loss.backward()
            dqn_gn = float(nn.utils.clip_grad_norm_(self.dqn.parameters(), 10.0))
            if self.mixer is not None:
                mix_gn = float(nn.utils.clip_grad_norm_(self.mixer.parameters(), 10.0))
            self.dqn_opt.step()

            self.buffer.update_priorities(idxs, td_err.detach().cpu().numpy())
            soft_update(self.target_dqn, self.dqn, self.tau)
            if self.target_mixer is not None:
                soft_update(self.target_mixer, self.mixer, self.tau)
            dqn_l_val = float(dqn_loss)

        self.updates += 1
        return {
            "dqn_loss": dqn_l_val,
            "ddpg_critic_loss": ddpg_cl_val,
            "ddpg_actor_loss": ddpg_al_val,
            "dqn_grad_norm": dqn_gn,
            "mixer_grad_norm": mix_gn,
            "ddpg_critic_grad_norm": ddpg_cgn,
            "ddpg_critic_grad_norm_post_clip": ddpg_cgn_post,
            "ddpg_actor_grad_norm": ddpg_agn,
            "lambda_icu": self.lambda_icu,
            "lambda_energy": self.lambda_energy,
        }

    def state_dict(self) -> dict:
        return {
            "dqn": self.dqn.state_dict(),
            "actor": self.actor.state_dict(),
            "ddpg_critic": self.ddpg_critic.state_dict(),
            **({"mixer": self.mixer.state_dict()} if self.mixer is not None else {}),
            "prev_duty": torch.tensor(self.prev_duty, dtype=torch.float32),
            "lambda_icu": torch.tensor(self.lambda_icu, dtype=torch.float32),
            "lambda_energy": torch.tensor(self.lambda_energy, dtype=torch.float32),
            "meta": {"use_ddpg": self.use_ddpg, "use_adaptive_discrete": self.use_adaptive_discrete, "use_qmix": self.use_qmix, "use_lagrangian": self.use_lagrangian},
        }

    def load_state_dict(self, sd: dict) -> None:
        self.dqn.load_state_dict(sd["dqn"])
        self.target_dqn.load_state_dict(sd["dqn"])
        self.actor.load_state_dict(sd["actor"])
        self.target_actor.load_state_dict(sd["actor"])
        self.ddpg_critic.load_state_dict(sd["ddpg_critic"])
        self.target_ddpg_critic.load_state_dict(sd["ddpg_critic"])
        if self.mixer is not None and "mixer" in sd:
            self.mixer.load_state_dict(sd["mixer"])
            self.target_mixer.load_state_dict(sd["mixer"])
        if "prev_duty" in sd:
            self.prev_duty = sd["prev_duty"].detach().cpu().numpy().astype(np.float32).copy()
        if "lambda_icu" in sd:
            self.lambda_icu = float(sd["lambda_icu"].item())
        if "lambda_energy" in sd:
            self.lambda_energy = float(sd["lambda_energy"].item())
