# Practical RIS–RF harvesting hardware plan

## Evidence boundary

This is a bench and site-survey plan, not a claim of built hardware. Current results are Python propagation/model output, ns-3 packet simulation, and ngspice rectifier simulation. No hospital RF exposure, RIS panel, rectenna, sensor, battery-aging, or clinical measurement has been performed.

## Candidate 512-element panel geometry

- One passive panel per ward; 512 cells arranged on a 23 × 23 lattice with unused positions omitted.
- Nominal center spacing: 0.050 m; at 2.4 GHz, wavelength is 0.1249 m and spacing is approximately 0.40 λ. This is below λ/2 and avoids the most obvious grating-lobe spacing issue in a broadside array, but finite-aperture, polarization, coupling, and scan-angle effects still require measurement.
- Mechanical envelope: 1.20 m × 1.20 m; modeled element positions span about 1.10 m between outer cell centers.
- 2-bit phase control gives four nominal phase states (90° steps). Measure each cell's complex reflection coefficient versus phase state, incidence angle, polarization, and frequency. Do not substitute ideal phase states for measured errors in final claims.
- Each ward retains one dedicated charging antenna and one shared RIS. Do not add active amplification or a second panel.

A conventional far-field screening distance is R_FF ≈ 2D²/λ. For D = 1.2 m this is about 23.1 m at 2.4 GHz and 55.7 m at 5.8 GHz. Typical in-ward paths can fall inside these ranges. The simulator uses spherical distances per element, which is a near-field-capable geometric phase model, but it omits mutual coupling, surface impedance, edge currents, controller wiring, amplitude/phase coupling, measured element patterns, and frequency-dependent unit-cell response. The 5.8 GHz charging result must be calibrated independently; a single phase state cannot be assumed optimal at both bands.

## Minimum component classes (select only after procurement/regulatory review)

| Subsystem | Required characteristics | Bench evidence to collect |
|---|---|---|
| RIS unit cell and panel | Passive reflective cell, 2-bit or better controllable phase, 2.4 GHz characterization; separate characterized response at charging band if dual-band operation is proposed | Complex S11 by state/frequency/angle, panel aperture efficiency, phase error, polarization response, switching time, thermal drift |
| Controller | Low-voltage MCU/FPGA, one phase word per element, ward-synchronized state update, watchdog and failsafe fixed state | State-write errors, update latency, power draw, phase-state readback |
| Communication radios | 2.4 GHz Wi-Fi APs and sensor nodes with controllable transmit power and timestamped sequence IDs | Conducted power, EVM, packet retries, receiver sensitivity, packet timestamps |
| Charging source/antenna | One fixed-frequency source and one dedicated antenna per ward; output constrained to approved EIRP and duty cycle | Calibrated forward/reflected power, antenna pattern, EIRP, emissions and exposure survey |
| Rectenna | 5.8 GHz antenna, matching network, Schottky diode, filter, PMU; one per bed | Available RF at terminals, DC voltage/current versus RF input, startup threshold, efficiency and load dependence |
| Sensor power system | 32 J usable design capacity as simulated baseline; cell protection and coulomb counter | Capacity, voltage curve, pulse resistance, sleep/active current, temperature and aging |
| Infrastructure backup | Separate UPS/generator for APs, switches, server, RIS controls and chargers | Real load curves, switchover time, runtime, fuel/UPS capacity and priority shedding |

These are device classes, not selected part numbers. Obtain vendor S-parameters and power curves before choosing specific components.

## Bench setup and measurement sequence

1. **RF safety and instrumentation:** obtain institutional RF-safety approval; use a shielded enclosure or controlled access RF room, calibrated spectrum analyzer, VNA, power meter, directional coupler, attenuators, and calibrated E/H-field probes. Verify analyzer and probe calibration dates.
2. **RIS characterization:** measure every state of a representative cell and then a panel coupon in an anechoic/chamber setup. Sweep 2.4 GHz communication channels and the chosen charging frequency. Measure phase/amplitude error, scan-angle degradation, polarization, insertion/reflection loss, mutual coupling, and heating. Log exact firmware/bitstream and panel serial number.
3. **Propagation:** measure direct and RIS-assisted complex channel/S-parameter response for sensor–RIS–AP paths across multiple distances and angles. Include blocked/direct-only/reflected-only/combined cases. Use a near-field scanner for distances below the far-field screening range; compare measured spherical-wave phase with the simulator.
4. **Packet validation:** replay the exact 110-node packet schedule first on a wired/attenuator setup, then over Wi-Fi with one AP per test network. Capture source generation, AP reception, server receipt, sequence number, retry count, and server AoI at microsecond or better synchronized timestamps. Do not infer packet reliability from Shannon capacity.
5. **Rectenna:** sweep calibrated RF power at the antenna reference plane, with dense samples around the simulated 0.5783 mW sensitivity and ngspice calibration range. Record DC load curves and cold start; test matching/diode variants. Report P_DC/P_RF with instrument uncertainty and distinguish available antenna power from generator power.
6. **Battery and energy:** characterize sensors on a source meter/current analyzer for sleep, sensing, processing, transmit, retries and buffer writes. Measure battery usable energy across temperature/aging. Integrate net battery joules over at least six hours. Harvested energy may be counted only from measured rectenna DC entering the PMU after PMU/charge losses.
7. **Exposure and coexistence:** measure field strength and spectral emissions at occupied locations under maximum permitted duty cycle. Perform adjacent-channel leakage and channel coexistence tests. Stop if measured exposure or emissions exceed approved limits.

## Acceptance and reporting

- Preserve the 110-bed topology and one passive RIS/one dedicated charger per ward, one sensor/battery/rectenna per bed.
- Publish calibration files, raw traces, uncertainty budgets, panel geometry, firmware hashes, test distances, orientations, channel, bandwidth, power, ambient conditions, and independent repeat IDs.
- Keep packet PDR/AoI, RF field strength, rectenna DC conversion, and cell-energy balance as distinct metrics.
- A six-hour battery test passes only if every sensor remains above its measured minimum operating voltage for all 21,600 seconds while required updates continue. The existing 32 J simulation does not prove physical-cell runtime.
- RF neutrality passes only when the measured integrated harvested DC energy delivered to each battery is at least its measured consumption plus conversion/leakage losses, with uncertainty reported. Present modeled nW harvest versus mW sensor loads as a negative feasibility result until hardware data supports otherwise.
