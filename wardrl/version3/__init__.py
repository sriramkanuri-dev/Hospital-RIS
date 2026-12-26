"""MAHDRL Version 3 — Energy-Neutral Low-Power (2.4 GHz BLE 5.3 / 802.15.4) Package.

Isolated from Version 1 and Version 2 (wardrl/hospital).
"""
from .sim import HospitalV3Env, protocol_feasibility_comparison

__all__ = ["HospitalV3Env", "protocol_feasibility_comparison"]
