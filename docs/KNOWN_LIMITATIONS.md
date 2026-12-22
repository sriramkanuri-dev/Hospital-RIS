# Known limitations

- The isolated simulation covers one synthetic aggregate data stream per
  bed. Sensor acquisition, algorithmic priorities and deadlines are research
  abstractions. More than one clinical data stream per bed needs a stream
  model. Simulated occupancy counts configured active bed slots.
- Static mounting candidate selection optimizes geometric separation.
  Operational AP selection and reassociation depend on modeled coverage and
  traffic. Installed-position optimization with measured building data
  remains open.
- The radio channel is narrowband with passive numerical bounds. The shared
  state assumes frequency-independent phase settings across the two bands,
  although propagation is frequency-dependent. A real dual-band surface
  needs frequency-dependent characterization, mutual coupling, panel
  radiation patterns and measured isolation.
- The Python MAC is an application payload and approximate airtime model.
  It does not reproduce Wi-Fi association, coding, channel access, RU
  allocation, receiver blocking/desensitization or a discrete wired pipeline.
  ns-3 uses fixed loss/association and a single shared Wi-Fi channel with
  a real protocol stack. The ns-3 abstraction omits the RF charger
  waveform, fading, live RIS code updates and battery effects.
- The ngspice table is for one simulated circuit and one carrier. Its
  generic diode and idealized source do not provide field efficacy bounds.
  Low-level modeled DC does not prove cold-start of a physical PMU.
- The PPO policy has smoke-test evidence only. The same-seed results cannot
  establish generalization or superiority. Legacy MAPPO is preserved
  separately and still requires a scientifically valid mapping to the
  new infrastructure to enter the head-to-head comparison. The current
  PPO does not learn explicit per-AP identity recommendations; it selects
  activation cardinality and uses the coverage ranking.
- SQLite persists configuration, experiment metadata and summary samples.
  Active patient state lives in the simulation process. Backend restart
  reloads configuration and initializes a new hospital state.
- The two websites are localhost applications. Browser security and a
  NetBird deployment have not been independently audited. These systems
  are synthetic research prototypes and are not clinically certified.

## Final study additions

- **Energy neutrality is not achieved.** The calibrated rectenna receives
  nanowatt-level power at the deployed geometry and rectifies femtowatts
  against milliwatt consumption (ratio 2e-16). The placement study
  (outputs/final-research/placement/) moves the RIS and charger beside the bed
  cluster, shrinks the ward and raises the RIS to 256 elements: harvested power
  rises by five orders of magnitude and still needs 888 kW EIRP, 2.2e5 times the
  4 W ceiling. A full 5 J battery lasts 0.6-1.2 h depending on the sampling
  workload. Results hold within the evaluated 100-125 s horizon and are
  conditional on the initial charge (docs/ENERGY_HARVESTING.md, section
  "Measured feasibility").
- **Adaptive sampling is a workload change, not a controller result.** The
  original adaptive flag was inert because it only shortened a timer that had
  already expired. The replacement samples again when the server copy is older
  than a class target and the previous sample has been delivered. It reaches
  0.390 s held-out weighted AoI at 99.98 % PDR, but it samples 0.97 times per
  patient per interval (versus 0.405), doubles the energy drain, and leaves the
  per-patient p95 at 0.50 s. It is therefore reported as a separate workload and
  is not used to rank controllers.
- **Stale-sample replacement is unreachable under backpressure.** Because the
  closed-loop rule never leaves more than one undelivered sample, the option to
  replace a queued sample with a newer one never fires; its measured effect is
  exactly zero. This is recorded as a null result rather than a feature.
- **The individual 500 ms target is met per patient on average, not per
  instant.** On independent seeds 1001-1003, reuse 4, SINR association and the
  `fair` scheduler keep every patient's time-average below 0.5 s (worst 0.463 s)
  while weighted AoI is 0.381 s. Instantaneous per-patient peaks still reach
  1.25 s, because the 0.25 s transport delay plus one missed attempt is enough to
  cross the bound. Both numbers are reported; neither replaces the other.
- **Static association plans are not adequate for the tail.** Freezing the
  commission-time AP association (static mode) gives zero handovers but a
  1.007 s worst-patient time-average, against 0.463 s with per-interval
  reassociation (dynamic mode). The dynamic plan needs about 1 000 handovers in
  200 intervals. A static plan is therefore only viable for patients that are
  not cell-edge.
- **Predictive scheduling is a measured null result.** A one-step lookahead
  using age, deadline risk and packet-success probability changes weighted AoI by
  less than 0.001 s at the operating point, because the binding constraint is
  delivery capacity, not scheduling order. The mechanism is implemented and
  reported, not claimed as an improvement.
- **Sensor-architecture sensitivity uses representative constants.** Idle
  power, transmission energy and sampling energy are model parameters, not a
  datasheet for a specific part. They show that transmission dominates the
  energy account and that an efficient radio roughly doubles battery life, but
  they do not establish a hardware design. Per-packet energy is constant in the
  model, so payload compression changes airtime and SINR but not the energy
  account.
- **The joint MAHDRL action space is small.** Sampling scale is a three-point
  multiplier and association is one of three rules per ward; continuous control
  and per-patient association are not modelled. The 500-update campaign is the
  evidence, and the matched architecture-v3 arm is its control.
- **Channel reuse is modelled as an exclusion rule.** `reuse_channels = R`
  removes inter-ward interference for wards on different channels. It does not
  model adjacent-channel leakage, unequal channel quality, or a real OFDMA
  scheduler. `R = 1` reproduces the historical single-channel model exactly.
- **Held-out power is limited.** Three independent seeds per controller give a
  between-seed standard deviation of 0.010-0.015 s for heuristic and
  demand-capped controllers in the working regime, and 0.07-0.08 s for learned
  controllers. Differences below about 0.02 s are not resolved, which is why the
  reuse-3 scheduler differences are reported as a tie rather than a ranking.
- **The new learned controller underperforms.** The architecture-v3 policy with
  an airtime-cap action, trained for 500 updates on this laptop, does not beat
  the preserved 500-update curriculum controller. The preserved checkpoint
  stays the reference model. This is reported as a negative result, not tuned
  away.
- **Ablation seeds differ from held-out seeds.** Factor ablations use seeds
  911-913 (the historical batch); held-out evaluation uses 801-803. The
  ablation is therefore a design study, not a confirmatory test.
- **Prior validation availability note is stale.** The current environment has
  ns-3 and ngspice installed. Fresh ICU iteration packet runs and a fresh
  22-point ngspice sweep are recorded in
  `outputs/final-research/icu-research/`; see the dated addendum in the final
  report. Neither is a hardware measurement.
- **The RIS codebook cache is process-global.** It is keyed only by ward
  geometry and radio parameters, so it is deterministic, but a process that
  changes those parameters mid-run would rebuild it.
- **Fairness is measured, not optimised.** Jain's index over per-patient
  delivery and the never-served fraction are reported. No controller optimises
  them directly; the priority weights are the only fairness mechanism.

## ICU iteration limitations

- The 32 J battery passed three full six-hour simulations for 110 modeled
  sensors. Minimum residual ranged 2.515–4.280 J, with all runtimes censored at
  21,600 s. This is not a validated cell safety margin or field reliability
  guarantee. The 16.67 J design failed, with 63 sensors ending below cold-start
  and severe AoI/outage degradation.
- Neither battery size is RF energy-neutral. Net battery depletion was about
  1.914 kJ over six hours in the 32 J run. Generated-packet PDR excludes packets
  never generated during battery outage, so PDR must be read alongside sensor
  availability and AoI.
- A saturated 15 s server outage stored ten ICU records without overflow, but
  residual airtime was insufficient to upload old records during the observed
  recovery. Current measurements were prioritized. Buffered data may remain
  pending until extra service capacity exists.
- The emergency-power study uses assumed component wattages and linear generator
  Wh depletion. It omits generator idle fuel consumption, measured UPS curves,
  load transients and equipment qualification.
- The four-channel 2.4 GHz plan is nominal and jurisdiction-specific. Adjacent
  channel leakage/spectral masks were not measured; channel 13 operation and
  device approvals require site-specific regulatory and equipment review.
- ICU held-out comparisons use three short simulator seeds, not a clinical
  trial or reliability qualification. The 200 ms ICU AoI target remains unmet.
- ns-3 models packet retries and load but the channel groups run separately and
  do not model adjacent-channel interference or hardware RIS switching. Fresh
  matched high-load tests reproduce about 30% PDR for reflected-only
  propagation and about 99.96% for combined direct+RIS. The historical 49.35%
  combined-path seed-1301 result is not reproduced by the current helper/binary
  (99.944%); the old source/binary hash and complete configuration are missing.
- Rectenna performance is circuit simulation only. No physical matching
  network, diode or antenna has been measured at the modeled received powers.

## Incremental event-timing and association results (2026-12-11)

- A new opt-in Python setting, `event_driven_packets`, accounts for server
  packet receipt within the control interval using modeled payload/effective
  goodput service time. On three held-out 110-bed seeds this yields 0.144 s
  weighted hospital AoI, 0.145 s ICU mean AoI and 99.980% hospital PDR. It is
  not a Wi-Fi MAC implementation or a packet-level result; default slot-end
  semantics remain available for historical comparisons.
- Balanced AP association reduced handovers 56.9% on three held-out seeds with
  0.147 s weighted AoI, 0.371 s worst-patient average AoI and 99.975% hospital
  PDR. ICU PDR was 99.948%, below the 99.99% target. Instantaneous peaks remain
  above 500 ms (fair policy mean maximum ICU peak 1.25 s).
- The fair heuristic still outperforms every evaluated saved MAHDRL checkpoint
  on AoI in the matched event-timing experiment. No new training was justified
  and no historical checkpoint was replaced.
- Geometry-selected reflected-only ns-3 PDR was 83.1–86.5% in two-seed 20 Hz
  tests under three-channel grouping. It improves over the former ~30% result
  but remains below 99%; direct-only PDR was 100%. This result is not a claim
  that reflected-only service is reliable.
- No new battery test establishes 24-hour sensor runtime. RF energy neutrality
  remains physically infeasible under the calibrated nW harvested-power and
  mW sensor-load model. Existing six-hour results are battery-supported and
  have negative energy balance.

## Final optimization continuation (2026-12-11)

- A 512-element, 1.20 m modeled RIS with minimax shared phase selection reached
  mean 99.636% reflected-only PDR on three held-out ns-3 seeds (range
  99.341–99.835%). This is evidence for the simulated configuration, not a
  general or hardware reliability claim. It needs longer runs, additional ward
  geometry/orientation/blockage cases, phase error and near-field validation.
  The panel is substantially larger than the original 64-element design.
- Under a matched event-model workload, Python reflected-only PDR was 96.477%,
  while ns-3 was 86.562%; the combined/direct packet path was 100% in ns-3.
  Python's effective-goodput abstraction omits MAC contention/retries. Their
  AoI estimators differ and must not be interpreted as like-for-like.
- A 50 ms event-model controller interval improved mean AoI but instantaneous
  peaks still reached 0.983–1.283 s. The 99.99% ICU PDR and 500 ms
  instantaneous-peak objectives remain unmet in the tested batch.
- Fresh 32 J six-hour seed 704 survived 21,600 s for all 110 modeled sensors,
  but had −1.815 kJ aggregate net battery change. This is battery support, not
  RF neutrality. The infrastructure generator/power values are modeled
  assumptions.
- Fresh ngspice: 22/22 simulated calibration points, 14.74% peak at +10 dBm
  and 0.5783 mW fitted sensitivity. Circuit simulation is not rectenna
  hardware measurement.
- Full topology lifecycle test verifies software-level dynamic add/remove/state
  preservation and static-mode rejection; it does not demonstrate zero-downtime
  physical reconfiguration.

## 2026-12-11 final optimization addendum (512-element RIS)

The final matched AP-association comparison uses the unchanged 110-bed topology and traffic, 512-element modeled RIS, three independent held-out seeds (2303–2305), and 600 seconds per seed. The selected balanced policy with 3 dB handover hysteresis and 2-second minimum AP residence delivered 89,966/89,966 ICU packets; pooled Wilson 95% interval 99.9957–100%. Hospital delivery was 950,075/950,082 (99.99926%). Mean priority-weighted hospital AoI was 109.1 ms, ICU time-average AoI 134.6 ms, worst-patient average 143.7 ms, and deadline violations 0%. Maximum ICU instantaneous peak across the three seeds was 850.1 ms, so the toward-500 ms peak objective is not met.

On those same held-out seeds, the SINR association reference produced 11,223 mean AP handovers per 600-second run; the selected 3 dB/2-second policy produced 4,564, a 59.3% reduction. Its pooled ICU PDR confidence lower bound remains above 99.99%. A separate 5 dB/2-second candidate reduced handovers 78.1% but had a maximum ICU peak of 800.1 ms and slightly worse AoI means; it is retained as an alternative, not selected. Packet Wilson intervals assume independent packet outcomes and may be overconfident under temporally correlated errors; the independent unit count is three seeds.

The held-out Python event-model reliability results therefore support the ICU PDR, hospital PDR, time-average AoI and handover goals for this tested configuration, but not the maximum instantaneous ICU AoI goal. These are simulator results, not clinical or hardware validation.

A separate paired Python/ns-3 packet timestamp experiment matched generation phases for 3,520 packets per simulator (mean absolute generation-time difference 4.30 ms, maximum 9.38 ms). Python delivered 3,506/3,520 (99.602%); ns-3 received 3,515/3,520 (99.858%). Successful generation-to-server age was 54.1 ms mean / 100.1 ms p99 in Python and 0.65 ms mean / 8.65 ms p99 in ns-3; ns-3 recorded 516 failed MAC attempts and 25 final losses. Generation timing is aligned, but end-to-end protocol models are not equivalent: Python uses effective-goodput service timing while ns-3 includes Wi-Fi contention and retries.

The 512-element 1.20 m RIS remains a modeled aperture. At 2.4 GHz the 0.05 m pitch is about 0.40 wavelengths; a far-field screening distance is approximately 23 m. The simulator does not validate near-field coupling, mutual coupling, measured element amplitude/phase response, or physical phase error. No physical RF hardware measurements were performed. The existing 32 J six-hour test remains the prior battery-supported outage result with approximately −1.815 kJ aggregate net energy; it does not establish energy neutrality or validate six-hour operation under the new 512-element configuration.

No new MAHDRL candidate was trained because held-out comparisons continued to favor the fair heuristic; the best historical checkpoint is preserved. Experiment outputs and exact configs are under `outputs/final-research/optimization-20261211/`; see the per-seed JSON and `icu-handover3-512-heldout/matched-summary.json`.


### Selected-configuration six-hour power outage

A fresh 21,600-second seed-705 simulation used the selected 512-element RIS configuration, 32 J initial battery capacity, 110 sensors and modeled generator-backed infrastructure (974 W assumed load). All 110 sensors remained above cold start; minimum/mean/maximum backup times were all right-censored at six hours. Minimum remaining cell energy was 19.317 J and mean remaining energy 19.460 J. Weighted AoI was 0.250 s and generated-packet PDR 100% in this outage run. Aggregate net battery energy was −1,379.372 J, so continuous RF energy neutrality remains unmet. This outage protocol uses its own 0.25 s sampling and four-channel settings; it is not the 50 ms held-out communication benchmark and does not claim survival without powered infrastructure.

Battery graph: `outputs/final-research/figures/battery-six-hour-ris512-seed705.png`; raw per-minute CSV and final JSON are in `outputs/final-research/optimization-20261211/outage-6h-32j-ris512-seed705/`.

## 2026-12-11 refreshed optimization limits

A development-seed ICU-only handover override reduced maximum observed AoI in the short study, but its 600 s held-out peak was 500.074 ms, slightly above the strict 500 ms target. It also raised hospital handovers to 7,968 per 600 s compared with 4,564 for the selected balanced controller, so it cannot replace the selected controller while preserving the previous handover result. It was retained only as an evaluated candidate, not selected.

The legacy 59.3% handover reduction comparison's SINR arm used 1.5 dB / 1 s global hysteresis/residence, while the selected balanced arm used 3 dB / 2 s. A fresh exact selected-settings SINR reference averaged 5,280 handovers versus 4,564 selected-balanced handovers over the same three held-out 600 s seeds (13.57% reduction). Thus ≥50% handover reduction is baseline-sensitive and not a universal association gain. The ICU-tail candidate averaged 7,968 handovers and did not improve that exact-control result.

The latest energy diagnostic remains a model/table lookup, not measured hardware: with the energy module's default 64-element geometry, it estimates 4.94 fW average DC at the rectenna operating point versus 0.345 mW consumption and negative battery balance. This default-geometry study must not be presented as the selected 512-element configuration's new harvested power. RF energy neutrality remains unmet.

The prior full test run's 14 warnings are Matplotlib/PyParsing API deprecations, not test failures. See `docs/TEST_WARNING_REPORT.md`; warnings were not suppressed.
