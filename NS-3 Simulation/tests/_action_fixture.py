"""Shared fixture for the persistent-hospital learned-action spec tests.

A deterministic stand-in policy returns fixed WardActions so that each test
exercises the ns-3 action mapping, not the trained network.
"""
import json
import os
from pathlib import Path

from hospital_ns3 import closed_loop, persistent_hospital
from wardrl.hospital.sim import WardAction

ROOT = Path(__file__).resolve().parents[1]
BASE_CONFIG = ROOT / "config/dynamic-test/one-ward-two-beds.json"
BINARY = Path(os.environ.get("HOSPITAL_SERVICE_BINARY", ROOT / "build/hospital-ns3"))


def make_config(tmp_path, *, beds=2, aps=1, sensor_power_w=None, name="config.json"):
    data = json.loads(BASE_CONFIG.read_text())
    data["wards"][0]["beds"] = beds
    data["wards"][0]["manual_aps"] = aps
    if sensor_power_w is not None:
        data["radio"]["sensor_power_w"] = sensor_power_w
    path = tmp_path / name
    path.write_text(json.dumps(data))
    return path


class FixedPolicy:
    def __init__(self, **fields):
        self.fields = fields

    def decision(self, observations, greedy=True):
        return ({ward_id: WardAction(code=0, charging_fraction=.6, sampling_scale=1., **self.fields)
                 for ward_id, *_rest in observations}, None, None, None, None)


def run(tmp_path, monkeypatch, label, config, flags, seed=48201, duration=6., interval=.25, **fields):
    monkeypatch.setattr(closed_loop, "load_checkpoint", lambda path: FixedPolicy(**fields))
    checkpoint = tmp_path / "fixed.pt"
    checkpoint.write_bytes(b"stand-in; loader replaced")
    out = tmp_path / f"{label}.json"
    persistent_hospital.main(["--config", str(config), "--output", str(out), "--binary", str(BINARY),
                              "--seed", str(seed), "--duration", str(duration), "--interval", str(interval),
                              "--control-interval", "1", "--channels", "1", "--propagation", "reflected",
                              "--controller", "mahdrl", "--checkpoint", str(checkpoint),
                              "--ris-policy", "geometry-minimax", "--tpc", "off", "--charger", "off",
                              "--initial-battery-j", "50", *flags])
    rows = [json.loads(line) for line in out.with_suffix(".patients.jsonl").read_text().splitlines()]
    final = {}
    for row in rows:
        final[row["patient_id"]] = row
    return json.loads(out.read_text()), final, rows
