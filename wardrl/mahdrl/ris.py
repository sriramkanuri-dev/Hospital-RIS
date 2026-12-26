"""Dual passive RIS channel model at 2.4 GHz (2 panels x 512 elements, 2-bit phases).

Implementation: ``DualRISChannelModelV4`` in ``wardrl/version4/channel_v4.py``:
free-space/log-distance path loss, Rician direct link, element-wise RIS cascade with
an analytical 5-code steering codebook, unit-modulus passive reflection
(``unit_modulus_error`` is 0.0) and SINR with thermal noise and interference.
"""
from wardrl.version4.channel_v4 import (  # noqa: F401
    C_LIGHT,
    K_BOLTZMANN,
    T_KELVIN,
    ChannelSnapshot,
    DualRISChannelModelV4 as DualRISChannelModel,
    dbm_to_w,
    fspl_amplitude,
    quantize_2bit,
    w_to_dbm,
)

__all__ = ["DualRISChannelModel", "ChannelSnapshot", "quantize_2bit", "fspl_amplitude",
           "dbm_to_w", "w_to_dbm", "C_LIGHT", "K_BOLTZMANN", "T_KELVIN"]
