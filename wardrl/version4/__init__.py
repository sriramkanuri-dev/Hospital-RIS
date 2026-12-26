"""MAHDRL Version 4 — Isolated Physics-Grounded Hybrid MARL Package.

Preserves Versions 1, 2, and 3 untouched.
"""
from .ble_link_v4 import BLELinkLayerV4, BLEPacket
from .channel_v4 import DualRISChannelModelV4
from .energy_ledger_v4 import IndependentEnergyLedgerV4, rectenna_efficiency_from_power_w
from .env_v4 import HospitalV4Env, SCENARIOS_V4
from .mahdrl_ddm_v4 import (
    AdaptivePhysicsHeuristic,
    DDPGAgentV4,
    DQNAgentV4,
    DuelingPERDQNAgentV4,
    FixedBestController,
    GreedyChannelAwareController,
    MAHDRLDDMV4Agent,
    QMIXAgentV4,
    RandomController,
)

__all__ = [
    "BLELinkLayerV4",
    "BLEPacket",
    "DualRISChannelModelV4",
    "IndependentEnergyLedgerV4",
    "rectenna_efficiency_from_power_w",
    "HospitalV4Env",
    "SCENARIOS_V4",
    "RandomController",
    "FixedBestController",
    "AdaptivePhysicsHeuristic",
    "GreedyChannelAwareController",
    "DQNAgentV4",
    "DDPGAgentV4",
    "QMIXAgentV4",
    "DuelingPERDQNAgentV4",
    "MAHDRLDDMV4Agent",
]
