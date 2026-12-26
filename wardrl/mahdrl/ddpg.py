"""DDPG continuous control: per-ward (charging duty cycle, sensor TX power in dBm).

Implementation: ``DDPGAgentV4``, ``ContinuousActor`` and ``ContinuousCritic`` in
``wardrl/version4/mahdrl_ddm_v4.py``. Actions are bounded to duty [0.10, 0.90] and
TX power [-8, +4] dBm; the environment also clamps TX power to the 17 dBm cap.
"""
from wardrl.version4.mahdrl_ddm_v4 import (  # noqa: F401
    ContinuousActor,
    ContinuousCritic,
    DDPGAgentV4 as DDPGAgent,
)

__all__ = ["DDPGAgent", "ContinuousActor", "ContinuousCritic"]
