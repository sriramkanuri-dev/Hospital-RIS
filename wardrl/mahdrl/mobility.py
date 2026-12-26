"""Patient mobility, staff movement, body shadowing and the other scenario disturbances.

Implementation: ``scenario_params`` in ``wardrl/version4/env_v4.py`` (per-step
disturbance profile) and the bed-position random walk in
``DualRISChannelModelV4.step(mobility_std_m=...)`` in ``wardrl/version4/channel_v4.py``.
``changing_positions`` uses a 0.15 m step deviation and ``combined_worst_case`` 0.10 m.
"""
from wardrl.version4.env_v4 import SCENARIOS_V4 as SCENARIOS, scenario_params  # noqa: F401

__all__ = ["SCENARIOS", "scenario_params"]
