"""Hospital environment: 11 wards, 110 patients, multi-agent Gymnasium interface.

Implementation: ``wardrl/version4/env_v4.py`` (frozen, checksum-protected). This module
gives it a version-free name and makes the canonical configuration the default; the
simulation code, reward and physics are the frozen implementation, unchanged.
"""
from __future__ import annotations

from pathlib import Path

from wardrl.version4.env_v4 import (  # noqa: F401  (re-exported)
    CONT_HIGH_V4 as CONTINUOUS_HIGH,
    CONT_LOW_V4 as CONTINUOUS_LOW,
    N_DISCRETE_V4 as N_DISCRETE_ACTIONS,
    N_GW_MODES,
    N_RIS_CODES,
    SCENARIOS_V4 as SCENARIOS,
    HospitalV4Env,
    decode_discrete_v4 as decode_discrete_action,
    nrf52840_tx_current_ma,
)

from .config import CANONICAL_CONFIG


class HospitalEnv(HospitalV4Env):
    """The MAHDRL hospital environment with the canonical configuration as default.

    Behaviour is identical to the frozen ``HospitalV4Env``; only the default
    ``config_path`` differs (the canonical copy of the final configuration).
    """

    def __init__(self, config_path: str | Path = CANONICAL_CONFIG, scenario: str = "combined_worst_case", **kwargs):
        super().__init__(config_path=config_path, scenario=scenario, **kwargs)


def make_env(scenario: str = "combined_worst_case", episode_duration_s: float | None = None, **overrides) -> HospitalEnv:
    """Construct the canonical environment with documented overrides only."""
    return HospitalEnv(scenario=scenario, episode_duration_s=episode_duration_s, **overrides)
