"""Failure-first regression tests for the defects found in the preliminary training (no training is run).

D1 reward-definition mismatch: Python-env training used the 'primary' reward, while the PPO checkpoint was
   trained with experiment='curriculum' + joint_control and live ns-3 evaluation uses
   --reward-profile=curriculum-joint.
D2 exploration schedule: epsilon fell to its floor after a fixed 1,000 steps regardless of --steps.
Action-mapping checks: discrete and continuous actions must reach the simulator unchanged.
"""
import numpy as np
import pytest

from wardrl.hospital import train_offpolicy
from wardrl.hospital.gym_env import CHARGING_CHOICES, SAMPLING_CHOICES, HospitalGymEnv, small_settings
from wardrl.hospital.rl_baselines import DQNAgent


def _args(*extra):
    return train_offpolicy.build_parser().parse_args(["--algo", "dqn", "--steps", "100000", "--output", "x", *extra])


def test_d1_default_reward_profile_matches_ppo_training_and_ns3_evaluation():
    from wardrl.hospital.train import load_local_checkpoint
    args = _args()
    assert args.reward_profile == "curriculum-joint"
    flags = train_offpolicy.reward_flags(args.reward_profile)
    config = load_local_checkpoint(train_offpolicy.ROOT / "outputs/guided-experiments-10000/icu-110-candidate/best.pt")["config"]
    assert flags == {"freshness": config["experiment"] in {"freshness", "curriculum"},
                     "joint": bool(config["joint_control"])}


def test_d1_python_env_receives_the_selected_reward_profile():
    args = _args("--config", "", "--max-steps", "5")
    args.config = None
    env = train_offpolicy.make_env(args, settings=small_settings())
    assert (env.freshness, env.joint) == (True, True)
    args.reward_profile = "primary"
    env = train_offpolicy.make_env(args, settings=small_settings())
    assert (env.freshness, env.joint) == (False, False)


def test_d2_exploration_decay_scales_with_training_length():
    config = train_offpolicy.agent_config(_args(), n_agents=11, obs_dim=126)
    assert config.epsilon_decay_steps == 20_000                  # default: 20% of --steps
    agent = DQNAgent(config)
    agent.steps = 5_000                                         # where the old schedule had already hit 0.05
    assert agent.epsilon > .7
    explicit = train_offpolicy.agent_config(_args("--epsilon-decay-steps", "777"), n_agents=11, obs_dim=126)
    assert explicit.epsilon_decay_steps == 777


@pytest.mark.parametrize("field,index,choices", [("charging_fraction", 1, CHARGING_CHOICES),
                                                 ("sampling_scale", 2, SAMPLING_CHOICES)])
def test_discrete_action_fields_reach_the_simulator(field, index, choices):
    env = HospitalGymEnv(small_settings(), max_steps=5)
    env.reset(seed=3)
    for k, value in enumerate(choices):
        action = np.zeros(env.action_space.shape, np.int64)
        action[:, index] = k
        mapped = env.actions_from(action)
        assert all(getattr(a, field) == value for a in mapped.values())


def test_ris_code_and_association_reach_the_simulator():
    env = HospitalGymEnv(small_settings(), max_steps=5)
    env.reset(seed=3)
    action = np.zeros(env.action_space.shape, np.int64)
    action[:, 0] = 1
    action[:, 3] = 2
    mapped = env.actions_from(action)
    assert all(a.code == 1 % n and a.association_mode == "sticky" for a, n in zip(mapped.values(), env.code_counts))
    _, _, _, _, _ = env.step(action)
    codes = env.snapshot.get("ris_codes") or env.snapshot.get("codes")
    if codes is not None:
        assert all(int(c) == 1 % n for c, n in zip(codes.values(), env.code_counts))


def test_untrained_python_env_return_depends_on_actions():
    """The reward must be action-sensitive, otherwise no learner can improve it."""
    returns = []
    for charging in (0, 2):
        env = HospitalGymEnv(small_settings(), max_steps=40)
        env.reset(seed=11)
        total = 0.
        action = np.zeros(env.action_space.shape, np.int64)
        action[:, 1] = charging
        for _ in range(40):
            total += env.step(action)[1]
        returns.append(total)
    assert returns[0] != returns[1]
