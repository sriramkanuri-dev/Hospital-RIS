# MAHDRL — ICU Gateway Root-Cause Report (Restored Original Design)

- **Provenance confirmed across repository history:**
  - `configs/version3/hospital_v3_nrf52840_2p4ghz.json:12`: `"icu_gateways": 3`
  - `configs/version4/hospital_v4_2p4ghz.json:11`: `"icu_gateways": 3`
  - `configs/version4/hospital_v4_5charger.json:11`: `"icu_gateways": 3`
  - `VERSION_3_ARCHITECTURE.md:7`: "`3` ICU gateways (Ward 11), `2` normal gateways/ward."
- **Root cause:** `wardrl/version4/channel_v4.py` only instantiated `gw_primary` (`[1.0, 3.0, 2.8] m`) and `gw_backup` (`[11.0, 3.0, 2.8] m`), silently ignoring `"icu_gateways": 3`. During `pri_gw_up=0` outages, West-side ICU bed `P101` (`x = 1.8 m`) had to transmit `9.4 m` to the far East backup gateway, producing the final `2/900` AoI violations.
- **Not a new expansion:** Restores the exact original intended **23-gateway hospital architecture (`20` normal + `3` ICU)**.
