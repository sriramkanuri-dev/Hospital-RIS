# Integrated ns-3 and epoch closed-loop validation report

Executed 11 December 2026 on Omarchy Linux (Arch family), Python 3.11 project environment, CPU PyTorch 2.7.1+cpu and ns-3 3.44. Other operating systems are documented but not tested.

## Checks and outcomes

| Check | Outcome | Evidence |
|---|---|---|
| C++ ns-3 build | Passed after packet, PHY monitor SINR, inactive-sensor and per-sensor interval additions | `build/hospital-ns3`; `scripts/build_ns3.sh` |
| Focused integration tests | 6 passed | `results/integration-tests.log`; `scripts/test.sh` |
| Complete existing project suite | 209 passed; 14 dependency deprecation warnings; 47.65 s | `results/repository-test-suite-final.log` |
| Energy ledger tests | Packet events counted once; battery conservation residual below 1e−9 J | `tests/test_integrated.py` |
| Matched offline ns-3 parser smoke | 880 generated, 874 received (99.3182%); aggregate PHY SINR mean 7,620.04 linear over 14,359 monitor RX samples | `results/ns3-parser-smoke-v2.json` |
| Three-seed controller campaign | Seeds 2701–2703, three 2-second epochs each; heuristic adapts next-epoch sampling, RIS objective, and AP mode | `results/closed-loop-v4/heuristic-seed*.json` and logs |
| MAHDRL closed-loop inference | Existing curriculum checkpoint inferred actions from mapped actual ns-3 event state; two epochs; no training performed | `results/closed-loop-v4/mahdrl-smoke.json` |
| Dynamic topology | 2 beds / 1 ward → 4 beds / 2 wards; existing battery state preserved and new IDs initialized | `results/dynamic-topology-smoke.json` |
| Static topology guard | Static config rejected a topology change at an epoch barrier | `results/static-rejection-smoke.log` |
| Website live telemetry | Both pages expose live closed-loop counts/source and separately labeled energy ledger | `results/website-live-smoke.json` |
| Website recorded replay | Both pages expose actual ns-3 reception-event replay | `results/website-replay-smoke.json` |
| Website control smoke | Both sites and dynamic, ICU/AP failure, power and telemetry controls passed | `results/website-controls-smoke.json` |
| Browser JavaScript syntax | `node --check` passed for both local frontend scripts | executed locally against `web/command.js` and `web/animation.js` |
| Word user guide | DOCX archive passes `unzip -t`; LibreOffice renders successfully as a 13-page document with six embedded figures | `NS3_Simulation_Complete_User_Guide.docx` |
| Graphs | Three base and three closed-loop PNG plots are 300 DPI; raw JSON remains present | `graphs/*png`, plot manifests |

## Closed-loop measurements

| Seed | Cumulative PDR after 6 s | Priority-weighted AoI | Net battery energy, final 2 s epoch |
|---:|---:|---:|---:|
| 2701 | 99.1667% | 126.73 ms | −0.3861 J |
| 2702 | 98.8664% | 137.44 ms | −0.3136 J |
| 2703 | 98.5622% | 163.13 ms | −0.2500 J |

These short runs show the event-feedback path, not stable target attainment. PDR falls below 99% in two seeds. Energy is negative in all three. A 2-second epoch run cannot validate six-hour backup or neutrality.

The epoch-level control loop uses actual ns-3 packet generation/reception and MAC aggregate counters, computes AoI from packet timestamps, and uses ns-3 AP `MonitorSnifferRx` signal/noise samples to estimate aggregate SINR. Controller actions apply at epoch boundaries. ns-3 is rebuilt at each boundary, so MAC queues and association state reset. There is no synchronized per-packet interaction or persistence of contention state.

The ngspice-calibrated rectenna lookup, RF propagation and battery ledger run in Python. Packet counts and MAC failures from ns-3 drive packet-dependent sensor costs; retry energy is approximate because retry counts are only aggregate. The energy ledger is not an ns-3 energy-source simulation or hardware measurement. No RF hardware measurements or clinical validation are included.

## Warnings

All 14 full-suite warnings are Matplotlib/PyParsing deprecation warnings (`oneOf`, `parseString`, `resetCache`, `enablePackrat`). They are dependency warnings, not failing project tests. The historical suite baseline of 197 passing tests increased to 209 passing tests in this run.

## Platform and capability limits

Ubuntu/Debian, Windows WSL2 and macOS Intel/Apple Silicon instructions have not been executed. The native ns-3 build script targets Linux wheel layout. MAHDRL inference is demonstrated, but no new training or superiority claim is made. Per-patient PHY SINR, live website-control-to-ns-3 actions, per-station MAC retry attribution, and persistent within-epoch topology mutation are not implemented.

## Persistent ns-3 integration update — 12 December 2026

The earlier epoch results above are historical. The persistent runner starts one ns-3 process per channel group concurrently and holds every process across controller barriers. MAC contention/backoff, queues and association therefore do not reset at every control epoch. At each barrier, every configured group must report the same simulated time; missing or skewed groups now fail the run rather than silently reducing the controller's observation. The groups are separate reuse channels in this model, so their synchronization is at the controller level rather than same-channel RF contention.

The persistent controller can request a station association refresh after a watchdog timeout. This flushes ARP and restarts ns-3 STA association behavior, but it does **not** select an explicit destination AP or implement seamless roaming: the current C++ topology gives APs distinct SSIDs/subnets and each station has one pre-associated Wi-Fi device. Targeted live AP reassociation remains unimplemented and is not claimed as a capability. The controller does change per-ward charging duty at each barrier; that duty is applied to the Python RF propagation/rectenna/battery ledger and exported in `control_action.charging_fraction`. It is not an ns-3 RF charger transmission or packet-level charging model. These evidence boundaries are now explicit in telemetry and documentation.

### Matched persistent results

All runs used the selected 110-bed/23-AP topology, reflected propagation, three sequential channel groups and independent seeds 8811–8813. Unless noted, fixed-cadence comparison uses 17 dBm / 250 ms. Three short independent runs are not a long-horizon reliability guarantee.

| Configuration | Generated / received | Pooled PDR (Wilson 95%) | Seed PDR range | Weighted AoI mean | Worst-patient mean AoI | ICU mean AoI | Maximum instantaneous AoI | Mean net battery change |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Fixed 17 dBm, 250 ms | 10,560 / 10,544 | 99.8485% [99.7540, 99.9067] | 99.7727–99.9148% | 128.24 ms | 144.08 ms | 126.00 ms | 815.70 ms | −1.522 J/run |
| Fixed 17 dBm, 310 ms* | 8,547 / 8,534 | 99.8479% [99.7399, 99.9111] | 99.7543–99.9298% | 157.20 ms | 179.08 ms | 157.45 ms | 1,010.10 ms | −1.234 J/run |
| Adaptive heuristic | 9,786 / 9,774 | 99.8774% [99.7858, 99.9298] | 99.7952–99.9432% | 144.44 ms | 192.21 ms | 135.44 ms | 1,107.03 ms | −1.468 J/run |
| Fixed 16 dBm, 250 ms (failed sensitivity) | 10,560 / 10,440 | 98.8636% [98.6430, 99.0488] | 98.0966–99.7159% | 171.09 ms | 2,797.02 ms | 126.39 ms | 8,250 ms | −1.304 J/run |

*The 310 ms setting is a different offered workload and is used for energy projection; it is not treated as a matched replacement for 250 ms. Exact per-seed rows and confidence intervals are in `results/continuous-improvements/validated-v2/persistent-controller-comparison.json` and `.csv`. Wilson intervals assume packet independence and may understate uncertainty due to temporal correlation; seed ranges are included.

The 250 ms fixed run has pooled PDR above 99%, but the confidence interval lower bound and seed floor remain below 99.9%. ICU delivered 960/960 packets (100% point PDR; 95% Wilson lower bound 99.6014%) across the three 8 s runs, far short of the evidence needed to guarantee 99.99%. The maximum instantaneous AoI exceeded 500 ms. The adaptive heuristic did not outperform fixed cadence on weighted AoI or energy. The existing curriculum checkpoint inferred the same action as the fixed controller in a one-channel test; no training was justified and no learned-policy superiority is claimed.

### Per-patient SINR, shared RIS, and energy measurement

Persistent ns-3 PHY SINR is accumulated only for data frames from known patient-sensor MAC addresses received at their configured associated AP. ACK, management, and unrelated data frames are excluded. The generated per-patient samples are included in each run JSON; `patient-sinr-distribution.png` is a 300-DPI histogram. A short two-bed diagnostic verifies that changing the ward’s single shared RIS code changes the reflected link calculation; its tiny sample is not a system performance claim.

Packet transmission energy now uses actual PHY transmit dBm logged per packet, converted to a linear power ratio; ns-3 packet and MAC events drive packet-dependent sensor costs. Retry-failure counters remain aggregate, so retry energy is apportioned and remains approximate. RF harvesting uses the existing ngspice-calibrated rectenna lookup plus a separate RF propagation/PMU ledger. These are distinct models, not an ns-3 energy source and not hardware measurements. Conservation residuals are below numerical tolerance in the saved runs.

### Six-hour battery roll-forward (not a six-hour packet execution)

Using 32 J nominal sensor batteries and measured short-run energy rates at 17 dBm / 310 ms, all 110 simulated sensors remain above zero through a constant-rate 21,600-second roll-forward across seeds 8811–8813. The minimum projected duration is 6.511 h. Minimum remaining energy at six hours is 2.510 J (mean 2.630 J, maximum 3.709 J). This is a mathematical extrapolation: it omits time variation, aging, thermal behavior, battery voltage cutoffs, cell spread and outages in infrastructure. RF energy neutrality is not achieved; every compared configuration has negative stored-energy balance. Results and patient rows are in `results/continuous-improvements/validated-v2/six-hour-battery-validation.json/.csv`.

### Memory, throughput, websites, tests

At 50 ms, a 2-second/110-bed/three-group diagnostic completed in 5.62 wall seconds, with 7.86 CPU seconds, about 1.40 average busy cores, 96.33 MiB peak single-process RSS and 91.63 MiB sampled process-tree RSS. It delivered 96.4545% of offered packets; weighted AoI was 56.21 ms but maximum age reached 2.25 s. The overload outcome is retained as a capacity limitation; neither packet generation nor PHY fidelity was reduced. Bounded streaming AoI state and per-tick event batches replace cumulative event retention.

A same-seed reproduction through the bounded reducer exactly matched PDR, weighted AoI, mean AoI and energy to displayed precision. The final aggregate result shrank from 6,830,255 bytes to 117,848 bytes (98.3% smaller) after removing retained full patient snapshots; its 48 compact decisions were streamed to a separate 13,352-byte JSONL trace. Packet CSVs remain unmodified. This is output-size evidence; the separate process-memory measurement above is the 50 ms diagnostic.

The isolated website integration test passed both HTTP sites and controls, dynamic bed/ward changes with state preservation, ICU AP failover, mains cut/restore, suspend/resume, live ns-3 packet count, patient age/SINR and animation packet events. Browser engine rendering was unavailable because Chromium/Firefox/WebKit is not installed; rendering is therefore unverified. Full suite: 209 passed, 14 Matplotlib/PyParsing dependency deprecation warnings. The 14 warnings are documented at `results/continuous-improvements/validated-v2/full-project-tests.log`. Focused package suite: 14 passed without warnings. C++ ns-3.44 rebuild and package integration test passed. Only Omarchy/Arch Linux was executed; the other OS instructions are untested.

Current Word outputs were rebuilt from the updated sources and converted successfully by LibreOffice: the user guide renders to 16 pages and the preserved smoke report with one idempotently replaced addendum renders to 18 pages. Both DOCX packages pass `unzip -tq`; figures are embedded. See `results/continuous-improvements/validated-v2/docx-render/` for render logs/PDF checks.

## Target-AP reassociation correction — 2026-12-12

This supersedes the earlier statement that explicit target reassociation is unimplemented. The C++ model now uses one shared SSID and bridged common IPv4 LAN; each station keeps its address, socket, sequence and application state. Requests create a target-constrained manager and invoke ns-3.44's actual disassociation and scan path; success counts only actual `DeAssoc`/`Assoc` traces. Reachability is checked against AP state and the shared ward RIS phase. Five seeds completed repeated RIS-assisted handovers; each had 46/48 transition-inclusive PDR, zero ARP/IP drops, and 100% delivery for packets generated after the last confirmed handover. The 10-bed ICU AP failure scenario confirmed five affected stations and 24/24 packets each. Full 110-bed roaming under heavy load and simultaneous failures remains unqualified. See `results/target-ap-roaming/target-ap-roaming-and-controller-validation.json` and `.csv`.
