"""Live persistent-ns-3 Gymnasium environment: contracts, determinism, resets, timeouts, cleanup."""
import json
import os
from pathlib import Path

import numpy as np
import pytest
import torch

from hospital_ns3.gym_ns3 import DEFAULT_CONFIG, ISSUE06_FLAGS, ROOT, Ns3HospitalGymEnv

BINARY = ROOT / 'NS-3 Simulation/build/hospital-ns3'
CHECKPOINT = ROOT / 'outputs/guided-experiments-10000/icu-110-candidate/best.pt'
pytestmark = pytest.mark.skipif(not (BINARY.is_file() and DEFAULT_CONFIG.is_file()),
                                reason='canonical ns-3 binary or Issue 06 config absent')


def _ns3_children():
    """Live ns-3 processes whose parent is this test process."""
    me, count = os.getpid(), 0
    for entry in Path('/proc').iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / 'stat').read_text().rsplit(')', 1)[1].split()
            cmd = (entry / 'cmdline').read_bytes()
        except OSError:
            continue
        if int(stat[1]) == me and b'hospital-ns3' in cmd and stat[0] != 'Z':
            count += 1
    return count


def _episode(env, seed, actions):
    obs, _ = env.reset(seed=seed)
    trace = [obs]
    for action in actions:
        obs, reward, terminated, truncated, info = env.step(action)
        trace += [obs, reward]
        if truncated:
            break
    return trace, truncated, info


def test_contracts_110_patients_truncation_and_power_cap(tmp_path):
    env = Ns3HospitalGymEnv(duration=1., output_dir=tmp_path)
    try:
        obs, info = env.reset(seed=97303)
        assert info['n_patients'] == 110 and env.n_agents == 11 and info['enabled_sensors'] == 110
        assert env.observation_space.contains(obs)
        env.action_space.seed(1)
        steps = 0
        while True:
            obs, reward, terminated, truncated, info = env.step(env.action_space.sample())
            steps += 1
            if truncated:
                break
            assert env.observation_space.contains(obs) and np.isfinite(reward) and not terminated
            assert info['max_tx_dbm'] <= 17.0
        assert steps == 4 and info['end'] == 'done'      # 1 s / 0.25 s control interval
        result = json.loads(Path(info['episode_output']).read_text())
        assert len(result['per_patient']) == 110 and abs(result['energy']['residual_j']) < 1e-9
        with pytest.raises(ValueError):
            env.reset(seed=1); env.step(np.zeros((11, 3), np.int64))
    finally:
        env.close()
    assert _ns3_children() == 0


def test_same_seed_and_actions_are_deterministic_across_repeated_resets(tmp_path):
    env = Ns3HospitalGymEnv(duration=1., output_dir=tmp_path)
    try:
        env.action_space.seed(7)
        actions = [env.action_space.sample() for _ in range(5)]
        first, _, _ = _episode(env, 97301, actions)
        env.reset(seed=97302); env.step(actions[0])            # abandoned mid-episode
        second, truncated, _ = _episode(env, 97301, actions)
        assert truncated
        assert all(np.array_equal(a, b) for a, b in zip(first, second))
        other, _, _ = _episode(env, 97302, actions)
        assert not all(np.array_equal(a, b) for a, b in zip(first, other))
    finally:
        env.close()
    assert _ns3_children() == 0


def test_timeout_aborts_and_cleans_up(tmp_path):
    env = Ns3HospitalGymEnv(duration=1., output_dir=tmp_path, step_timeout_s=1e-3)
    with pytest.raises(TimeoutError):
        env.reset(seed=97303)
    assert env._thread is None
    env.close()
    assert _ns3_children() == 0


@pytest.mark.skipif(not CHECKPOINT.is_file(), reason='preserved checkpoint absent')
def test_frozen_checkpoint_through_gym_matches_direct_persistent_run(tmp_path):
    """Integration fidelity: the bridge must not change what ns-3 executes."""
    from hospital_ns3 import persistent_hospital
    from hospital_ns3.closed_loop import load_checkpoint
    model = load_checkpoint(CHECKPOINT)
    env = Ns3HospitalGymEnv(duration=1., output_dir=tmp_path / 'gym')
    try:
        env.reset(seed=97303)
        while True:
            with torch.no_grad():
                actions = model.decision(env.last_raw_observation, greedy=True)[0]
            *_, truncated, info = env.step(actions)
            if truncated:
                break
    finally:
        env.close()
    gym_result = json.loads(Path(info['episode_output']).read_text())
    direct = tmp_path / 'direct'
    saved = os.environ.get('HOSPITAL_NS3_ATTRIBUTES')     # main() exports --ns3-attribute; keep it test-local
    try:
        persistent_hospital.main([f'--config={DEFAULT_CONFIG}', f'--output={direct}', '--seed=97303', '--duration=1',
                                  *ISSUE06_FLAGS, '--ris-policy=geometry-live-minimax', f'--checkpoint={CHECKPOINT}'])
    finally:
        if saved is None:
            os.environ.pop('HOSPITAL_NS3_ATTRIBUTES', None)
        else:
            os.environ['HOSPITAL_NS3_ATTRIBUTES'] = saved
    direct_result = json.loads(direct.read_text())
    keys = ('generated', 'received', 'peak_aoi_s', 'mean_aoi_s', 'handover_confirmations', 'data_mpdu_tx',
            'final_tx_power_dbm', 'battery_final_j')
    for a, b in zip(gym_result['per_patient'], direct_result['per_patient']):
        assert {k: a[k] for k in keys} == {k: b[k] for k in keys}
    assert _ns3_children() == 0


def test_proposed_mahdrl_ddm_runs_on_live_ns3(tmp_path):
    """Smoke only: the proposed variant acts, learns and stays bounded on 110-patient ns-3."""
    from wardrl.hospital.mahdrl_hybrid import smoke_train_ddm
    env = Ns3HospitalGymEnv(duration=1.5, output_dir=tmp_path, ris_policy='controller')
    try:
        agent, losses, rewards = smoke_train_ddm(env, steps=10, seed=3, device='cpu', batch_size=4)
    finally:
        env.close()
    assert agent.updates >= 1 and all(np.isfinite(np.ravel(losses))) and all(np.isfinite(rewards))
    assert _ns3_children() == 0
    results = [json.loads(p.read_text()) for p in tmp_path.glob('episode-*') if p.suffix == '' and p.is_file()]
    assert results, 'at least one completed ns-3 episode'
    for result in results:
        assert len(result['per_patient']) == 110
        powers = [x for row in result['per_patient']
                  for x in (row.get('primary_phy_tx_power_dbm'), row.get('backup_phy_tx_power_dbm'),
                            row.get('final_tx_power_dbm')) if isinstance(x, (int, float))]
        assert powers and max(powers) <= 17.0      # ns-3 PHY-reported transmit power, not only the command


def test_episode_does_not_leak_ns3_attributes_into_caller_environment(tmp_path, monkeypatch):
    """main() exports --ns3-attribute via os.environ; in-process episodes must restore the caller's value."""
    from hospital_ns3.gym_ns3 import NS3_ATTRIBUTES_ENV
    monkeypatch.delenv(NS3_ATTRIBUTES_ENV, raising=False)
    env = Ns3HospitalGymEnv(duration=0.5, output_dir=tmp_path)
    try:
        env.reset(seed=97303)
        while not env.step(env.action_space.sample())[3]:
            pass
    finally:
        env.close()
    assert NS3_ATTRIBUTES_ENV not in os.environ
    with pytest.raises(ValueError):
        Ns3HospitalGymEnv(duration=0.5, output_dir=tmp_path / 'z').reset(seed=0)


FROZEN_DDPG = ROOT / 'outputs/preliminary-training-20261224/seed1-110p/ddpg/agent.pt'


@pytest.mark.skipif(not FROZEN_DDPG.exists(), reason='frozen DDPG checkpoint not present')
def test_frozen_ddpg_checkpoint_runs_on_live_ns3_with_held_ris_and_power_cap(tmp_path):
    """DDPG inference only (no training): continuous actions map to sampling/charging, RIS phase is held."""
    from wardrl.hospital.rl_baselines import AgentConfig, DDPGAgent
    env = Ns3HospitalGymEnv(duration=1., output_dir=tmp_path, ris_policy='controller')
    agent = DDPGAgent(AgentConfig(n_agents=env.n_agents, obs_dim=env.agent_obs_dim, device='cpu'))
    digest = FROZEN_DDPG.read_bytes()
    agent.load(FROZEN_DDPG)
    try:
        obs, _ = env.reset(seed=97303)
        codes0, scales = None, []
        while True:
            action = agent.act(obs, greedy=True)
            assert env.continuous_action_space.contains(action)
            mapped = env.actions_from(action)
            scales.append([mapped[w].sampling_scale for w in env.ward_ids])
            if codes0 is None:
                codes0 = dict(env.controller.codes)
            obs, _, _, truncated, info = env.step(action)
            if truncated:
                break
            assert info['max_tx_dbm'] <= 17.0
            assert dict(env.controller.codes) == codes0          # held: DDPG never changes the RIS phase
    finally:
        env.close()
    assert np.allclose(np.asarray(scales), np.asarray(scales)[:, :].clip(0.75, 1.6))
    assert FROZEN_DDPG.read_bytes() == digest                    # weights untouched
    assert _ns3_children() == 0


def test_sampling_override_gives_identical_workload_for_different_controllers(tmp_path):
    generated = []
    for k, sampling in enumerate((0, 2)):
        env = Ns3HospitalGymEnv(duration=1., output_dir=tmp_path / str(k), sampling_override=1.0)
        try:
            env.reset(seed=97303)
            action = np.zeros(env.action_space.shape, np.int64)
            action[:, 2] = sampling                              # controllers ask for 0.75 vs 1.6
            while True:
                *_, truncated, info = env.step(action)
                if truncated:
                    break
        finally:
            env.close()
        result = json.loads(Path(info['episode_output']).read_text())
        generated.append(sum(p['generated'] for p in result['per_patient']))
    assert generated[0] == generated[1]
