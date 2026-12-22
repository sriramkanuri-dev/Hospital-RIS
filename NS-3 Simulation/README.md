# Hospital RIS–MAHDRL Integrated ns-3 Simulation

This folder provides Python mathematical simulation, offline ns-3.44 packet simulation, recorded-event replay, and persistent ns-3 controller-in-the-loop modes for the selected 110-bed hospital model. Offline ns-3 uses geometry/RIS-derived link inputs; persistent mode accepts synchronized controller actions at control barriers without rebuilding each channel-group Wi-Fi process. The shared backend supports Python telemetry and live or recorded ns-3 event display on both existing sites.

## Topology and provenance

Selected configuration: `config/hospital_v2_selected.json`, copied from `configs/hospital_v2_selected.json`. It describes 11 wards (10 general and one ICU), 110 patient beds, 23 data APs, one shared passive 512-element RIS and one dedicated RF charger per ward, and one sensor, rectenna and battery per bed. The RIS reflects; it is not an IP router, amplifier, AP, or active transmitter. APs carry patient data; chargers transmit energy only.

All W-scale RF propagation, received SINR and energy ledger values are mathematical model outputs. ns-3 outputs packet-event, MAC, delay and goodput metrics. Rectenna calibration originates from the project's ngspice circuit simulation. No physical hardware measurements are claimed. The paired energy run is Python-side and not fed back into ns-3.

## Quick start (Omarchy/Arch, tested here)

From any directory (quotes matter because the path contains a space):

```bash
cd "$HOME/Documents/CNNP/PROJECT"
"NS-3 Simulation/scripts/build_ns3.sh"
"NS-3 Simulation/scripts/test.sh"
"NS-3 Simulation/scripts/run.sh" --mode python --controller fair --seed 1603 --duration 8 --output "NS-3 Simulation/results/python.json"
"NS-3 Simulation/scripts/run.sh" --mode ns3 --seed 1603 --duration 8 --interval .25 --channels 3 --propagation reflected --output "NS-3 Simulation/results/ns3.json"
"NS-3 Simulation/scripts/run.sh" --mode replay --seed 1603 --duration 8 --drain-s .25 --event-time-offset-s 1 --events "NS-3 Simulation/results/packet-events/selected-config-reflected-code-1-seed1603-channel0.csv" "NS-3 Simulation/results/packet-events/selected-config-reflected-code-1-seed1603-channel1.csv" "NS-3 Simulation/results/packet-events/selected-config-reflected-code-1-seed1603-channel2.csv" --output "NS-3 Simulation/results/replay.json"
"NS-3 Simulation/scripts/plot_results.py" "NS-3 Simulation/results/python-matched-seed1603.json" "NS-3 Simulation/results/ns3-reflected-seed1603.json" "NS-3 Simulation/results/ns3-event-replay-summary.json"
```

Outputs and 300-DPI PNG graphs remain inside this folder. New runs never overwrite recorded evidence: Python mode writes its event trace beside `--output` (`<output stem>-events.jsonl`), ns-3 mode writes packet events to `<output stem>-packet-events/` (override with `--event-dir`), and closed-loop events go to `closed-loop-events/<output stem>/` beside `--output`. See the Word user guide for full setup, flags, results, limitations and other platforms.

## Websites

Start ordinary shared live simulation sites:

```bash
"NS-3 Simulation/scripts/start_websites.sh"
```

Floor simulation: http://localhost:8501 ; command centre: http://localhost:8502. To overlay actual previously recorded ns-3 reception events, set `NS3_EVENT_DIR` to the packet-events folder before startup. The replay display is read-only evidence; UI controls operate the shared live Python simulator and do not alter saved packet records.

Stop both managed services with `"NS-3 Simulation/scripts/stop_websites.sh"`.

## Evidence snapshot

The included short matched run used seed 1603, 110 stations, 23 APs, reflected-only propagation, three channel groups, 1024-bit packets and 0.25 s fixed generation over 8 s. ns-3 generated 3,520 and received 3,518 packets (99.9432% PDR), 436,658 bit/s goodput, 0.686 ms mean packet delay and 519 failed MAC attempts. Packet event replay over 8.25 s reproduces 128.486 ms mean server AoI. The matched Python fixed-cadence model has 99.8011% PDR and 251.031 ms weighted AoI. This is one short seed and not evidence of general target achievement. The RF paired Python ledger is negative (−0.5135 J over 8 s). See `results/` and guide for interpretation.

## Platform status

Executed and tested on Omarchy Linux/Arch with the repository Python 3.11 environment and pip ns-3 3.44 distribution. Ubuntu/Debian and Arch installer scripts are provided; the former was not tested in this run. Windows 10/11 uses WSL2 and Linux scripts inside WSL; macOS instructions are in the guide but ns-3 C++ linkage has not been tested on Intel or Apple Silicon. Do not infer portability from documentation alone.

## Epoch-synchronous closed-loop controller

`closed_loop.py` lets actual packet events from each ns-3 epoch inform the next epoch's controller action. It supports `heuristic`, `fixed`, and `mahdrl` (requires `--checkpoint`). Actions can control ward-specific RIS code, AP association rule, sampling interval and charger duty. At each epoch boundary it can reload topology configuration; dynamic mode preserves battery state for stable patient IDs. MAC queues and association state reset because ns-3 is rebuilt for the next epoch. This is barrier-synchronized, not per-packet controller feedback.

```bash
"NS-3 Simulation/scripts/run_closed_loop.sh" --controller heuristic --seed 2701 --epochs 3 --epoch-s 2 --interval .25 --output "NS-3 Simulation/results/my-closed-loop.json"
"NS-3 Simulation/scripts/run_closed_loop.sh" --controller mahdrl --checkpoint outputs/guided-experiments-500/curriculum/best.pt --seed 2801 --epochs 3 --epoch-s 2 --output "NS-3 Simulation/results/my-mahdrl-closed-loop.json"
# Ctrl+C stops a foreground closed-loop run.
"NS-3 Simulation/scripts/run_closed_loop_seeds.sh"
```

Dynamic configuration replacement can be exercised at epoch boundaries with `--config-sequence config-a.json config-b.json`. Use `mode: dynamic`; a static configuration rejects patient-topology changes. [`results/dynamic-topology-smoke.json`](results/dynamic-topology-smoke.json) records an executed small expansion example.

For live site telemetry, start the closed-loop run with a live JSON path, then run the site service using that file:

```bash
"NS-3 Simulation/scripts/run_closed_loop.sh" --controller heuristic --seed 2701 --epochs 3 --epoch-s 2 --live-telemetry "$PWD/NS-3 Simulation/results/closed-loop/live.json" --output "$PWD/NS-3 Simulation/results/closed-loop/live-run.json"
NS3_LIVE_TELEMETRY="$PWD/NS-3 Simulation/results/closed-loop/live.json" "NS-3 Simulation/scripts/start_websites.sh"
"NS-3 Simulation/scripts/website_smoke.sh"
"NS-3 Simulation/scripts/stop_websites.sh"
```

The live JSON is atomically updated each epoch and contains actual packet counts/events, replay-integrated AoI, aggregate ns-3 monitor SINR and a separate modeled RF/battery ledger. Website controls still affect the independent shared Python simulator, not the closed-loop process.

## Current closed-loop evidence

The fresh three-seed heuristic campaign is in `results/closed-loop-v4/`; the trajectory graphs are `graphs/closed-loop-pdr.png`, `graphs/closed-loop-aoi.png` and `graphs/closed-loop-battery.png`. Seeds 2701–2703 ran three 2-second epochs each. Final cumulative PDR values were 99.1667%, 98.8664% and 98.5622%; the corresponding weighted AoI values were 126.73, 137.44 and 163.13 ms. The sensor net energy balance stayed negative. These short runs demonstrate the feedback path; they do not establish performance targets or controller superiority. Older closed-loop smoke runs are retained but superseded when trace directories were isolated.

## Smoke, regression and performance test (12 December 2026)

`SMOKE_TEST_PERFORMANCE_REPORT.docx` reports the independent end-to-end test of every mode, controller, startup script and website, the ten corrected defects, the epoch-reset, SINR and energy investigations, and CPU, memory and speed measurements. Evidence and reproduction tools are in `results/smoke-tests/`. The recorded priority-weighted replay AoI in `results/ns3-event-replay-summary.json` (128.239 ms) used the seed-2303 priority cohort; with the seed-1603 cohort it is 128.123 ms. The file is kept unchanged as history.

## Persistent ns-3 feedback experiment (new)

`src/hospital_ns3/continuous_runner.py` keeps an ns-3 process alive during scheduled feedback ticks. The local socket barrier pauses simulated time while Python selects the next action, so Wi-Fi MAC queues and association state are preserved inside each channel-group process. It can apply per-ward shared RIS code and sampling-interval decisions, and global sensor transmit-power changes. It also streams bounded actual packet events and per-patient data-frame SINR telemetry. Target-AP roaming was subsequently implemented and verified in controlled cases; full-scale roaming validation remains pending. Reused channel groups currently run one after another and are not cross-interfering or concurrent.

Run a three-seed persistent fixed controller, preserving every run in its own file:

```bash
"NS-3 Simulation/scripts/build_ns3.sh"
for seed in 8811 8812 8813; do
  PYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python -m hospital_ns3.continuous_runner \
    --controller fixed --tx-power-dbm 16 --seed "$seed" --duration 8 --interval .26 \
    --control-interval 1 --channels 3 \
    --output "NS-3 Simulation/results/continuous-improvements/validated-v2/fixed16dbm-i260ms-seed${seed}.json"
done
.venv/bin/python "NS-3 Simulation/scripts/analyze_continuous_results.py"
```

Use `--controller heuristic` for the demand backoff controller, or `--controller mahdrl --checkpoint outputs/guided-experiments-500/curriculum/best.pt` for greedy learned inference. MAHDRL applies RIS and sampling actions; its energy summary is not phase-segmented when RIS code changes, and it is not currently a valid dynamic-RIS energy comparison. See `docs/ARCHITECTURE.md`, `docs/RESULTS_AND_LIMITATIONS.md` and `results/continuous-improvements/validated-v2/` for measured results, packet-level files, and the exact energy-projection boundary.

## Persistent ns-3 controller-in-the-loop mode

The `continuous_runner` mode is a fourth option alongside Python, offline ns-3 and event replay. Within each sequential channel group, one C++ ns-3 process persists through its control barriers. Packet generation, MAC queues/backoff and AP association are retained across those barriers. The local socket barrier pauses simulated time while the Python controller processes the bounded event batch and responds. Multiple channel groups are still separate sequential network instances; cross-group simultaneous interference is not modeled.

Control decisions currently change per-ward sampling intervals, one shared RIS code per ward, and global sensor transmit power. Live AP reassociation and charger-power control are not applied to ns-3. Patient-specific SINR is measured from sensor-originated data frames received by that patient’s associated AP. Packet/MAC telemetry is actual ns-3 output; RF harvesting, rectenna conversion and battery state remain a separately labeled model ledger.

Reproduce the three-seed benchmark and report generation:

```bash
"NS-3 Simulation/scripts/build_ns3.sh"
for seed in 8811 8812 8813; do
  PYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python -m hospital_ns3.continuous_runner \
    --controller fixed --tx-power-dbm 17 --seed "$seed" --duration 8 \
    --interval .25 --control-interval .5 --channels 3 \
    --output "NS-3 Simulation/results/continuous-improvements/validated-v2/fixed17dbm-i250ms-seed${seed}.json"
done
PYTHONPATH="$PWD" .venv/bin/python "NS-3 Simulation/scripts/analyze_continuous_results.py"
```

The three-seed 17 dBm/250 ms result is 10,544/10,560 packets received (99.8485% pooled PDR; 95% Wilson interval 99.7540–99.9067%), 128.24 ms priority-weighted AoI, and 144.08 ms mean across-seed worst-patient average AoI. Maximum instantaneous age across these short runs was 815.70 ms. A separate 310 ms fixed-cadence case is used for battery sizing; it is a changed workload. Its 32 J six-hour survival result is a constant-rate roll-forward, not an executed six-hour packet test. Battery balance remains negative, so RF energy neutrality is not achieved. See [`docs/VALIDATION_REPORT.md`](docs/VALIDATION_REPORT.md) and the machine-readable `results/continuous-improvements/validated-v2/` records.

The isolated persistent website check is run with:

```bash
PYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python "NS-3 Simulation/scripts/run_persistent_website_smoke.py"
```

That earlier run tested API/control behavior and live ns-3 packet animation but lacked a browser engine. The later isolated Chromium run is now recorded in the training package evidence: both sites rendered and 9/9 browser checks passed. The complete project regression run completed with 209 passing tests and 14 Matplotlib/PyParsing deprecation warnings. Only Omarchy/Arch was executed; other OS instructions remain untested.

## Hospital-wide persistent runner (Claude final smoke test, 12 December 2026)

`hospital_ns3.persistent_hospital` runs every channel group as a long-lived ns-3 process, concurrently, and stops all groups at the same simulated controller tick, so a controller observes the whole hospital at one instant. MAC, association, ARP and queue state are never rebuilt during a run. At each tick it advances a per-patient battery ledger with the simulator's cost terms (radio energy from ns-3 per-attempt counters at the transmit power actually used), enforces energy causality by gating sensors before they could overdraw, and applies per-patient transmit power control.

```bash
PYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python -m hospital_ns3.persistent_hospital \
  --controller fixed|heuristic|mahdrl [--checkpoint outputs/guided-experiments-500/curriculum/best.pt] \
  --seed 9101 --duration 3600 --control-interval 10 --charger off \
  --output "NS-3 Simulation/results/<new folder>/run.json"
```

Options: `--tpc config|on|off`, `--tpc-rule receiver-aware|python-sinr-only` (the simulator rule alone ignores ns-3's -82 dBm preamble-detection floor and silences weak links), `--watchdog-ticks N` (re-associate a sensor that generates but delivers nothing for N ticks; off by default), `--initial-battery-j`, `--event-trace` (full packet CSV files), `--live-telemetry` (website overlay). `closed_loop.py` keeps the historical epoch clock by default; `--epoch-clock drain-inclusive` is opt-in. `continuous_runner.py` (Nemotron) is kept to reproduce its recorded results; its MAHDRL observation mapping is not valid (defect D14), use `persistent_hospital` instead.

Results, defects and limitations: `CLAUDE_FINAL_SMOKE_TEST_REPORT.docx` and `results/claude-final-smoke-tests/` (see `FILE_INDEX.md`). Headless Chrome is installed on this machine and was used for the browser tests.

## Target-AP roaming correction — 2026-12-12

The prior statement that AP roaming was not implemented is historical and superseded. `src/cpp/hospital-ns3.cc` now supports genuine target-constrained ns-3.44 association with a common hospital ESS and bridged subnet. It preserves station IP/socket/application state, applies one shared ward RIS phase before evaluating reachability, and reports actual association traces separately from requests. Five two-bed reflected-only seeds completed repeated roaming; post-roam packets reached the server with no ARP/IP drops. A 10-bed ICU failover scenario confirmed all affected stations on surviving APs. This is scenario-scale evidence, not 110-bed reliability qualification. Data and runner are under `results/target-ap-roaming/`.

## Persistent ns-3 packet cap action — 2026-12-20

`WardAction.max_packets` is mapped by `continuous_runner.py` to stable patient IDs, translated by `ns3_adapter.py` to station-local controls, and enforced in C++ above UDP socket admission. The cap is a count of new application packets per patient per controller interval; `0` is uncapped. Generated packets and timestamps remain in offered-load counters and packet traces; cap drops have separate events/counters. Already admitted frames continue through ordinary ns-3 MAC retry handling.

The deterministic paired test and a seed-48201 one-ward/two-patient run confirmed 42 generated packets and identical generation traces in both cases. Uncapped admitted 42/42; cap 1 admitted 18/42 and explicitly counted 24 cap drops. This validates action execution, not a PDR objective. Evidence is in `results/action-parity/packet-cap-20261220T014913Z/` and the supervisor handoff `outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/ns3-packet-caps-correction-20261220T020800Z/`.

Reproduce:

```bash
bash "NS-3 Simulation/scripts/build_ns3.sh"
PYTHONPATH="NS-3 Simulation/src" .venv/bin/python -m pytest -q \
  "NS-3 Simulation/tests/test_packet_cap_action.py" \
  "NS-3 Simulation/tests/test_adaptive_event_parity.py" \
  "NS-3 Simulation/tests/test_integrated.py"
PYTHONPATH="NS-3 Simulation/src" .venv/bin/python \
  "NS-3 Simulation/scripts/run_packet_cap_diagnostic.py"
```
