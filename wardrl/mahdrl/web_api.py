"""Canonical MAHDRL local web dashboard and live simulation API.

Backed exclusively by the unified `wardrl.mahdrl` package, the canonical
configuration (`configs/mahdrl/hospital.json`), frozen checkpoints, and
frozen validation evidence (`outputs/mahdrl-final-gap0093-20261225/`).

Leaves historical website files (`wardrl/hospital/api.py`, `wardrl/hospital/web/`,
and `NS-3 Simulation/web/`) untouched.
"""
from __future__ import annotations

import asyncio
import json
import threading
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import (
    CANONICAL_CONFIG as CANONICAL_CONFIG_PATH,
    CONTROLLERS as ALL_CONTROLLERS,
    EXPECTED_TOPOLOGY,
    SCENARIOS,
    TITLE as PROJECT_TITLE,
    HospitalEnv,
    load_controller,
)

ROOT = Path(__file__).resolve().parents[2]
WEB_DIR = Path(__file__).resolve().parent / "web"
FINAL_VALIDATION_JSON = ROOT / "outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json"
DIAGNOSIS_JSON = ROOT / "outputs/mahdrl-final-precision-20261225/DIAGNOSIS_100601.json"


class SwitchRequest(BaseModel):
    controller: str = "mahdrl-ddm"
    scenario: str = "combined_worst_case"
    seed: int = 100801
    train_seed: int = 0
    duration_s: float = 30.0


class LiveSession:
    """Thread-safe live episode runner stepping the canonical HospitalEnv."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.controller_name = "mahdrl-ddm"
        self.scenario = "combined_worst_case"
        self.seed = 100801
        self.train_seed = 0
        self.duration_s = 30.0
        self.env = HospitalEnv(scenario=self.scenario, episode_duration_s=self.duration_s)
        self.agent = load_controller(self.controller_name, self.train_seed, self.env.agent_obs_dim, self.env.n_agents)
        self.obs, info = self.env.reset(seed=self.seed)
        if hasattr(self.agent, "prev_duty"):
            self.agent.prev_duty[:] = 0.85
        self.mask = info["action_mask"]
        self.step_index = 0
        self.total_return = 0.0
        self.done = False
        self.last_reward = 0.0
        self.running = False
        self.history: list[dict[str, float]] = []

    def reset(self, req: SwitchRequest | None = None) -> dict[str, Any]:
        with self._lock:
            if req is not None:
                if req.controller not in ALL_CONTROLLERS:
                    raise ValueError(f"Unknown controller: {req.controller}")
                if req.scenario not in SCENARIOS:
                    raise ValueError(f"Unknown scenario: {req.scenario}")
                self.controller_name = req.controller
                self.scenario = req.scenario
                self.seed = int(req.seed)
                self.train_seed = int(req.train_seed)
                self.duration_s = float(max(5.0, min(300.0, req.duration_s)))
            self.env = HospitalEnv(scenario=self.scenario, episode_duration_s=self.duration_s)
            self.agent = load_controller(self.controller_name, self.train_seed, self.env.agent_obs_dim, self.env.n_agents)
            self.obs, info = self.env.reset(seed=self.seed)
            if hasattr(self.agent, "prev_duty"):
                self.agent.prev_duty[:] = 0.85
            self.mask = info["action_mask"]
            self.step_index = 0
            self.total_return = 0.0
            self.done = False
            self.last_reward = 0.0
            self.history = []
            return self._state_unlocked()

    def step(self) -> dict[str, Any]:
        with self._lock:
            if self.done:
                return self._state_unlocked()
            d, c = self.agent.act(self.obs, self.mask, greedy=True)
            self.obs, r, term, trunc, info = self.env.step(d, c)
            self.mask = info["action_mask"]
            self.last_reward = float(r)
            self.total_return += float(r)
            self.step_index += 1
            self.done = bool(term or trunc)
            icu_sl = slice(self.env.icu_ward * self.env.beds, (self.env.icu_ward + 1) * self.env.beds)
            max_icu_aoi_ms = float(np.max(self.env.last_aoi_s[icu_sl]) * 1000.0)
            net_j = (self.env.ledger.stored_j + self.env.ledger.overflow_discarded_j) - self.env.ledger.total_demand_j()
            self.history.append({
                "t_s": round(self.step_index * self.env.dt_s, 3),
                "reward": round(float(r), 4),
                "max_icu_aoi_ms": round(max_icu_aoi_ms, 1),
                "neutral": int(np.sum(net_j >= 0.0)),
                "mean_duty": round(float(np.mean(c[:, 0])), 4),
            })
            if len(self.history) > 200:
                self.history = self.history[-200:]
            return self._state_unlocked()

    def topology(self) -> dict[str, Any]:
        with self._lock:
            ch = self.env.channel
            wards = []
            gw_pri = np.asarray(ch.gw_primary, dtype=float).reshape(-1)
            gw_bak = np.asarray(ch.gw_backup, dtype=float).reshape(-1)
            chg_arr = np.asarray(ch.charger_pos, dtype=float)
            if chg_arr.ndim == 1:
                chg_arr = chg_arr.reshape(1, -1)
            for w in range(self.env.n_agents):
                is_icu = w == self.env.icu_ward
                gws = [
                    {"id": f"W{w+1:02d}_GW_PRI", "role": "primary", "pos": [round(float(x), 3) for x in gw_pri[:3]]},
                    {"id": f"W{w+1:02d}_GW_BAK", "role": "backup", "pos": [round(float(x), 3) for x in gw_bak[:3]]},
                ]
                if is_icu and hasattr(ch, "gw_icu_aux") and ch.gw_icu_aux is not None:
                    aux = np.asarray(ch.gw_icu_aux, dtype=float).reshape(-1)
                    gws.append({"id": f"W{w+1:02d}_GW_AUX", "role": "icu_aux", "pos": [round(float(x), 3) for x in aux[:3]]})
                chargers = [
                    {"id": f"W{w+1:02d}_CHG_{i+1}", "pos": [round(float(x), 3) for x in pos[:3]]}
                    for i, pos in enumerate(chg_arr)
                ]
                wards.append({
                    "ward_id": w,
                    "label": f"W{w+1:02d}" + (" (ICU)" if is_icu else ""),
                    "is_icu": is_icu,
                    "origin": [0.0, 0.0],
                    "size_m": [12.0, 6.0, 3.0],
                    "gateways": gws,
                    "chargers": chargers,
                    "ris_panels": [
                        {"id": f"RIS_{i+1}", "elements": int(ch.n_elem), "pos": [round(float(x), 3) for x in pos[:3]]}
                        for i, pos in enumerate(ch.ris_centers)
                    ] if is_icu else [],
                })
            return {
                "title": PROJECT_TITLE,
                "config_path": str(CANONICAL_CONFIG_PATH.relative_to(ROOT)),
                "expected": EXPECTED_TOPOLOGY,
                "wards": wards,
                "controllers": list(ALL_CONTROLLERS),
                "scenarios": list(SCENARIOS),
            }

    def _state_unlocked(self) -> dict[str, Any]:
        net_j = (self.env.ledger.stored_j + self.env.ledger.overflow_discarded_j) - self.env.ledger.total_demand_j()
        cap_j = float(self.env.ledger.capacity_j)
        patients = []
        pos_all = self.env.channel.bed_pos
        for p in range(self.env.n_patients):
            w = p // self.env.beds
            is_icu = w == self.env.icu_ward
            px, py, pz = pos_all[w, p % self.env.beds] if pos_all.ndim == 3 else pos_all[p]
            patients.append({
                "id": f"P{p+1:03d}",
                "ward": w,
                "is_icu": is_icu,
                "pos": [round(float(px), 2), round(float(py), 2)],
                "aoi_ms": round(float(self.env.last_aoi_s[p]) * 1000.0, 1),
                "batt_pct": round(float(np.clip(self.env.ledger.battery_j[p] / max(cap_j, 1e-9) * 100.0, 0.0, 100.0)), 2),
                "net_uw": round(float(net_j[p] / max(self.step_index * self.env.dt_s, self.env.dt_s)) * 1e6, 2),
                "neutral": bool(net_j[p] >= 0.0),
            })
        wards_state = [
            {
                "ward": w,
                "ris_code": int(self.env.last_ris_codes[w]),
                "gw_mode": int(self.env.last_gw_modes[w]),
                "duty": round(float(self.env.last_duty[w]), 3) if hasattr(self.env, "last_duty") else 0.9,
                "tx_dbm": round(float(np.mean(self.env.last_tx_dbm[w * self.env.beds:(w + 1) * self.env.beds])), 2)
                if self.env.last_tx_dbm[w * self.env.beds:(w + 1) * self.env.beds].size > 0 else 0.0,
            }
            for w in range(self.env.n_agents)
        ]
        summary = self.env.episode_summary() if self.step_index > 0 else {}
        return {
            "controller": self.controller_name,
            "scenario": self.scenario,
            "seed": self.seed,
            "train_seed": self.train_seed,
            "duration_s": self.duration_s,
            "step": self.step_index,
            "t_s": round(self.step_index * self.env.dt_s, 3),
            "done": self.done,
            "running": self.running,
            "last_reward": round(self.last_reward, 4),
            "total_return": round(self.total_return, 4),
            "neutral_count": int(np.sum(net_j >= 0.0)),
            "icu_violations": int(summary.get("icu_violations", 0)),
            "icu_pdr": round(float(summary.get("icu_pdr", 1.0)), 6),
            "gw_handovers": int(summary.get("total_gw_handovers", 0)),
            "ris_switches": int(summary.get("total_ris_switches", 0)),
            "patients": patients,
            "wards": wards_state,
            "history": self.history[-60:],
        }

    def state(self) -> dict[str, Any]:
        with self._lock:
            return self._state_unlocked()


def create_app() -> FastAPI:
    app = FastAPI(title="MAHDRL Unified Local Dashboard")
    session = LiveSession()

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {
            "status": "OK",
            "project": "MAHDRL",
            "backend": "wardrl.mahdrl",
            "config": str(CANONICAL_CONFIG_PATH.relative_to(ROOT)),
            "final_results_present": FINAL_VALIDATION_JSON.exists(),
            "hardware_status": "NOT VERIFIED",
        }

    @app.get("/api/provenance")
    def provenance() -> dict[str, Any]:
        return {
            "modeled_signal": "SIMULATED (2.4 GHz dual-RIS physics, unit_modulus_error=0.0)",
            "circuit_energy": "SIMULATED (independent energy ledger, residual <= 2.22e-12 J)",
            "packet_simulation": "SIMULATED (exact 5.0 Hz ICU / 1.0 Hz normal BLE 5.3)",
            "firmware_emulation": "EMULATED (Zephyr v4.5.1 + Renode v1.17.1)",
            "physical_hardware": "NOT VERIFIED (NO_USB_SERIAL)",
            "bluetooth_sig": "NOT VERIFIED",
            "limitations": [
                "Strict 30 s combined_worst_case energy neutrality is unmet (108.42/110, min 106; physical lower bound 108.83/110 at duty=0.90, TX=-8.0 dBm on 100601-100630).",
                "Sustained 300 s energy neutrality reaches 110.00/110 (min 110, 0/9,900 negative).",
                "Physical bench hardware and Bluetooth SIG qualification remain NOT VERIFIED.",
            ],
        }

    @app.get("/api/topology")
    def topology() -> dict[str, Any]:
        return session.topology()

    @app.get("/api/state")
    def state() -> dict[str, Any]:
        return session.state()

    @app.post("/api/step")
    def step() -> dict[str, Any]:
        return session.step()

    @app.post("/api/reset")
    def reset(req: SwitchRequest | None = None) -> dict[str, Any]:
        try:
            return session.reset(req)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/control/{command}")
    def control(command: str) -> dict[str, Any]:
        if command == "play":
            session.running = True
        elif command == "pause":
            session.running = False
        elif command == "step":
            return session.step()
        elif command == "reset":
            return session.reset()
        else:
            raise HTTPException(status_code=400, detail=f"Unknown command: {command}")
        return session.state()

    @app.get("/api/results")
    def results() -> JSONResponse:
        if not FINAL_VALIDATION_JSON.exists():
            raise HTTPException(status_code=404, detail="Final validation JSON not found")
        payload = json.loads(FINAL_VALIDATION_JSON.read_text(encoding="utf-8"))
        if DIAGNOSIS_JSON.exists():
            diag = json.loads(DIAGNOSIS_JSON.read_text(encoding="utf-8"))
            payload["phys_bound_30s"] = diag.get("phys_bound_30s_duty090_tx_m8")
        return JSONResponse(payload)

    @app.get("/api/events")
    async def events(request: Request) -> StreamingResponse:
        async def stream():
            while True:
                if await request.is_disconnected():
                    break
                if session.running and not session.done:
                    data = session.step()
                else:
                    data = session.state()
                yield f"data: {json.dumps(data)}\n\n"
                await asyncio.sleep(0.25)

        return StreamingResponse(stream(), media_type="text/event-stream")

    if WEB_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(str(WEB_DIR / "index.html"))

    return app


app = create_app()
