"""Network communication: physical link budget, SINR and per-packet delivery.

A packet's path is: sensor TX power (capped by ``tx_power_max_dbm`` = 4 dBm, well below
the 17 dBm regulatory cap) -> ``DualRISChannelModel.step`` (received power and SINR at
each gateway) -> ``BLELinkLayer.transmit_step`` (connection events, retries, PER) ->
server-side AoI in ``HospitalEnv.step``. Multi-gateway reception diversity and causal
failover are in ``wardrl.mahdrl.gateways``.
"""
from .ble import BLELinkLayer, BLEPacket, ble_per_from_sinr_db  # noqa: F401
from .environment import nrf52840_tx_current_ma  # noqa: F401
from .ris import ChannelSnapshot, DualRISChannelModel, dbm_to_w, w_to_dbm  # noqa: F401
