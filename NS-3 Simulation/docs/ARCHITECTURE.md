# Integrated simulation architecture

```mermaid
flowchart LR
  C[Selected 110-bed JSON] --> P[Python hospital model]
  C --> G[Cached geometry and RIS channel model]
  G --> B[Geometry, path loss, blockers, phase code]
  B --> N[ns-3 topology adapter]
  N --> W[ns-3 Wi-Fi packet events]
  W --> R[Event replay: server AoI, PDR, delay, goodput]
  P --> E[RF link + calibrated rectenna + PMU + battery ledger]
  H[Fair / AoI / geometry / MAHDRL controller] --> P
  P --> A[Shared website backend]
  R --> A
  A --> S1[Simulation site :8501]
  A --> S2[Command centre :8502]
```

## Physical paths represented

- Data: one patient sensor → the ward's shared passive RIS reflection → selected data AP → hospital server.
- Energy: that ward's dedicated RF charger → same passive RIS → one bed rectenna → power management → rechargeable battery → sensor.
- The RIS is a passive reflecting surface, not an AP, router, amplifier, packet relay, or transmitter.

## Evidence and synchronization boundary

The Python model uses `wardrl.hospital.sim`; the selected config is copied into this folder with its SHA-256 recorded in `FILE_INDEX.md`. The ns-3 adapter imports the existing Python radio/topology model to derive per-ward phase codes and link gains, then writes geometry inputs to a locally compiled ns-3.44 executable. ns-3 produces generated/received packet timestamps, delivery counts, goodput, MAC attempt failures and final losses. The event replay computes server-side AoI from the latest received valid generation timestamp and animates received packet paths.

The current C++ validator is an offline run, not a wall-clock co-simulation. Heuristic/MAHDRL actions do not update inside an ns-3 packet run. Controller choices are executable in Python mode; ns-3 uses a preselected shared RIS code, static load-aware AP mapping, channel plan and traffic parameters. The paired Python RF/energy ledger is computed separately with the same config, seed and fixed sampling interval. It is explicitly not an ns-3 measurement and is not feedback-coupled. A genuinely synchronized controller-in-the-loop ns-3 bridge remains future work.

## Website event provenance

Without an event directory, the sites show live Python simulator telemetry and Python packet-event animation. With `NS3_EVENT_DIR` set, the replay adapter adds actual recorded ns-3 reception events, replay-derived PDR/AoI/delay/goodput and a visible source label. RF power, SINR and energy remain labeled as Python model output; ns-3 does not currently export per-packet SINR or battery measurements. User controls continue to operate the live Python simulation and do not rewrite the immutable ns-3 recording.

## Epoch-synchronous closed-loop mode (implemented)

`src/hospital_ns3/closed_loop.py` coordinates sequential control epochs. For each epoch it starts real ns-3 packet simulations for the ward channel groups, reads their generated/received CSV events and Wi-Fi MAC counters, integrates server-side AoI, and samples the ns-3 `MonitorSnifferRx` PHY signal/noise trace. The selected controller then chooses next-epoch per-ward RIS code, AP association mode, sensor generation interval and charger duty. MAHDRL inference maps the actual event-derived AoI/PDR/goodput and battery state into the existing shared actor's 12 patient features and six ward features; the radio gain and aggregate PHY SINR inputs are labeled modeled/aggregate as appropriate. A prior trained checkpoint is required.

Each epoch rebuilds the ns-3 network. The simulated controller feedback is synchronized at epoch barriers, not per packet or at wall-clock PHY/MAC event time. Wi-Fi contention/backoff queues and association state reset between epochs; AP association is reselected during rebuild. The config sequence can change ward/bed counts at the barrier. Dynamic mode carries battery state by stable patient ID; removed patients are dropped and newly added patients start at configured initial battery. A static-mode topology change is rejected. This is a real event-feedback co-simulation with a reset boundary, not a persistent ns-3 simulation.

The live closed-loop JSON file is atomically replaced at each barrier. Start the website with `NS3_LIVE_TELEMETRY=/absolute/path/to/live.json`; both sites overlay current packet telemetry and actual receive events. The overlay refreshes as the file changes. UI controls still operate the separate shared Python service; they do not change a running closed-loop process. Stop the foreground controller with Ctrl+C and the website service with `scripts/stop_websites.sh`.

### Signal and energy evidence

The C++ executable connects to `WifiPhy::MonitorSnifferRx` at AP radios and emits mean linear received SINR plus sample count from actual PHY signal and noise dBm values. This is an aggregate across AP monitor receive samples, not a per-patient data-frame SINR estimate; monitor samples can include management/control traffic.

The battery ledger consumes each actual ns-3 generated packet once for sampling/processing/TX costs, each delivered packet once for RX cost, and distributes the aggregate failed MAC attempt count proportionally across generated packets for configured retry energy. Because per-station attempt trace IDs are not yet exported, retry energy is an approximation. RF input uses the existing geometry/code-dependent propagation model; DC conversion uses the ngspice-calibrated lookup; PMU and charging efficiencies are applied once. Per-sensor balance reports stored, spent, clipping and unserved energy, with a conservation residual. This remains a paired mathematical/circuit model, not an ns-3 energy-source or hardware measurement.

The offline packet mode remains unchanged. The new `closed_loop.py` mode is the synchronized alternative: it repeatedly runs ns-3 epochs, integrates actual packet and PHY events, asks the selected controller for next-epoch ward actions, applies them on the next network build, and atomically publishes live telemetry. It supports per-ward action maps and optional dynamic config sequences. This control barrier is the synchronization unit; no controller message is exchanged during an individual ns-3 MAC/PHY packet event.

## Persistent ns-3 feedback mode (new)

`src/hospital_ns3/continuous_runner.py` starts one ns-3 process for each independently reused channel group and keeps each process alive through its controller ticks. A local socket pauses simulated time at a tick while Python computes an action; MAC queues, backoff, association, and radio objects are not reconstructed inside that channel run. New controller ticks can set sampling interval, conducted sensor transmit power, and a single shared per-ward RIS phase code. Per-code link losses are passed from the Python RIS codebook into C++ and all same-ward sensor-to-AP edges change together under one ward phase action.

Three channel groups currently execute sequentially, not concurrently; this adapter does not model cross-group interference. Live telemetry marks its current channel-group scope. AP association handover and RF charger power are not yet live controls. MAHDRL inference can choose RIS code and sampling interval, but the existing policy has so far selected code 7 and 250 ms on the matched test state; that was identical to the fixed controller, and no superiority is demonstrated.

`MonitorSnifferRx` now contributes a patient-specific sample only when the frame is a data frame, the transmitter MAC maps to a known patient sensor, and the receiving AP is that sensor's associated AP. This is measured PHY signal/noise SINR at the AP, not app-level SINR. The persistent event buffer is cleared at every tick and bounded at 10,000 events; per-patient duplicate tracking keeps at most 2,048 sequence IDs. Python AoI state uses counters and one current AoI state per patient rather than retaining the full trace.

Radio energy now scales the configured per-packet transmit energy by the actual logged ns-3 transmit power, with sampling, processing, active time, reception, and retry costs counted separately. RF/DC harvest remains a calibrated mathematical ledger using the selected geometry and ngspice lookup, not an ns-3 energy-source or hardware measurement. For a controller that changes RIS phase, the current energy summary uses a static selected phase and must not be treated as a time-resolved harvest result until phase-segmented energy integration is added.
