"""MAHDRL hybrid controller (MAHDRL-DDM): DDPG continuous layer + masked Double Dueling
DQN discrete layer + QMIX mixer, with Lagrangian ICU/energy constraints, continuous
energy-balance projection and the final normal-ward and ICU TX safeguards.

Implementation: ``MAHDRLDDMV4Agent`` and ``compute_minimum_feasible_duty`` in
``wardrl/version4/mahdrl_ddm_v4.py`` (frozen; SHA-256 recorded in
``outputs/mahdrl-final-gap0093-20261225/SHA256SUMS``). The final evaluated configuration
is ``energy_projection=True, use_lagrangian=True`` (``FINAL_HYBRID_KWARGS``).
"""
from wardrl.version4.mahdrl_ddm_v4 import MAHDRLDDMV4Agent as MAHDRLDDMAgent, compute_minimum_feasible_duty  # noqa: F401

FINAL_HYBRID_KWARGS = {"energy_projection": True, "use_lagrangian": True}

#: The ten ablation configurations of the final study (environment or agent keyword arguments).
ABLATIONS = {
    "full_mahdrl_ddm": {},
    "without_lagrangian": {"use_lagrangian": False},
    "without_energy_projection": {"energy_projection": False},
    "dqn_without_ddpg": {"use_ddpg": False},
    "ddpg_without_adaptive_discrete": {"use_adaptive_discrete": False},
    "hybrid_without_qmix": {"use_qmix": False},
    "single_ris": {"dual_ris": False},
    "fixed_ris": {"fixed_ris": True},
    "fixed_charging": {"fixed_charging": True},
    "no_gateway_redundancy": {"gateway_redundancy": False},
}
ENV_ABLATION_KEYS = ("dual_ris", "fixed_ris", "fixed_charging", "gateway_redundancy")

__all__ = ["MAHDRLDDMAgent", "compute_minimum_feasible_duty", "FINAL_HYBRID_KWARGS", "ABLATIONS", "ENV_ABLATION_KEYS"]
