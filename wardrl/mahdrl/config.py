"""Canonical MAHDRL hospital configuration.

There is one active configuration, ``configs/mahdrl/hospital.json``. It is the final
evaluated configuration with only its ``version``/``name`` labels changed (checked by
``tests/test_mahdrl_unified.py``). Experiments use the keyword overrides documented in
``configs/mahdrl/EXPERIMENT_OVERRIDES.md``.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CANONICAL_CONFIG = ROOT / "configs/mahdrl/hospital.json"
#: The frozen file the canonical configuration was derived from (kept unchanged).
FROZEN_SOURCE_CONFIG = ROOT / "configs/version4/hospital_v4_5charger.json"
#: Metadata keys that differ between the two files; the simulator never reads them.
METADATA_KEYS = ("version", "name", "derived_from", "derived_note")

#: Final hospital architecture (asserted by ``verify_topology``).
EXPECTED_TOPOLOGY = {
    "wards": 11,
    "patients": 110,
    "icu_patients": 10,
    "normal_patients": 100,
    "gateways": 23,
    "icu_gateways": 3,
    "rf_chargers": 55,
    "ris_panels": 2,
    "ris_elements_per_panel": 512,
    "icu_sampling_hz": 5.0,
    "normal_sampling_hz": 1.0,
}


def load_config(path: str | Path = CANONICAL_CONFIG) -> dict:
    return json.loads(Path(path).read_text())


def physics_view(cfg: dict) -> dict:
    """The configuration without metadata keys: what the simulator actually reads."""
    return {k: v for k, v in cfg.items() if k not in METADATA_KEYS}


def verify_topology(env) -> dict:
    """Return the measured topology of a constructed environment and whether it matches."""
    cfg = env.cfg
    ch = env.channel
    icu_gws = int(cfg["topology"]["icu_gateways"])
    measured = {
        "wards": int(env.n_agents),
        "patients": int(env.n_patients),
        "icu_patients": int(env.beds),
        "normal_patients": int(env.n_patients - env.beds),
        "gateways": int(ch.n_total_gateways),
        "icu_gateways": icu_gws if ch.gw_icu_aux is not None else 2,
        "rf_chargers": int(len(ch.charger_pos) * env.n_agents),
        "ris_panels": int(len(ch.ris_centers)) if env.dual_ris else 1,
        "ris_elements_per_panel": int(ch.n_elem),
        "icu_sampling_hz": float(cfg["workload"]["icu_sampling_hz"]),
        "normal_sampling_hz": float(cfg["workload"]["normal_sampling_hz"]),
    }
    return {"measured": measured, "expected": EXPECTED_TOPOLOGY, "ok": measured == EXPECTED_TOPOLOGY}
