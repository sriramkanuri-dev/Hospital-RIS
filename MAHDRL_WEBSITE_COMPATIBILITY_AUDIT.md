# MAHDRL Website Compatibility Audit

Read-only audit. No website file was changed during consolidation.

## What exists

| Item | Location | Served by | Port |
|---|---|---|---|
| Floor-plan animation | `wardrl/hospital/web/animation.html`, `animation.js` | `wardrl/hospital/api.py` (FastAPI, started by `scripts/start-websites.sh`) | 8501 |
| Command centre | `wardrl/hospital/web/command.html`, `command.js`, `style.css` | same | 8502 |
| ns-3 replay variant | `NS-3 Simulation/web/` (same five files; `animation.js` and `command.js` differ) | `NS-3 Simulation/src/hospital_ns3/website_replay.py` | - |
| Live check | `scripts/verify_live_websites.py` | - | 8501, 8502 |

The two `web/` folders have diverged. The ns-3 copy adds packet-replay provenance
labels (ns-3 PDR, goodput, MAC failures, "Python modeled" vs "ns-3 measured" SINR).

## What the website runs today

The server does not use the final MAHDRL system. It runs the internal stage A/B
hospital simulator:

| Dependency | Used for |
|---|---|
| `wardrl/hospital/sim.py` (`WardAction`, Wi-Fi radio model), `settings.py`, `topology.py`, `radio.py`, `calibrate.py` | live simulation state |
| `wardrl.channel`, `wardrl.rectenna` (stage 0 modules) | link and rectenna maths |
| `configs/hospital_v2_selected.json` (default when present) | site configuration |
| `wardrl/hospital/learning.HierarchicalPolicy` via `load_policy_checkpoint` | "Load local MAHDRL checkpoint" button: the hierarchical PPO policy |
| `runs/hospital/latest.pt` or `$HOSPITAL_MAHDRL_CHECKPOINT` | PPO checkpoint for that button |
| `runs/hospital/metrics.jsonl` | training curves page |
| `runs/hospital.sqlite3` | history and CSV export |

API routes used by the pages: `/api/state`, `/api/topology`, `/api/events` (server-sent
events), `/api/control/{command}`, `/api/infrastructure`, `/api/priority`,
`/api/power/mains`, `/api/failure`, `/api/history`, `/api/export.csv`,
`/api/training`, `/api/inference/{mode}`.

## Gaps against the unified system

| Area | Website now | Final MAHDRL | Needed change |
|---|---|---|---|
| Radio | Wi-Fi access points ("AP" labels, AP failure control) | BLE 5.3 gateways | rename and remodel APs as gateways |
| Gateways | per-ward AP list from the stage A topology | 23 gateways: 2 per normal ward, 3 in the ICU | serve `channel.gw_primary`, `gw_backup`, `gw_icu_aux` |
| RIS | one RIS per ward (`ward.ris`; optional `ris_panels`) | 2 x 512-element panels in the ICU only | draw the two ICU panels, none elsewhere |
| Chargers | one `ward.charger` | 5 chargers per ward at x = 1.8, 3.9, 6.0, 8.1, 10.2 m, y = 3.0 m, z = 1.75 m | draw `channel.charger_pos` per ward |
| Traffic | stage A slot model | exact 5 Hz ICU, 1 Hz normal, 0.25 s steps | show the final rates |
| Controller | PPO checkpoint or AoI heuristic | 9 controllers, frozen checkpoints in `outputs/mahdrl-5hz-final-20261225/trained/` | add a mode that steps `wardrl.mahdrl.HospitalEnv` with `wardrl.mahdrl.load_controller` |
| State fields | AoI, queue, AP, battery %, allocated kbps | `HospitalEnv` exposes `last_aoi_s`, `ble.peak_aoi_s`, `ledger.battery_j`, `last_ris_codes`, `last_gw_modes`, `last_duty`, `last_tx_dbm`, `episode_summary()` | map these to `/api/state` |
| Results pages | stage A and B runs | `outputs/mahdrl-final-gap0093-20261225/FINAL_VALIDATION_100801.json` | read the final JSON (or `scripts/mahdrl compare --input ...`) |
| Provenance | partly labelled in the ns-3 copy only | simulation only; hardware NOT VERIFIED | add a simulation / emulation / hardware badge |

## Integration approach (proposed, not started)

1. Keep `wardrl/hospital/api.py` and both `web/` folders as the historical site.
2. Add a separate FastAPI app (for example `wardrl/mahdrl/web_api.py`) that steps
   `HospitalEnv` with a chosen frozen controller and serves the same route names, so
   the existing pages can be pointed at it with small changes.
3. Merge the provenance labels from `NS-3 Simulation/web/` into the active copy.
4. Read only from frozen evidence and checkpoints; write site state to `runs/`.

Awaiting approval before any website change.
