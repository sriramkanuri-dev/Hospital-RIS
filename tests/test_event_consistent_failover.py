"""Failure-first regression test for event-consistent BLE gateway failover."""
from __future__ import annotations

from pathlib import Path
import numpy as np

from wardrl.version4 import HospitalV4Env

CFG_5CH = Path(__file__).resolve().parents[1] / "configs/version4/hospital_v4_5charger.json"


def test_event_consistent_failover_no_blackout_on_outage_step():
    """When primary GW fails on step 42 (step_frac=0.35), warm-standby link-layer
    failover must switch to backup GW immediately instead of suffering a -65 dB
    blackout for an entire 250 ms RL decision interval.
    """
    env = HospitalV4Env(config_path=CFG_5CH, scenario="gateway_failure", episode_duration_s=30.0)
    obs, info = env.reset(seed=99302)
    disc = np.full(env.n_agents, 2 * 2 + 0, dtype=np.int64)  # RIS=2, primary GW=0
    cont = np.tile(np.array([0.90, 0.0], dtype=np.float32), (env.n_agents, 1))
    blackout_seen = False
    for step_idx in range(env.max_steps):
        obs, _r, _t, _tr, info = env.step(disc, cont)
        if not info["pri_gw_up"] and env.gateway_redundancy:
            # With fast link-layer failover to warm-standby backup GW, no ward
            # should sit on the dead primary gateway with -60 dB SINR.
            if float(np.min(env.last_sinr_db[env.icu_ward])) < -30.0:
                blackout_seen = True
                break
    assert blackout_seen is False, "Stale primary gateway caused a 250 ms blackout during outage step!"
    assert int(np.sum(env.gw_handovers)) > 0
