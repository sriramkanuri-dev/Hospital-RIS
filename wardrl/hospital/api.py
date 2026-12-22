"""Local dual-site service with one authoritative simulation and SQLite history."""
import argparse
import asyncio
import base64
from hmac import compare_digest
import os
from contextlib import asynccontextmanager, closing
import csv
from dataclasses import asdict, replace
import io
import json
from pathlib import Path
import sqlite3
import time

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel
import uvicorn

from .settings import HospitalSettings, ward_config
from .sim import WardAction

WEB = Path(__file__).with_name("web")


def load_policy_checkpoint(path):
    """Load inference architecture from checkpoint provenance, including v4 heads."""
    import torch
    import numpy as np
    from .learning import HierarchicalPolicy
    # Project checkpoints are locally generated and hash-audited. Keep PyTorch's
    # restricted loader enabled; only allow the NumPy scalar/dtype objects used
    # by the saved metrics metadata.
    allowed = [np.core.multiarray.scalar, np.dtype]
    for name in ("Int64DType", "Float64DType"):
        cls = getattr(getattr(np, "dtypes", None), name, None)
        if cls is not None:
            allowed.append(cls)
    with torch.serialization.safe_globals(allowed):
        state = torch.load(path, map_location="cpu", weights_only=True)
    config = state.get("config", {})
    model = HierarchicalPolicy(config.get("packet_options", 0),
                               config.get("joint_control", False))
    model.load_state_dict(state["model"])
    model.geometry_prior_enabled = config.get("experiment") in {"guided", "freshness", "curriculum"}
    model.compatible_actions = bool(config.get("ns3_compatible_actions", False))
    return model.eval()


class Setup(BaseModel):
    wards: list[dict]
    mode: str = "dynamic"
    beds_per_ap: int = 7
    inter_ward_gap_m: float = 3.
    network: dict = {}
    radio: dict = {}
    infrastructure_power: dict | None = None


class InfrastructureChange(BaseModel):
    operation: str
    ward_id: int | None = None
    bed_id: int | None = None
    manual_aps: int | None = None
    ward: dict | None = None


class PriorityChange(BaseModel):
    patient_id: int
    priority: str


class MainsChange(BaseModel):
    mains_on: bool


class FailureChange(BaseModel):
    component: str
    failed: bool
    ward_id: int | None = None
    ap_id: int | None = None


class WardControls(BaseModel):
    code: int | None = None
    charging_fraction: float = 1.
    rate_fraction: float = 1.
    active_aps: tuple[int, ...] | None = None
    max_packets: float | None = None


class Service:
    def __init__(self, database, initial_settings):
        self.db_path = database
        self.simulation = (initial_settings or HospitalSettings()).simulation()
        self.running = False
        self.run_id = None
        self.revision = 0
        self.topology_revision = 0
        self.next_summary_s = 0.
        self.pending = []
        self.error = None
        self.overrides = {}
        self.model = None
        self.controller = "AoI heuristic"
        self.geometry_control = False

    def payload(self, include_topology=True, view="full"):
        snapshot = self.simulation.snapshot()
        if view == "animation":
            fields = ("id", "ap", "priority", "rf_w", "dc_w")
            snapshot["patients"] = [{key: row[key] for key in fields if key in row}
                                    for row in snapshot["patients"]]
        payload = {"running": self.running, "suspended": self.simulation.transmissions_suspended,
                   "experiment": self.run_id, "error": self.error, "telemetry": snapshot}
        if view != "command":
            payload["events"] = list(self.simulation.events)[-64:]
        if include_topology:
            payload["topology"] = self.simulation.topology.export()
            if view != "animation":
                payload["settings"] = self.configuration()
        payload["controller"] = self.controller
        return payload

    def configuration(self):
        topology = self.simulation.topology
        return {"mode": topology.config.mode, "beds_per_ap": topology.config.beds_per_ap,
                "inter_ward_gap_m": topology.config.inter_ward_gap_m,
                "wards": [asdict(ward.config) for ward in topology.wards],
                "network": asdict(self.simulation.config), "radio": asdict(self.simulation.radio_config),
                "infrastructure_power": (asdict(self.simulation.infrastructure_power.config)
                                          if self.simulation.infrastructure_power is not None else None)}

    def configure(self, body):
        self.simulation = HospitalSettings.from_mapping(body.model_dump()).simulation()
        self.overrides.clear()
        self.run_id = None
        self.next_summary_s = 0.
        self.topology_revision += 1

    def save_configuration(self):
        with self.db:
            self.db.execute("insert or replace into configuration(id, data) values (1, ?)",
                            (json.dumps(self.configuration()),))

    def start(self):
        if self.run_id is None:
            with self.db:
                cursor = self.db.execute("insert into experiments(started, config) values (?, ?)",
                                         (time.time(), json.dumps(self.configuration())))
            self.run_id = cursor.lastrowid
        self.running = True

    async def loop(self):
        while True:
            if self.running:
                try:
                    actions = {}
                    if self.model is not None:
                        import torch
                        from .learning import observe
                        with torch.no_grad():
                            actions = self.model.decision(observe(self.simulation, self.simulation.snapshot(),
                                                                  getattr(self.model, "geometry_prior_enabled", False)),
                                                          greedy=True)[0]
                    if self.geometry_control:
                        for wid, radio in self.simulation.radios.items():
                            actions[wid] = replace(actions.get(wid, WardAction()), code=radio.coverage_code())
                    actions.update(self.overrides)
                    result = self.simulation.step(actions=actions)
                    if result["time_s"] >= self.next_summary_s:
                        self.pending.append((self.run_id, result["time_s"], json.dumps(result["metrics"])))
                        self.next_summary_s = result["time_s"] + 1.
                        if len(self.pending) >= 16:
                            self.flush()
                except Exception as error:
                    self.running = False
                    self.error = str(error)
                self.revision += 1
            await asyncio.sleep(max(.15, self.simulation.config.interval_s))

    def flush(self):
        with self.db:
            self.db.executemany("insert into telemetry(experiment, sim_time, metrics) values (?, ?, ?)", self.pending)
        self.pending.clear()


def create_app(database=Path("runs/hospital.sqlite3"), initial_settings=None):
    service = Service(database, initial_settings)

    @asynccontextmanager
    async def lifespan(_):
        service.db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(service.db_path)) as db:
            service.db = db
            db.executescript("""
                create table if not exists experiments(id integer primary key, started real, config text);
                create table if not exists telemetry(experiment integer, sim_time real, metrics text);
                create table if not exists configuration(id integer primary key, data text);
            """)
            saved = db.execute("select data from configuration where id=1").fetchone()
            if saved and initial_settings is None:
                service.configure(Setup.model_validate_json(saved[0]))
            task = asyncio.create_task(service.loop())
            try:
                yield
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                service.flush()

    app = FastAPI(title="Hospital research simulator", lifespan=lifespan)
    extra_hosts = [item.strip() for item in os.getenv("HOSPITAL_ALLOWED_HOSTS", "").split(",") if item.strip()]
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", *extra_hosts])
    credentials = os.getenv("HOSPITAL_BASIC_AUTH", "")
    expected = "Basic " + base64.b64encode(credentials.encode()).decode()

    @app.middleware("http")
    async def authenticate(request: Request, call_next):
        supplied = request.headers.get("Authorization", "")
        if credentials and not compare_digest(supplied.encode(), expected.encode()):
            return JSONResponse({"detail": "Authentication required"}, 401,
                                headers={"WWW-Authenticate": 'Basic realm="Hospital research"'})
        origin = request.headers.get("Origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin:
            if origin not in {f"http://{request.url.netloc}", f"https://{request.url.netloc}"}:
                return JSONResponse({"detail": "Cross-origin control request rejected"}, 403)
        return await call_next(request)

    app.mount("/assets", StaticFiles(directory=WEB), name="assets")

    @app.get("/")
    async def index(request: Request):
        port = request.url.port
        return FileResponse(WEB / ("animation.html" if port == 8501 else "command.html"))

    @app.get("/api/state")
    async def state(view: str = "full"):
        if view not in {"full", "animation", "command"}:
            raise HTTPException(422, "Unknown state view")
        return service.payload(view=view)

    @app.get("/api/topology")
    async def topology(ward_id: int | None = None):
        try:
            return service.simulation.topology.export(ward_id)
        except KeyError as error:
            raise HTTPException(404, "Unknown ward") from error

    @app.get("/api/events")
    async def events(request: Request, view: str = "full"):
        async def feed():
            revision = -1
            topology_revision = -1
            next_heartbeat = time.monotonic() + 10.
            while not await request.is_disconnected():
                if revision != service.revision:
                    revision = service.revision
                    geometry_changed = topology_revision != service.topology_revision
                    topology_revision = service.topology_revision
                    payload = service.payload(include_topology=geometry_changed, view=view)
                    yield "data: " + json.dumps(payload, allow_nan=False, separators=(",", ":")) + "\n\n"
                if time.monotonic() >= next_heartbeat:
                    next_heartbeat = time.monotonic() + 10.
                    yield ": heartbeat\n\n"
                await asyncio.sleep(.25)
        return StreamingResponse(feed(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.post("/api/control/{command}")
    async def control(command: str):
        if command == "start":
            service.error = None
            service.start()
        elif command == "stop":
            service.running = False
            service.flush()
        elif command in {"suspend", "resume"}:
            service.simulation.transmissions_suspended = command == "suspend"
        elif command == "restart":
            service.flush()
            service.configure(Setup.model_validate(service.configuration()))
            service.save_configuration()
            service.running = False
            service.error = None
            service.start()
        else:
            raise HTTPException(404, "Unknown simulation command")
        service.revision += 1
        return service.payload()

    @app.put("/api/settings")
    async def settings(body: Setup):
        if service.running:
            raise HTTPException(409, "Stop the experiment before applying a new configuration")
        try:
            service.configure(body)
            service.save_configuration()
        except (TypeError, ValueError) as error:
            raise HTTPException(422, str(error)) from error
        service.revision += 1
        return service.payload()

    @app.post("/api/infrastructure")
    async def infrastructure(body: InfrastructureChange):
        try:
            result = service.simulation.change_topology(
                body.operation, ward_id=body.ward_id, bed_id=body.bed_id,
                manual_aps=body.manual_aps, config=ward_config(body.ward) if body.ward is not None else None)
        except (TypeError, KeyError, ValueError) as error:
            raise HTTPException(422, str(error)) from error
        service.revision += 1
        service.topology_revision += 1
        service.save_configuration()
        return {"id": result, "topology": service.simulation.topology.export()}

    @app.post("/api/priority")
    async def priority(body: PriorityChange):
        try:
            service.simulation.set_priority(body.patient_id, body.priority)
        except (KeyError, ValueError) as error:
            raise HTTPException(422, str(error)) from error
        service.revision += 1
        return {"ok": True}

    @app.post("/api/power/mains")
    async def mains(body: MainsChange):
        if service.simulation.infrastructure_power is None:
            raise HTTPException(409, "Infrastructure power model is not configured")
        service.simulation.set_mains_power(body.mains_on)
        service.revision += 1
        return service.payload()

    @app.post("/api/failure")
    async def failure(body: FailureChange):
        try:
            service.simulation.set_component_failure(body.component, body.failed,
                                                     body.ward_id, body.ap_id)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        service.revision += 1
        return service.payload()

    @app.put("/api/wards/{ward_id}/controls")
    async def ward_controls(ward_id: int, body: WardControls):
        radio = service.simulation.radios.get(ward_id)
        if radio is None:
            raise HTTPException(404, "Unknown ward")
        if (body.code is not None and not 0 <= body.code < len(radio.codebook)
                or not 0 <= body.charging_fraction <= 1 or not 0 <= body.rate_fraction <= 1
                or body.active_aps is not None and not set(body.active_aps) <= set(radio.ap_ids)):
            raise HTTPException(422, "Invalid ward control")
        service.overrides[ward_id] = WardAction(**body.model_dump())
        service.revision += 1
        return {"ok": True}

    @app.delete("/api/wards/{ward_id}/controls")
    async def clear_ward_controls(ward_id: int):
        service.overrides.pop(ward_id, None)
        service.revision += 1
        return {"ok": True}

    @app.get("/api/history")
    async def history():
        return [{"id": key, "started": started, "config": json.loads(config)}
                for key, started, config in service.db.execute(
                    "select id, started, config from experiments order by id desc limit 100")]

    @app.get("/api/export.csv")
    async def export():
        rows = service.simulation.snapshot()["patients"]
        stream = io.StringIO()
        if rows:
            names = list(dict.fromkeys(key for row in rows for key in row))
            writer = csv.DictWriter(stream, fieldnames=names)
            writer.writeheader()
            writer.writerows(rows)
        return StreamingResponse(iter((stream.getvalue(),)), media_type="text/csv",
                                 headers={"Content-Disposition": "attachment; filename=hospital-patients.csv"})

    @app.get("/api/training")
    async def training():
        path = Path("runs/hospital/metrics.jsonl")
        if not path.is_file():
            return {"latest": None}
        from collections import deque
        try:
            with path.open() as stream:
                lines = deque(stream, maxlen=150)
            history = [json.loads(line) for line in lines if line.endswith("\n")]
            latest = history[-1] if history else None
        except (OSError, ValueError):
            latest, history = None, []
        return {"latest": latest, "history": history}

    @app.post("/api/inference/{mode}")
    async def inference(mode: str):
        if mode in {"heuristic", "geometry"}:
            service.model = None
        elif mode in {"mahdrl", "mahdrl_geometry"}:
            # Explicit override lets the site run the selected/validated model
            # while keeping the existing demonstration checkpoint as default.
            path = Path(os.environ.get("HOSPITAL_MAHDRL_CHECKPOINT", "runs/hospital/latest.pt"))
            if not path.is_file():
                raise HTTPException(404, "No local training checkpoint")
            service.model = load_policy_checkpoint(path)
        else:
            raise HTTPException(404, "Unknown inference mode")
        service.geometry_control = mode in {"geometry", "mahdrl_geometry"}
        service.controller = {"heuristic": "AoI heuristic", "geometry": "Geometry RIS + AoI heuristic",
                              "mahdrl": "MAHDRL checkpoint", "mahdrl_geometry": "MAHDRL checkpoint + geometry RIS"}[mode]
        service.revision += 1
        return {"mode": mode}

    return app


def main():
    import socket

    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, default=Path("runs/hospital.sqlite3"))
    parser.add_argument("--config", type=Path)
    args = parser.parse_args()
    # The local demonstration uses the held-out 512-element balanced
    # association configuration. Historical benchmark scripts continue to
    # load their explicit configs and retain their original timing semantics.
    default_config = Path("configs/hospital_v2_selected.json")
    setup_path = args.config or (default_config if default_config.is_file() else None)
    setup = HospitalSettings.load(setup_path) if setup_path else None
    sockets = []
    try:
        for port in (8501, 8502):
            listener = socket.socket()
            sockets.append(listener)
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind(("127.0.0.1", port))
            listener.listen(128)
        server = uvicorn.Server(uvicorn.Config(create_app(args.database, setup)))
        server.run(sockets=sockets)
    finally:
        for listener in sockets:
            listener.close()


if __name__ == "__main__":
    main()
