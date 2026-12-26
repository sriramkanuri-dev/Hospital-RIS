# Integrated ns-3 simulation file index

All paths below are relative to this folder unless marked absolute. Results are research artifacts; only the Omarchy/Arch environment has been executed in this delivery.

## Entry points

| Path | Purpose |
|---|---|
| `README.md` | Quick start, architecture scope and evidence summary |
| `NS3_Simulation_Complete_User_Guide.docx` | Editable complete user guide |
| `SMOKE_TEST_PERFORMANCE_REPORT.docx` | Smoke, regression and performance test report (12 December 2026): results, defects, corrections, measurements, limitations |
| `scripts/run.sh` | Select Python, ns-3 or event-replay mode |
| `scripts/run_closed_loop.sh` | Run epoch-synchronous ns-3 plus heuristic/fixed/MAHDRL feedback |
| `scripts/run_closed_loop_seeds.sh` | Reproduce three held-out short controller seeds and closed-loop PNGs |
| `scripts/plot_closed_loop.py` | Create epoch curves from closed-loop JSON |
| `scripts/plot_closed_loop.py` | Plot actual closed-loop trajectory JSON at 300 DPI |
| `scripts/build_ns3.sh` | Compile local C++ validator against ns-3.44 |
| `scripts/start_websites.sh` / `scripts/stop_websites.sh` | Start and stop shared website backend |
| `scripts/test.sh` | Focused integration tests and PNG regeneration |
| `scripts/website_smoke.sh` | Isolated site/control smoke test |
| `scripts/run_matched_validation.sh` | Reproduce matched Python/ns-3 baseline run |
| `scripts/build_user_guide.py` | Build Word guide from current JSON and PNG evidence |
| `scripts/plot_results.py` | Generate 300-DPI PNG-only plots from JSON inputs |
| `scripts/run_packet_cap_diagnostic.py` | Matched persistent ns-3 cap-zero/cap-one run with raw traces, patient counters and JSON summary |
| `tests/test_packet_cap_action.py` | WardAction cap expansion, patient-to-station serialization, invalid cap checks and actual ns-3 transmission difference |
| `results/action-parity/packet-cap-20261220T014913Z/summary.json` | Measured seed-48201 cap comparison: 42 generated in both runs, 42 versus 18 socket submissions and 24 cap drops |
| `/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/ns3-packet-caps-correction-20261220T020800Z/` | Full task evidence, copied raw packet traces, build/test logs, source-change audit and protected hashes |

## Source and configuration

| Path | Purpose |
|---|---|
| `config/hospital_v2_selected.json` | Selected 11-ward / 110-bed configuration; byte-identical copy of project selected config |
| `src/cpp/hospital-ns3.cc` | Local copy of packet-level ns-3.44 C++ validation executable source |
| `src/hospital_ns3/runner.py` | Python/ns-3/replay mode orchestration |
| `src/hospital_ns3/closed_loop.py` | Epoch controller, packet-event integration, RF/battery accounting and topology barriers |
| `src/hospital_ns3/ns3_adapter.py` | Local topology-to-ns-3 adapter with RIS/AP/sampling controls |
| `src/hospital_ns3/verify_live_website.py` | Live telemetry website verification |
| `src/hospital_ns3/ns3_adapter.py` | Per-ward RIS, association and sampling config exported into ns-3 geometry |
| `src/hospital_ns3/closed_loop.py` | Packet-feedback barrier loop and one-count RF/battery ledger |
| `src/hospital_ns3/replay.py` | Packet trace parsing and age/PDR/delay/goodput calculation |
| `src/hospital_ns3/website_replay.py` | API wrapper for recorded replay and live ns-3 epoch telemetry |
| `src/hospital_ns3/verify_replay_website.py` | Website replay verification |
| `web/` | Local frontend copies with explicit trace/model-source labels |
| `requirements-pinned.txt` | Linux pinned packages, including tested CPU PyTorch and ns-3 distribution |
| `requirements-portable.txt` | Pinned common Python dependencies for platform-specific installs |

## Results and graphs

| Absolute path | Contents |
|---|---|
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/python-matched-seed1603.json` | Python matched fixed-cadence run, seed 1603 |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/ns3-reflected-seed1603.json` | ns-3.44 reflected-only packet run, seed 1603 |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/ns3-event-replay-summary.json` | AoI/PDR/goodput recalculated from actual per-channel ns-3 event CSV files |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/NS3_Simulation_Complete_User_Guide.docx` | 13-page editable guide, 818,504 bytes, 6 embedded figures; SHA-256 `6bd22116b326220e421edf1c535fa3e6178200042bb24fbf8ed7d726124bb3bc` |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/closed-loop-v4/` | Three independent heuristic seeds, epoch controller actions, actual packet runs, SINR and separate energy ledger; includes MAHDRL inference smoke |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/dynamic-topology-smoke.json` | One-ward/two-bed to two-ward/four-bed epoch expansion with battery state retention |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/static-rejection-smoke.log` | Static-mode topology modification rejection evidence |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/ns3-parser-smoke-v2.json` | Fresh offline ns-3 run with actual aggregate AP PHY SINR trace samples |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/website-live-smoke.json` | Both websites expose live closed-loop packet telemetry |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/dynamic-topology-smoke.json` | Dynamic epoch config expansion and patient battery continuity |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/static-rejection-smoke.log` | Static topology change rejected |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/ns3-parser-smoke-v2.json` | Actual ns-3 packet and aggregate PHY SINR event run |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/packet-events/` | Per-channel ns-3 generated and received event CSVs plus run summary |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/python-events-seed1603.jsonl` | Python event trace from matched run |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/repository-test-suite-final.log` | Final full repository suite output: 209 passed, 14 third-party deprecation warnings |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/integration-tests.log` | Final package integration test run: 6 passed |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/website-controls-smoke.json` | Actual website-control check results |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/website-replay-smoke.json` | Actual recorded ns-3 event overlay check results |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/graphs/pdr.png` | Packet delivery ratio comparison, PNG, 300 DPI |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/graphs/goodput.png` | Goodput comparison, PNG, 300 DPI; Python and ns-3 aggregation differ |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/graphs/net-energy.png` | Python-model net battery ledger, PNG, 300 DPI |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/graphs/plot-manifest.json` | Plot input provenance and DPI |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/graphs/closed-loop-pdr.png` | Per-seed cumulative packet delivery over control epochs, PNG 300 DPI |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/graphs/closed-loop-aoi.png` | Per-seed priority-weighted AoI over control epochs, PNG 300 DPI |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/graphs/closed-loop-battery.png` | Actual packet-driven battery energy ledger per epoch, PNG 300 DPI |

`results/ns3-run.log`, `results/replay-run.log`, `results/website-smoke.log`, `results/websites.log`, and `results/integration-tests.log` are execution records. `build/hospital-ns3` is the built local executable. All paths should be checked on the local checkout before use.

Copy provenance SHA-256: selected config `9376cf8b0f120da7b20d1cb2304562161b57d6529b1726be79a8f6c814c820ed`; integrated C++ validator `1225a5e46156141c7d56f042d1e4dddffdb36432ae95278523266bc088ed513d`.

## Mathematical and installation notes

- `docs/ARCHITECTURE.md`: integration diagram and controller synchronization boundary.
- `docs/MATHEMATICAL_MODELS.md`: equations, units, topology values and controller modes.
- `docs/PLATFORM_AND_INSTALL.md`: tested matrix and installation instructions for Arch, Ubuntu/Debian, Windows/WSL2, and macOS.
- `docs/RESULTS_AND_LIMITATIONS.md`: matched results, uncertainty and evidence limitations.
- `docs/VALIDATION_REPORT.md`: executed tests, website checks, platform limits and matched metrics.

## Reproduction commands

```bash
cd "$HOME/Documents/CNNP/PROJECT"
"NS-3 Simulation/scripts/build_ns3.sh"
"NS-3 Simulation/scripts/test.sh"
"NS-3 Simulation/scripts/run.sh" --mode python --controller fair --seed 1603 --duration 8 --output "NS-3 Simulation/results/python-reproduction.json"
"NS-3 Simulation/scripts/run.sh" --mode ns3 --seed 1603 --duration 8 --interval .25 --channels 3 --propagation reflected --output "NS-3 Simulation/results/ns3-reproduction.json"
"NS-3 Simulation/scripts/run.sh" --mode replay --seed 1603 --duration 8 --drain-s .25 --event-time-offset-s 1 --events "NS-3 Simulation/results/packet-events/selected-config-reflected-code-1-seed1603-channel0.csv" "NS-3 Simulation/results/packet-events/selected-config-reflected-code-1-seed1603-channel1.csv" "NS-3 Simulation/results/packet-events/selected-config-reflected-code-1-seed1603-channel2.csv" --output "NS-3 Simulation/results/replay-reproduction.json"
"NS-3 Simulation/scripts/run_closed_loop.sh" --controller heuristic --seed 2701 --epochs 3 --epoch-s 2 --interval .25 --output "NS-3 Simulation/results/closed-loop/reproduction.json"
NS3_LIVE_TELEMETRY="$PWD/NS-3 Simulation/results/closed-loop/live.json" "NS-3 Simulation/scripts/start_websites.sh"
"NS-3 Simulation/scripts/stop_websites.sh"
```

Recorded event replay and website commands are in `README.md` and the Word user guide. Linux installation: run `scripts/install_arch.sh` (Arch/Omarchy) or `scripts/install_ubuntu_debian.sh`, then install `requirements-pinned.txt`; macOS uses `requirements-portable.txt` plus native PyTorch and an ns-3 source build. Windows uses WSL2 Ubuntu. Start the two shared sites with `scripts/start_websites.sh`, stop with `scripts/stop_websites.sh`; stop a foreground simulation with Ctrl+C. Use quotes around paths because the folder name contains a space.

## Smoke, regression and performance test evidence (12 December 2026)

| Absolute path | Contents |
|---|---|
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/SMOKE_TEST_PERFORMANCE_REPORT.docx` | Test report: results, performance tables, 12 PNG graphs (300 DPI), defects D1-D10, corrections, limitations |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests/metrics/` | Measured JSON/CSV: wall time, CPU time, memory per run; epoch-reset study; SINR audit; energy audit; packet integrity; controller feedback; dynamic topology; robustness; ns-3 scaling/load/repeat; website soak |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests/graphs/` | PNG graphs at 300 DPI and `manifest.json` (data sources per graph) |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests/runs/` | Outputs of every new run, with packet-event CSV files; `before-fix/` holds defect reproductions on the unmodified code |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests/logs/` | Test logs and JUnit XML, environment, `code-changes.diff`, defect evidence, pre/post SHA-256 lists, `preservation-check.txt`, startup-script logs |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests/tools/measure.py` | Wall time, CPU time and memory of a command's process tree |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests/tools/campaign_modes.sh` | All run modes, controllers, dynamic/static topology |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests/tools/campaign_perf.sh` | Performance campaign |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests/tools/investigate.py` | epoch-study, sinr-audit, energy, integrity, feedback, dynamic |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests/tools/perf_ns3.py` | Per-process ns-3 timing (scaling, load, repeat) |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests/tools/robustness.py` | Invalid inputs and Ctrl+C |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests/tools/website_soak.py` | Website backend soak (plain, live, replay) |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests/tools/hospital-ns3-sinr-audit.cc` | Instrumented audit copy of the validator (not the project executable) |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests/tools/plots.py` / `build_report.py` | Regenerate graphs and the report from the evidence |

Reproduction (from `/home/ideapad/Documents/CNNP/PROJECT`):

```bash
SM="/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/smoke-tests"
export PYTHONPATH="/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/src:/home/ideapad/Documents/CNNP/PROJECT"
"NS-3 Simulation/scripts/build_ns3.sh"
scripts/run-tests.sh -q
.venv/bin/python -m pytest -q "NS-3 Simulation/tests"
"$SM/tools/campaign_modes.sh"
.venv/bin/python "$SM/tools/robustness.py"
for c in epoch-study energy integrity feedback dynamic; do .venv/bin/python "$SM/tools/investigate.py" $c; done
"$SM/tools/campaign_perf.sh"
for m in "plain 120" "live 60" "replay 60"; do set -- $m; .venv/bin/python "$SM/tools/website_soak.py" --mode $1 --seconds $2; done
.venv/bin/python "$SM/tools/plots.py"
.venv/bin/python "$SM/tools/build_report.py"
```

The SINR audit needs the instrumented build; its commands are in section 8 of the report. Corrected source files: `src/hospital_ns3/runner.py`, `closed_loop.py`, `ns3_adapter.py`, `website_replay.py`, `verify_live_website.py`, `verify_replay_website.py`; scripts `run_matched_validation.sh`, `test.sh`, `website_smoke.sh`; tests `tests/test_integrated.py` (11 tests).

## Persistent integration evidence (12 December 2026)

All paths below are absolute paths under this package root:
`/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation`.

| Artifact | Absolute path | Description / reproduction |
|---|---|---|
| Persistent ns-3 C++ source | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/src/cpp/hospital-ns3.cc` | Persistent process, control socket, scheduled packet generation, per-patient associated-AP data SINR, bounded event batch, configurable transmit power and per-ward shared RIS link action. Build with `scripts/build_ns3.sh`. |
| Persistent Python controller bridge | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/src/hospital_ns3/continuous_runner.py` | Orchestrates controller barriers, streaming packet/AoI summaries, actual event receive power and separate RF energy ledger. |
| ns-3 adapter | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/src/hospital_ns3/ns3_adapter.py` | Compiles geometry, channel alternatives, launches C++ process and transfers bounded telemetry over local socket. |
| Streamed AoI / replay model | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/src/hospital_ns3/replay.py` | Bounded server-side AoI, duplicate, stale and out-of-order handling. |
| Tests | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/tests/test_integrated.py` | Persistent socket, SINR association, transmit power, shared RIS action, AoI and energy regression checks. |
| Shared website API | `/home/ideapad/Documents/CNNP/PROJECT/wardrl/hospital/api.py` | Supports animation state view and existing shared simulator control API. |
| Website smoke verifier | `/home/ideapad/Documents/CNNP/PROJECT/scripts/verify_live_websites.py` | Exercises actual isolated Python backend controls and topology/power/AP failover. |
| Website replay integration | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/src/hospital_ns3/website_replay.py` | Exposes live persistent packet counters, AoI, SINR, and animation packet events. |
| Website startup | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/scripts/start_websites.sh` and `stop_websites.sh` | Manage ports 8501 and 8502 without stopping unrelated services. |
| Selected 110-bed configuration | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/config/hospital_v2_selected.json` | 11 wards, 110 beds, 23 APs, one RIS and charger per ward. |
| Benchmark comparison JSON/CSV | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/validated-v2/persistent-controller-comparison.json` and `.csv` | Independent seeds 8811–8813, fixed 250 ms reference, 310 ms battery sizing scenario, adaptive heuristic and failed 16 dBm sensitivity. Recompute with `scripts/analyze_continuous_results.py`. |
| Six-hour roll-forward JSON/CSV | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/validated-v2/six-hour-battery-validation.json` and `.csv` | Per-sensor projection, 32 J nominal battery, minimum estimated duration 6.511 h; stationary-rate model, not a six-hour packet or hardware run. |
| 50 ms performance | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/validated-v2/perf-50ms-metrics.json` and `perf-50ms.json` | Wall/CPU/RSS measurements and network outcomes for 110-bed 50 ms diagnostic. |
| Dynamic RIS diagnostic | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/ris-action-diagnostic.json` | Small two-patient test verifies that one shared ward RIS code changes reflected link/SINR. |
| Website persistent smoke | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/validated-v2/website-persistent-smoke.json` | Both sites, actual ns-3 packet/AoI/SINR telemetry, animation events and tested API controls. Browser rendering unavailable. Run `scripts/run_persistent_website_smoke.py`. |
| Complete project regression log | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/validated-v2/full-project-tests.log` | `scripts/run-tests.sh`: 209 passed, 14 third-party Matplotlib/PyParsing deprecation warnings. |
| Focused package test log | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/validated-v2/package-tests-final.log` | Persistent integration tests; 15 passed, including streaming-counter energy equivalence. |
| Plots | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/graphs/continuous-improvements/` | `persistent-controller-comparison.png`, `six-hour-battery-rollforward.png`, `patient-sinr-distribution.png`, `icu-general-cohort-comparison.png`; PNG only, 300 DPI. `manifest.json` records provenance. |
| Updated user guide | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/NS3_Simulation_Complete_User_Guide.docx` | Updated architecture, persistent loop, measured results and limits. |
| Updated smoke report | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/SMOKE_TEST_PERFORMANCE_REPORT.docx` | Original smoke-test content plus dated persistent-mode addendum and graphs. |
| Validation summary | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/docs/VALIDATION_REPORT.md` | Old epoch evidence explicitly retained, followed by persistent results and boundaries. |
| Results interpretation | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/docs/RESULTS_AND_LIMITATIONS.md` | Updated scientific conclusions and unmet targets. |
| Deleted tracked output inventory | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/validated-v2/git-output-deletion-inventory.json` | Audits 2,748 deleted tracked outputs; archive copies verified and no files restored. |

### Main reproduction commands

```bash
cd /home/ideapad/Documents/CNNP/PROJECT
"NS-3 Simulation/scripts/build_ns3.sh"
for seed in 8811 8812 8813; do
  PYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python -m hospital_ns3.continuous_runner \
    --controller fixed --tx-power-dbm 17 --seed "$seed" --duration 8 --interval .25 \
    --control-interval .5 --channels 3 \
    --output "NS-3 Simulation/results/continuous-improvements/validated-v2/fixed17dbm-i250ms-seed${seed}.json"
done
PYTHONPATH="$PWD" .venv/bin/python "NS-3 Simulation/scripts/analyze_continuous_results.py"
PYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python "NS-3 Simulation/scripts/run_persistent_website_smoke.py"
scripts/run-tests.sh
```

Some paths in the original index refer to historical artifacts and remain unchanged; the entries above identify the new verified persistent-mode evidence.

### Additional verification artifacts

| Artifact | Absolute path | Description |
|---|---|---|
| Bounded-memory same-seed check | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/validated-v2/memory-stream-verification-seed8811.json` | Same 17 dBm/250 ms/seed 8811 data re-reduced in bounded chunks; matches historical metrics and is 98.3% smaller as an aggregate JSON summary. |
| Compact controller action log | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/validated-v2/memory-stream-verification-seed8811.controller-trace.jsonl` | 48 compact controller tick records streamed to disk, rather than retaining full patient snapshots. |
| Build evidence | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/validated-v2/ns3-build-final.log` | Rebuilt the local ns-3.44 executable. |
| DOCX render evidence | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/validated-v2/docx-render/` | LibreOffice converted the guide (16 pages) and updated smoke report (18 pages); DOCX archives also pass `unzip -tq`. |
| Website smoke execution log | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/validated-v2/website-persistent-smoke-run.log` | Last run: both sites and controls passed; live last-channel telemetry 954/960 (99.375%) with explicit channel-group scope. |
| Final focused test log | `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/continuous-improvements/validated-v2/package-tests-final.log` | 15 focused package tests passed; runner rebuilds PNGs from existing measured results. |

Final project-wide regression: `scripts/run-tests.sh` completed with 209 passing tests and 14 dependency deprecation warnings in 47.62 seconds. Both website service processes were stopped by the isolated smoke harness after validation; it refuses to stop unrelated services.

## Claude final smoke, integration, regression and performance test (12 December 2026)

Continues Nemotron's persistent-simulation session. Nemotron's evidence (`results/continuous-improvements/`) and all earlier reports are kept unchanged.

| Absolute path | Contents |
|---|---|
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/CLAUDE_FINAL_SMOKE_TEST_REPORT.docx` | Final report (20 A4 pages, 23 tables, 15 figures at 300 DPI): pass/fail/skip status, defects D11-D18 and corrections, re-verification of D1-D10, one-hour battery validation with a labelled six-hour estimate, MAHDRL comparison, performance, limitations, abbreviations |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/src/hospital_ns3/persistent_hospital.py` | New hospital-wide persistent runner: concurrent channel groups at a shared ns-3 barrier, per-tick energy ledger with causality gating, receiver-aware per-patient TPC, fixed/heuristic/MAHDRL controllers, optional re-association watchdog |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/src/cpp/hospital-ns3.cc` | D11 fix (first path-loss line kept); per-sensor counters (data MPDU attempts, retries, power-weighted energy, association, MAC queue, ARP/IP drops, peak AoI); sensor-only and per-patient power; runtime enable/disable; exits when its controller disappears |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/src/hospital_ns3/ns3_adapter.py` | Controlled groups run concurrently with a barrier; patient-keyed actions; children die with the parent; `HOSPITAL_NS3_EXTRA_ARGS` diagnostic hook (empty by default) |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/src/hospital_ns3/replay.py`, `closed_loop.py` | D12: StreamingAoI exactly equivalent to `summarize`; historical epoch clock restored (`--epoch-clock drain-inclusive` is opt-in) |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/src/hospital_ns3/website_replay.py` | D16: replay animation feed no longer raises KeyError |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/tests/test_integrated.py` | Package tests (24), including regression tests for D11-D16 and the persistent runner |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/claude-final-smoke-tests/baseline/` | Nemotron's sources and binary as found, session-start SHA-256 list |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/claude-final-smoke-tests/logs/` | Test logs and JUnit XML, defect evidence (D11, D14, D15), baseline comparisons, preservation check, analyses |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/claude-final-smoke-tests/metrics/` | Controller comparisons, energy consistency, robustness, epoch study, performance, benchmark reproduction |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/claude-final-smoke-tests/runs/one-hour/` | Executed one-hour integrated battery validation (receiver-aware TPC x2, TPC off, simulator TPC rule): per-tick traces and final per-patient records |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/claude-final-smoke-tests/runs/six-hour-stopped-partial/` | Six-hour runs stopped on request at 4.2-4.7 simulated hours: preserved per-tick telemetry and `PARTIAL-RUN-SUMMARY.json` (not six-hour results; six-hour backup is reported only as an estimate) |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/claude-final-smoke-tests/runs/controller-comparison*/` | Matched fixed/heuristic/MAHDRL runs on seeds 9201-9206, without and with the watchdog |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/claude-final-smoke-tests/runs/browser/` | Headless Chrome results and screenshots for plain, replay and live website modes |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/claude-final-smoke-tests/graphs/` | 300-DPI PNG graphs and `manifest.json` (data source of every graph) |
| `/home/ideapad/Documents/CNNP/PROJECT/NS-3 Simulation/results/claude-final-smoke-tests/tools/` | Campaign, analysis, browser (`browser_test.mjs`), plotting and report-building tools |

Reproduction (from `/home/ideapad/Documents/CNNP/PROJECT`):

```bash
"NS-3 Simulation/scripts/build_ns3.sh"
scripts/run-tests.sh -q
PYTHONPATH="NS-3 Simulation/src:$PWD" .venv/bin/python -m pytest -q "NS-3 Simulation/tests"
E="NS-3 Simulation/results/claude-final-smoke-tests"; export PYTHONPATH="NS-3 Simulation/src:$PWD"
.venv/bin/python -m hospital_ns3.persistent_hospital --seed 9101 --duration 3600 --control-interval 10 --charger off --output "$E/runs/one-hour/tpc-receiver-aware-seed9101.json"
"$E/tools/controller_comparison.sh"; .venv/bin/python "$E/tools/analyze_comparison.py"
WATCHDOG=3 COMPARISON_DIR=controller-comparison-watchdog3 "$E/tools/controller_comparison.sh"; .venv/bin/python "$E/tools/analyze_comparison.py" controller-comparison-watchdog3
"$E/tools/browser_campaign.sh"
"$E/tools/campaign_modes.sh"; .venv/bin/python "$E/tools/robustness.py"
for c in epoch-study energy integrity feedback dynamic; do .venv/bin/python "$E/tools/investigate.py" $c; done
"$E/tools/campaign_perf.sh"; "$E/tools/perf_persistent.sh"
.venv/bin/python "$E/tools/final_plots.py"; .venv/bin/python "$E/tools/build_final_report.py"
.venv/bin/python "$E/tools/preservation_check.py"
```
