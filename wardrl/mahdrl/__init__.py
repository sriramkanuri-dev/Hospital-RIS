"""MAHDRL: Multi-Agent Hybrid Deep Reinforcement Learning for RIS-Assisted
Energy-Efficient Hospital Monitoring.

This is the single active, version-independent interface to the MAHDRL system.
The simulation and controller code it exposes is the frozen final implementation in
``wardrl/version4/`` (kept in place so its recorded SHA-256 checksums, the trained
checkpoints and every historical reproduction script keep working). Nothing here
changes controller mathematics, weights, rewards or physics.

Module map:
    environment   HospitalEnv, SCENARIOS, action constants
    mobility      scenario disturbances and patient movement
    ris           dual passive RIS channel model
    ble           BLE link layer
    network       link budget -> SINR -> packet delivery
    gateways      23 gateways, failover, ICU reception diversity
    harvesting    RF charging and rectenna model
    energy        battery and energy ledger
    dqn, ddpg, qmix, hybrid, baselines   controllers
    checkpoints   controller registry and frozen-checkpoint loader
    training, evaluation, statistics, visualization
"""
from .checkpoints import CONTROLLERS, FINAL_CHECKPOINT_ROOT, LEARNED, BASELINES, load_controller, new_agent
from .config import CANONICAL_CONFIG, EXPECTED_TOPOLOGY, load_config, verify_topology
from .environment import SCENARIOS, HospitalEnv, make_env
from .hybrid import ABLATIONS, MAHDRLDDMAgent

TITLE = "MAHDRL: Multi-Agent Hybrid Deep Reinforcement Learning for RIS-Assisted Energy-Efficient Hospital Monitoring"

__all__ = [
    "TITLE", "HospitalEnv", "make_env", "SCENARIOS", "CANONICAL_CONFIG", "EXPECTED_TOPOLOGY", "load_config",
    "verify_topology", "CONTROLLERS", "LEARNED", "BASELINES", "FINAL_CHECKPOINT_ROOT", "load_controller",
    "new_agent", "MAHDRLDDMAgent", "ABLATIONS",
]
