"""BLE 5.3 link layer (nRF52840 class): connection events, AFH, retries, PER from SINR.

Implementation: ``BLELinkLayerV4`` and ``ble_per_from_sinr_db`` in
``wardrl/version4/ble_link_v4.py``. This is a custom Python BLE model, not a
Bluetooth SIG-qualified stack.
"""
from wardrl.version4.ble_link_v4 import BLELinkLayerV4 as BLELinkLayer, BLEPacket, ble_per_from_sinr_db  # noqa: F401

__all__ = ["BLELinkLayer", "BLEPacket", "ble_per_from_sinr_db"]
