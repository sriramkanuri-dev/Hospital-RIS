"""Tests for the canonical unified MAHDRL web dashboard and live simulation API (Q03)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from wardrl.mahdrl.web_api import create_app


def test_web_health_and_provenance() -> None:
    client = TestClient(create_app())
    h = client.get("/api/health")
    assert h.status_code == 200
    hd = h.json()
    assert hd["status"] == "OK"
    assert hd["backend"] == "wardrl.mahdrl"
    assert hd["final_results_present"] is True
    assert hd["hardware_status"] == "NOT VERIFIED"

    p = client.get("/api/provenance")
    assert p.status_code == 200
    pd = p.json()
    assert "NOT VERIFIED" in pd["physical_hardware"]
    assert "NOT VERIFIED" in pd["bluetooth_sig"]
    assert any("30 s" in lim and "108.42/110" in lim for lim in pd["limitations"])


def test_web_topology_matches_canonical_hospital() -> None:
    client = TestClient(create_app())
    r = client.get("/api/topology")
    assert r.status_code == 200
    t = r.json()
    assert len(t["wards"]) == 11
    total_gws = sum(len(w["gateways"]) for w in t["wards"])
    icu_gws = sum(len(w["gateways"]) for w in t["wards"] if w["is_icu"])
    total_chg = sum(len(w["chargers"]) for w in t["wards"])
    total_ris = sum(len(w["ris_panels"]) for w in t["wards"])
    assert total_gws == 23
    assert icu_gws == 3
    assert total_chg == 55
    assert total_ris == 2
    assert len(t["controllers"]) == 9
    assert len(t["scenarios"]) == 11


def test_web_live_step_reset_and_results() -> None:
    client = TestClient(create_app())
    s0 = client.get("/api/state").json()
    assert len(s0["patients"]) == 110
    assert s0["step"] == 0

    s1 = client.post("/api/step").json()
    assert s1["step"] == 1
    assert s1["controller"] == "mahdrl-ddm"

    s2 = client.post("/api/control/step").json()
    assert s2["step"] == 2

    sr = client.post(
        "/api/reset",
        json={"controller": "fixed", "scenario": "stationary", "seed": 100801, "duration_s": 10.0, "train_seed": 0},
    ).json()
    assert sr["controller"] == "fixed"
    assert sr["scenario"] == "stationary"
    assert sr["step"] == 0

    res = client.get("/api/results")
    assert res.status_code == 200
    rd = res.json()
    assert rd["controllers_30s"]["mahdrl-ddm-v4"]["mean_return"] == -79.4414
    assert rd["mahdrl_300s"]["avg_neutral"] == 110.0
    assert rd["mahdrl_300s"]["neg_obs"] == 0
    assert rd["mahdrl_300s"]["icu_violations"] == 0


def test_web_static_frontend_assets_served() -> None:
    client = TestClient(create_app())
    idx = client.get("/")
    assert idx.status_code == 200
    assert "hospital-canvas" in idx.text
    assert "HARDWARE: NOT VERIFIED" in idx.text
    assert client.get("/static/style.css").status_code == 200
    js = client.get("/static/app.js")
    assert js.status_code == 200
    assert "/api/results" in js.text
    assert "/api/events" in js.text
