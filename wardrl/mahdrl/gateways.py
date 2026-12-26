"""Gateway management: 23 BLE gateways (2 per normal ward, 3 in the ICU ward).

Implementation, all in the frozen ``wardrl/version4`` package:

* Geometry: ``DualRISChannelModelV4._init_geometry`` (primary and backup gateways on
  opposite ceiling corners; the third ICU warm-standby gateway at (3.9, 3.0, 2.8) m).
* Per-ward association choice: the discrete action's gateway mode
  (``decode_discrete_action`` -> (ris_code, gw_mode)).
* Causal warm-standby failover: ``HospitalV4Env.step`` switches a ward to the gateway
  that is still up as soon as its selected gateway goes down (missed beacon), without
  waiting for the next 250 ms decision; ``feasible_action_mask`` masks unusable choices.
* ICU reception diversity: in ``HospitalV4Env.step`` each ICU packet uses the best SINR
  among the ICU gateways that are up (primary, backup and the third ICU gateway);
  normal wards have no diversity.
* Gateway failure scenario: ``scenario_params("gateway_failure", ...)``.
"""
from .environment import N_GW_MODES, decode_discrete_action  # noqa: F401
