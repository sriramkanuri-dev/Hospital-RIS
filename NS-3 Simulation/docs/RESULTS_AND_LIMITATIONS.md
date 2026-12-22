# Matched experiment evidence and limitations

## Short matched run

Configuration and complete raw inputs are in `config/hospital_v2_selected.json` and `results/packet-events/`. Seed 1603; 8 s offered traffic plus 0.25 s drain for replay; 110 patient stations; 23 APs; 11 ward-shared 512-element passive RIS; 11 dedicated RF chargers; 1024-bit generated payload; 0.25 s fixed packet interval; three ward channel groups; reflected-only propagation; fixed minimax-selected RIS code. This experiment is a controlled integration smoke, not a long-horizon or multi-seed statistical study.

| Metric | Python event model | ns-3.44 packets | Interpretation |
|---|---:|---:|---|
| Offered/generated packets | 3,520 | 3,520 | Matched packet count |
| Received packets | 3,513 | 3,518 | Engine-specific delivery outcome |
| PDR | 99.8011% | 99.9432% | 1 Python packet and 2 ns-3 final losses; short-run estimates have broad uncertainty |
| Weighted/mean age | 251.031 ms weighted AoI | 128.486 ms replay mean AoI | Not identically defined (Python priority-weighted step metric vs replay unweighted per-patient time integral); do not compare as same metric |
| Worst patient mean AoI | 211.227 ms | available by replay per-station data | The ns-3 top-level summary does not define weighted priority grouping as a clinical measure |
| Goodput | 4,087.9 bit/s mean per patient | 436,658 bit/s aggregate | Different aggregation, payload/protocol accounting |
| Mean delay | Python model event metric | 0.686 ms | ns-3 receive timestamp based |
| Energy ledger | −0.5135 J over 8 s (paired Python model) | Not modeled by ns-3 | Energy is not coupled to packet callbacks |

For ns-3 PDR, 3,518/3,520 = 0.9994318. A simple 95% Wilson interval is approximately 99.76%–99.99% (packet independence is an approximation because Wi-Fi losses can be correlated). This short run cannot substantiate a robust 99.99% target. Failed MAC data attempts (519) count failed attempts, not unique dropped packets; final packet losses are 24 from per-channel C++ counts and include retry-limit failures, while delivered packet count is aggregated by unique received packets.

Replay maps patient IDs globally across channel CSVs, ignores stale/out-of-order packets for age reset, integrates age continuously over 8.25 s, and matches C++ overall mean AoI to displayed precision (0.1284856 s). Synthetic priority weights are joined from the matching Python seed, not carried in ns-3 event packets.

## Energy and RF interpretation

The paired Python model reports mean incident RF power 3.67049e−7 W and mean calibrated DC power 2.65467e−11 W, while net stored battery change is −0.51352 J across 110 beds in 8 s. These are simulated model values. This negative ledger is evidence against energy neutrality for this parameterization. A six-hour battery-backup claim requires a separate, correctly sized battery/load test; this short run only indicates all 110 batteries remain above startup threshold. No hardware rectenna or RF exposure measurement was performed.

## Boundaries

1. Controller and channel/AP choices are fixed before an ns-3 run. No live MAHDRL inference updates packet-level state or vice versa.
2. The ns-3 C++ validator has its own Wi-Fi PHY/MAC propagation and deterministic configured traffic. RIS geometry supplies a preselected link abstraction; the passive RIS is not a packet node.
3. Python and ns-3 metrics can differ because one is a slot/event mathematical abstraction and the other executes MAC contention, retries and packet callbacks. Matched seed/configuration does not make all internal model assumptions identical.
4. Websites replay immutable receive traces while keeping live controls attached to Python simulation. Displayed RF/SINR/energy fields remain Python outputs, not ns-3 per-packet measurements.
5. One short seed is not a multi-seed confidence claim, clinical evidence, hardware validation, or proof of deployment feasibility.
6. Full controller-in-the-loop synchronization, longer held-out seed campaign, radio hardware measurements, calibrated indoor propagation measurements and the macOS/Windows/Ubuntu test matrix remain future work.

## Epoch-synchronous controller campaign (fresh packet telemetry)

Three independent seeds (2701, 2702, 2703), each with three 2-second ns-3 epochs, were run in the barrier controller mode with the selected 110-bed configuration, reflected-only propagation, three channel groups and 0.25 s nominal sampling. The heuristic adapts the next epoch: observed PDR below 99% backs off sampling interval by 25%, while high AoI only accelerates sampling if PDR is acceptable. It also selects a geometry objective and SINR/sticky AP mapping from packet results. Every epoch records actual ns-3 packet counters, receive timestamps, MAC trace totals, aggregate AP PHY SINR samples, and an independently calculated RF/PMU battery ledger.

| Seed | Final cumulative PDR | Final priority-weighted AoI | Final epoch net battery energy | Interpretation |
|---:|---:|---:|---:|---|
| 2701 | 99.1667% | 126.73 ms | −0.3861 J | Six-second run; small packet sample |
| 2702 | 98.8664% | 137.44 ms | −0.3136 J | Does not meet 99% PDR in this seed |
| 2703 | 98.5622% | 163.13 ms | −0.2500 J | Does not meet 99% PDR in this seed |

The configured heuristic smoke campaign therefore does not establish >99% PDR across seeds or energy neutrality. PDR and AoI vary by seed and the per-epoch network is recreated; these are integration checks, not tuned final benchmark results. The controller adjusts sampling in the direction intended to limit load when PDR is low, but this short campaign is not evidence of improvement over the historical selected controller.

A separate two-epoch MAHDRL inference smoke used the preserved curriculum checkpoint with mapped ns-3 packet telemetry. It verified actor inference and action translation into ward-specific RIS code, AP association mode, sampling interval and charger duty for the subsequent epoch. It is not an MAHDRL training run or a superiority comparison. The short smoke output is kept under `results/closed-loop-v4/mahdrl-smoke.json`.

## Dynamic topology smoke

The epoch config sequence changed from one dynamic ward with two beds to two wards with four total beds. ns-3 rebuilt at the barrier; stable patient IDs 1 and 2 retained battery states (31.9982745 J after epoch one, 31.9965490 J after epoch two), while new IDs 3 and 4 started from configured 32 J and ended at 31.9982745 J. Actual packet PDR was 100% in this tiny smoke sample. This verifies barrier-level topology replacement and battery-state carryover for this example only; it does not test a long-running full-hospital expansion or UI-driven live mutation.

## PHY SINR and integration distinction

The ns-3 executable now reports a mean of signal/noise ratios at AP `MonitorSnifferRx` events; a two-second 110-bed run produced 14,359 samples and mean linear ratio 7,620.04 (38.82 dB after converting the mean ratio). These samples include all monitor receive events, not only patient data payloads, so the value is an aggregate PHY indicator and must not be interpreted as every patient's SINR. The C++ event-level PDR/delay/goodput remain packet-based. Energy values remain the calibrated Python RF/PMU ledger driven by packet counts, not an ns-3 device energy source.

Historical outputs in `results/closed-loop-v2/` and `results/closed-loop/` are retained. Early smoke artifacts before per-run trace-directory isolation may contain duplicated packet rows and are marked superseded by the isolated `closed-loop-v4/` campaign. Do not combine their energy figures with the validated v4 outputs.

## Additional closed-loop limits

- The preserved curriculum checkpoint was originally trained on a 10-ward/100-bed, 64-element RIS setup. The 110-bed/512-element inference smoke reuses its shared encoders and action heads; this is an out-of-distribution mapping check, not validated policy transfer or controller superiority.
- Per-ward RIS phase actions and AP attachment choices are applied at epoch rebuild. The controller does not implement a live handover inside one persistent ns-3 association; direct-path fallback is not dynamically activated in the current reflected-only C++ path.
- The same aggregate MonitorSnifferRx SINR value is used in all patient observation rows because the present trace aggregation does not map frames to patient identity. Queue state is approximated from offered-minus-received packets; this is not the actual ns-3 MAC queue occupancy.
- Sensor interval is configurable per ward, but no per-patient adaptive sampling schedule or priority-specific ns-3 traffic generator is currently connected. Priority weights affect AoI aggregation and the MAHDRL observation, not packet-level traffic class/QoS admission.
- The RF charging fraction changes the separate calibrated energy model only. It does not run an ns-3 RF charger waveform; the shared RIS remains a path-gain abstraction. Six-hour operation and energy neutrality have not been demonstrated by this campaign.

## Persistent controller-in-the-loop update (12 December 2026)

See [`VALIDATION_REPORT.md`](VALIDATION_REPORT.md) for the exact three-seed table and intervals. Persistent mode keeps MAC queues, backoff and associations through control barriers within one channel-group process; separate channel groups remain sequential independent runs. Data-frame SINR is patient-specific at the configured AP. Actual PHY transmit power is included in the packet energy calculation; the ngspice-calibrated RF/DC ledger remains a separate model.

At 17 dBm / 250 ms the selected 110-bed scenario produced 99.8485% pooled PDR, 128.24 ms weighted AoI, 144.08 ms average across-run worst-patient mean AoI, and 815.70 ms maximum instantaneous AoI across three seeds. It does not meet a 500 ms instantaneous AoI goal or robust 99.99% ICU reliability; the ICU had 960/960 successful packets, but its approximate 95% Wilson lower bound is only 99.6014%. The fixed 16 dBm case fell to 98.8636% PDR. The adaptive heuristic has 99.8774% pooled PDR but higher AoI than fixed 250 ms and does not demonstrate a learned-policy win.

The 32 J, six-hour check is a constant-rate projection using 17 dBm / 310 ms measured energy, not a continuous six-hour run. All 110 projected sensors survive, minimum projected remaining energy is 2.510 J, and RF neutrality remains false. Three seeds are short for lifetime confidence. The 50 ms diagnostic was CPU/memory bounded and completed at 5.62 s wall time, but the offered load drove PDR to 96.45% and max age to 2.25 s.

Websites served actual live persistent-run packet records, patient age/SINR and animation events; isolated controls passed. Browser rendering was not verified (no browser engine installed). The complete project suite passed 209 tests with 14 Matplotlib/PyParsing deprecation warnings. No new MAHDRL training occurred because current inference did not differ from the fixed action; superiority is unproven. See `results/continuous-improvements/validated-v2/` for machine-readable runs and `graphs/continuous-improvements/` for PNG-only plots.
