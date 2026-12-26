"""Comprehensive unit & physics tests for MAHDRL Version 4."""
from __future__ import annotations

import numpy as np
import torch

from wardrl.version4 import (
    BLELinkLayerV4,
    FixedBestController,
    HospitalV4Env,
    IndependentEnergyLedgerV4,
    MAHDRLDDMV4Agent,
    QMIXAgentV4,
    SCENARIOS_V4,
    rectenna_efficiency_from_power_w,
)
from wardrl.version4.ble_link_v4 import ble_per_from_sinr_db
from wardrl.version4.channel_v4 import quantize_2bit


def test_dual_ris_physics_and_unit_modulus():
    env = HospitalV4Env(scenario="stationary", dual_ris=True)
    assert env.channel.unit_modulus_error < 1e-12
    assert env.channel.n_elem == 512
    assert env.channel.n_panels == 2
    assert env.channel.f_comm != env.channel.f_wpt  # separate comm & WPT channels
    q = quantize_2bit(np.array([0.0, 1.5, 3.1, 4.7]))
    assert np.allclose(q, [0.0, 0.5 * np.pi, np.pi, 1.5 * np.pi])
    exp = env.channel.aggregate_rf_exposure_wm2(np.full(env.n_agents, 0.90))
    assert exp["compliant"] is True
    assert exp["max_aggregate_wm2"] <= exp["icnirp_limit_wm2"]


def test_rectenna_curve_and_independent_energy_ledger():
    eff_zero = rectenna_efficiency_from_power_w(0.0)
    eff_low = rectenna_efficiency_from_power_w(1e-6)
    eff_high = rectenna_efficiency_from_power_w(1e-2)
    assert eff_zero == 0.0
    assert 0.0 <= eff_low < eff_high <= 0.72

    # Test overflow tracking when battery starts full
    ledger = IndependentEnergyLedgerV4(n_patients=2, initial_j=50.0, capacity_j=50.0)
    ledger.record_harvest(np.array([1e-3, 1e-3]), np.array([1.0, 1.0]), dt_s=1.0)
    audit = ledger.audit_conservation()
    assert audit["conservation_ok"] is True
    assert audit["total_overflow_discarded_j"] > 0.0

    # Test unserved demand tracking when battery starts depleted
    ledger2 = IndependentEnergyLedgerV4(n_patients=2, initial_j=0.0, capacity_j=50.0)
    z = np.zeros(2)
    unserved = ledger2.record_consumption(np.array([0.01, 0.01]), z, z, z, z, z, z)
    assert np.all(unserved > 0.0)
    audit2 = ledger2.audit_conservation()
    assert audit2["conservation_ok"] is True
    assert audit2["max_residual_j"] <= 1e-9


def test_ble_link_layer_afh_per_and_failover():
    env = HospitalV4Env(scenario="wifi_ble_interference")
    assert ble_per_from_sinr_db(20.0) < ble_per_from_sinr_db(12.0) < ble_per_from_sinr_db(8.0)
    ble = BLELinkLayerV4(env.cfg, n_patients=1)
    ble.update_afh(np.arange(0, 12))
    assert not np.any(ble.channel_map[:12])
    assert np.any(ble.channel_map[12:])
    # Force supervision timeout with unpowered sensor
    res = ble.transmit_step(0, t_start_s=0.0, dt_s=0.8, n_pkts=0, sinr_db=20.0, congestion_load=0.0,
                            rng=np.random.default_rng(0), is_powered=False)
    assert abs(res["aoi_s"] - 0.8) < 1e-9


def test_mahdrl_ddm_v4_genuine_hybrid_participation_and_checkpoint():
    env = HospitalV4Env(scenario="combined_worst_case", episode_duration_s=10.0)
    agent = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=42, batch_size=8)
    qmix = QMIXAgentV4(env.agent_obs_dim, env.n_agents, seed=42, batch_size=8)
    assert type(agent) is not type(qmix)
    assert agent.kind != qmix.kind

    # Snapshot initial parameters across all 4 sub-networks
    init_dqn = {k: v.clone() for k, v in agent.dqn.state_dict().items()}
    init_mix = {k: v.clone() for k, v in agent.mixer.state_dict().items()}
    init_act = {k: v.clone() for k, v in agent.actor.state_dict().items()}
    init_cri = {k: v.clone() for k, v in agent.ddpg_critic.state_dict().items()}

    obs, info = env.reset(seed=101)
    mask = info["action_mask"]
    metrics_list = []
    for _ in range(16):
        disc, cont = agent.act(obs, mask, greedy=False, eps=0.3)
        assert np.all(cont[:, 1] <= 4.0) and np.all(cont[:, 1] >= -8.0)
        nobs, r, _, trunc, ninfo = env.step(disc, cont)
        nmask = ninfo["action_mask"]
        agent.remember(obs, disc, cont, r, nobs, float(trunc), mask, nmask)
        m = agent.update()
        if m is not None:
            metrics_list.append(m)
        obs, mask = nobs, nmask
        if trunc:
            obs, info = env.reset(seed=102)
            mask = info["action_mask"]

    assert len(metrics_list) >= 5
    # Verify independent non-zero gradients in ALL THREE layers
    assert any(m["dqn_grad_norm"] > 0 for m in metrics_list)
    assert any(m["mixer_grad_norm"] > 0 for m in metrics_list)
    assert any(m["ddpg_critic_grad_norm"] > 0 for m in metrics_list)
    assert any(m["ddpg_actor_grad_norm"] > 0 for m in metrics_list)

    # Verify parameters actually changed in ALL FOUR sub-networks
    assert any(not torch.equal(init_dqn[k], v) for k, v in agent.dqn.state_dict().items())
    assert any(not torch.equal(init_mix[k], v) for k, v in agent.mixer.state_dict().items())
    assert any(not torch.equal(init_act[k], v) for k, v in agent.actor.state_dict().items())
    assert any(not torch.equal(init_cri[k], v) for k, v in agent.ddpg_critic.state_dict().items())

    # Verify checkpoint save & restore yields identical greedy actions
    sd = agent.state_dict()
    restored = MAHDRLDDMV4Agent(env.agent_obs_dim, env.n_agents, seed=999, batch_size=8)
    restored.load_state_dict(sd)
    d1, c1 = agent.act(obs, mask, greedy=True)
    d2, c2 = restored.act(obs, mask, greedy=True)
    assert np.array_equal(d1, d2)
    assert np.allclose(c1, c2)


def test_all_11_scenarios_conservation_and_safety():
    ctrl = FixedBestController(n_agents=11)
    for sc in SCENARIOS_V4:
        env = HospitalV4Env(scenario=sc, episode_duration_s=5.0)
        obs, info = env.reset(seed=777)
        mask = info["action_mask"]
        done = False
        while not done:
            d, c = ctrl.act(obs, mask, greedy=True)
            obs, _, term, trunc, info = env.step(d, c)
            mask = info["action_mask"]
            done = term or trunc
        summ = env.episode_summary()
        assert summ["conservation_ok"] is True, f"Conservation failed in {sc}: {summ}"
        assert summ["max_tx_dbm"] <= 17.0
        assert summ["rf_exposure_compliant"] is True
