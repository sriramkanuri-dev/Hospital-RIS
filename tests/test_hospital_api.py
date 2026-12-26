import asyncio
import time

from httpx import ASGITransport, AsyncClient

from wardrl.hospital.api import create_app


def test_api_loads_joint_control_checkpoint_for_inference():
    from pathlib import Path
    checkpoint = Path(__file__).resolve().parents[1] / "outputs/final-research/training-stabilized/joint-s341/best.pt"
    if not checkpoint.is_file():
        import pytest
        pytest.skip("historical joint-control checkpoint unavailable")
    import torch
    from wardrl.hospital.api import load_policy_checkpoint
    before = checkpoint.read_bytes()
    policy = load_policy_checkpoint(checkpoint)
    assert policy.joint_control
    settings_path = Path(__file__).resolve().parents[1] / "configs/hospital_v2_selected.json"
    from wardrl.hospital.settings import HospitalSettings
    from wardrl.hospital.learning import observe
    sim = HospitalSettings.load(settings_path).simulation(seed=93301)
    with torch.inference_mode():
        actions = policy.decision(observe(sim, sim.snapshot()), greedy=True)[0]
    assert len(actions) == 11
    assert all(action.association_mode in policy.association_choices for action in actions.values())
    assert checkpoint.read_bytes() == before


def test_shared_lifecycle_and_website_integration(tmp_path):
    asyncio.run(check_lifecycle(tmp_path))


async def check_lifecycle(tmp_path):
    app = create_app(tmp_path / "state.sqlite3")
    async with app.router.lifespan_context(app), AsyncClient(
        transport=ASGITransport(app=app), base_url="http://127.0.0.1:8502"
    ) as client:
        animation = await client.get("http://127.0.0.1:8501/")
        command = await client.get("http://127.0.0.1:8502/")
        assert animation.status_code == command.status_code == 200
        assert "Hospital Signal Simulation" in animation.text
        assert "Hospital Command Centre" in command.text
        assert (await client.get("/assets/animation.js")).status_code == 200
        started = (await client.post("/api/control/start")).json()
        assert (await client.post("/api/control/start")).json()["experiment"] == started["experiment"]
        assert (await client.post("/api/control/suspend")).json()["suspended"]
        until = time.monotonic() + 3
        while time.monotonic() < until:
            snapshot = (await client.get("http://127.0.0.1:8501/api/state")).json()
            if snapshot["telemetry"]["time_s"] > 0:
                break
            await asyncio.sleep(.05)
        assert snapshot["telemetry"]["time_s"] > 0
        assert not snapshot["events"]
        assert (await client.put("/api/settings", json={"wards": [{"beds": 3}]})).status_code == 409
        await client.post("/api/control/stop")
        assert (await client.post("/api/priority", json={"patient_id": 1, "priority": "critical"})).status_code == 200
        assert (await client.post("/api/infrastructure", json={"operation": "add_bed", "ward_id": 1})).status_code == 200
        assert (await client.get("/api/topology?ward_id=1")).json()["counts"]["beds"] == 11
        assert (await client.get("/api/export.csv")).text.startswith("id,ward,ward_kind,priority")
        assert len((await client.get("/api/history")).json()) == 1
        configured = (await client.put("/api/settings", json={"mode": "static", "wards": [{"beds": 3}]})).json()
        assert configured["topology"]["counts"]["beds"] == 3
        assert (await client.post("/api/infrastructure", json={"operation": "add_bed", "ward_id": 1})).status_code == 422


def test_icu_power_controls_and_live_telemetry(tmp_path):
    asyncio.run(check_icu_power_controls(tmp_path))


async def check_icu_power_controls(tmp_path):
    from wardrl.hospital.settings import HospitalSettings
    from wardrl.hospital.sim import InfrastructurePowerConfig
    from wardrl.hospital.topology import hospital_config

    setup = HospitalSettings(topology=hospital_config(icu=True),
                             infrastructure_power=InfrastructurePowerConfig())
    app = create_app(tmp_path / "icu.sqlite3", setup)
    async with app.router.lifespan_context(app), AsyncClient(
        transport=ASGITransport(app=app), base_url="http://127.0.0.1:8502"
    ) as client:
        state = (await client.get("/api/state")).json()
        assert state["topology"]["counts"]["wards"] == 11
        assert state["topology"]["counts"]["beds"] == 110
        assert state["telemetry"]["infrastructure_power"]["powered_aps"] == 23
        icu_ids = [row["id"] for row in state["telemetry"]["patients"] if row["ward"] == 11]
        for patient_id in icu_ids:
            assert (await client.post("/api/priority", json={
                "patient_id": patient_id, "priority": "normal"})).status_code == 200
        await client.post("/api/control/start")
        until = time.monotonic() + 2
        while time.monotonic() < until:
            state = (await client.get("/api/state")).json()
            if state["telemetry"]["time_s"] > 0:
                break
            await asyncio.sleep(.05)
        assert all(row["priority"] == "critical" for row in state["telemetry"]["patients"]
                   if row["ward"] == 11)
        assert (await client.post("/api/failure", json={"component": "ap", "ward_id": 11,
                                                        "ap_id": 1, "failed": True})).status_code == 200
        await asyncio.sleep(.35)
        state = (await client.get("/api/state")).json()
        assert state["telemetry"]["active_aps"]["11"] == [2]
        assert all(row["ap"] == 2 for row in state["telemetry"]["patients"] if row["ward"] == 11)
        await client.post("/api/failure", json={"component": "ap", "ward_id": 11,
                                                 "ap_id": 2, "failed": True})
        await asyncio.sleep(.35)
        state = (await client.get("/api/state")).json()
        assert state["telemetry"]["active_aps"]["11"] == [3]
        assert all(row["ap"] == 3 for row in state["telemetry"]["patients"] if row["ward"] == 11)
        await client.post("/api/failure", json={"component": "ap", "ward_id": 11,
                                                 "ap_id": 1, "failed": False})
        await client.post("/api/failure", json={"component": "ap", "ward_id": 11,
                                                 "ap_id": 2, "failed": False})
        cut = await client.post("/api/power/mains", json={"mains_on": False})
        assert cut.status_code == 200
        await asyncio.sleep(.35)
        state = (await client.get("/api/state")).json()
        assert state["telemetry"]["infrastructure_power"]["mains_on"] is False
        await client.post("/api/power/mains", json={"mains_on": True})
        await asyncio.sleep(.35)
        state = (await client.get("/api/state")).json()
        assert state["telemetry"]["infrastructure_power"]["mains_on"] is True
        await client.post("/api/control/stop")
        assert (await client.get("/assets/command.js")).status_code == 200
