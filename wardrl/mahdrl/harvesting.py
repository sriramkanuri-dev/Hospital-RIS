"""RF energy harvesting: 55 ward-local 2.4 GHz chargers (5 per ward, 4 W EIRP each).

Implementation: charger geometry and incident RF power in ``DualRISChannelModelV4``,
the power-dependent rectenna efficiency ``rectenna_efficiency_from_power_w`` and
``IndependentEnergyLedgerV4.record_harvest`` (duty-cycled ON-power, PMU efficiency).
Aggregate exposure is checked against the ICNIRP 10 W/m^2 public limit by
``DualRISChannelModelV4.aggregate_rf_exposure_wm2``.
"""
from wardrl.version4.energy_ledger_v4 import rectenna_efficiency_from_power_w  # noqa: F401

__all__ = ["rectenna_efficiency_from_power_w"]
