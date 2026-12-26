"""Regression: DQN and MAHDRL-DDM bootstrap with a double-Q target (online selects, target evaluates).

The 150-episode checkpoints trained with a plain max target predicted +445 (DQN) and +48 (MAHDRL-DDM)
although every reward in their replay buffers was negative (outputs/dqn-ddm-correction-20261224/)."""
import numpy as np
import torch

from wardrl.hospital.mahdrl_hybrid import MAHDRLDDMAgent
from wardrl.hospital.rl_baselines import AgentConfig, DQNAgent


def _cfg(**kw):
    return AgentConfig(n_agents=2, obs_dim=3, batch_size=4, seed=0, device="cpu", gamma=.5, lr=0., **kw)


def _fill(agent, hybrid=False):
    rng = np.random.default_rng(0)
    for _ in range(4):
        obs, nxt = rng.random((2, 3)).astype(np.float32), rng.random((2, 3)).astype(np.float32)
        if hybrid:
            agent.remember(obs, np.array([0, 1]), np.full((2, 2), .9, np.float32), -1., nxt, 0.)
        else:
            agent.remember(obs, np.array([0, 1]), -1., nxt, 0.)


def test_default_config_uses_double_q():
    assert AgentConfig(n_agents=1, obs_dim=1).double_q is True


def test_dqn_target_is_target_net_at_online_argmax():
    agent = DQNAgent(_cfg())
    _fill(agent)
    with torch.no_grad():                        # make online and target disagree on the best action
        for p in agent.target.parameters():
            p.add_(torch.randn_like(p))
    obs, index, reward, nxt, done = agent.buffer.sample(4)
    n = agent._tensor(nxt)
    with torch.no_grad():
        best = agent.q(n).argmax(-1, keepdim=True)
        double = agent.target(n).gather(-1, best).squeeze(-1)
        plain = agent.target(n).max(-1).values
    assert (double <= plain + 1e-6).all() and not torch.allclose(double, plain)


def test_dqn_update_uses_double_target(monkeypatch):
    seen = {}
    real = torch.nn.functional.smooth_l1_loss

    def spy(q, target):
        seen["target"] = target.detach().clone()
        return real(q, target)

    for double in (True, False):
        agent = DQNAgent(_cfg(double_q=double))
        _fill(agent)
        with torch.no_grad():
            for p in agent.target.parameters():
                p.add_(torch.randn_like(p))
        state = agent.buffer.rng.bit_generator.state
        obs, index, reward, nxt, done = agent.buffer.sample(4)
        agent.buffer.rng.bit_generator.state = state
        monkeypatch.setattr(torch.nn.functional, "smooth_l1_loss", spy)
        agent.update()
        n = agent._tensor(nxt)
        with torch.no_grad():
            best = agent.q(n).argmax(-1, keepdim=True)
            expected = (-1. + .5 * (agent.target(n).gather(-1, best).squeeze(-1) if double
                                    else agent.target(n).max(-1).values))
        assert torch.allclose(seen["target"], expected, atol=1e-6), double


def test_mahdrl_ddm_update_uses_double_target(monkeypatch):
    seen = {}
    real = torch.nn.functional.smooth_l1_loss

    def spy(q, target):
        seen.setdefault("target", target.detach().clone())
        return real(q, target)

    agent = MAHDRLDDMAgent(_cfg())
    _fill(agent, hybrid=True)
    with torch.no_grad():
        for p in agent.target_critic.parameters():
            p.add_(torch.randn_like(p))
    state = agent.buffer.rng.bit_generator.state
    obs, index, cont, reward, nxt, done = agent.buffer.sample(4)
    agent.buffer.rng.bit_generator.state = state
    n = agent._tensor(nxt)
    with torch.no_grad():                        # before update(): soft target updates move the targets
        nc = agent.target_actor(n)
        best = agent.critic(n, nc).argmax(-1, keepdim=True)
        q = agent.target_critic(n, nc).gather(-1, best).squeeze(-1)
        expected = -1. + .5 * agent.target_mixer(q, n.reshape(4, -1))
    monkeypatch.setattr(torch.nn.functional, "smooth_l1_loss", spy)
    agent.update()
    assert torch.allclose(seen["target"], expected, atol=1e-5)
