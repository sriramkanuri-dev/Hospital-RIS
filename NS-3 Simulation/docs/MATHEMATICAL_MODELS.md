# Models and parameter meanings

All internal powers are watts (W), energies joules (J), time seconds (s), distances metres (m), frequency hertz (Hz), bandwidth hertz, and rates bit/s. dBm is decibels relative to 1 mW.

## Topology and radio configuration

The bundled config is byte-identical to `configs/hospital_v2_selected.json` (see the hash in `FILE_INDEX.md`): 11 wards (10 general + ICU), 110 beds, 23 data APs, 11 passive shared 512-element RIS panels and 11 dedicated RF chargers. Each bed has one sensor, rectenna and battery. Communication carrier is 2.4 GHz, nominal bandwidth 20 MHz, RIS phase resolution 2 bits, element pitch 0.05 m, modeled aperture 1.20 m, and reflection coefficient 0.8. Energy carrier is 5.8 GHz. These are simulation parameters, not measured hardware properties.

The event-level matched experiment uses 1024-bit packets, fixed 0.25 s packet generation, three ward channel groups, 8 s traffic and a 0.25 s post-traffic drain, with seed 1603. The selected config's native 50 ms network control interval is retained for the Python live website; the explicit matched run overrides cadence to 250 ms for both packet engines.

## Propagation and RIS

`h_eff = h_direct + h_rx,RISᴴ Θ h_tx,RIS` where each h is a complex channel, Θ is a diagonal matrix of passive reflection coefficients and quantized phase shifts. In reflected-only mode `h_direct=0`. Received power is `P_rx=P_tx |h_eff|²` under the implementation's channel normalization. The passive constraint is `|Θ_nn|≤1`; phase selection cannot create power. Indoor loss, geometry, wall attenuation, fading and blockage follow the existing radio model.

## Link and packet metrics

`SINR_i=P_signal,i/(Σ_j P_interference,j + P_noise)`. In dB use `10 log10(SINR)`.

`C=B log₂(1+SINR)` is the ideal Shannon capacity bound in bit/s; it is not Wi-Fi throughput. `PDR=N_valid_rx/N_generated` uses actual packet-event counts. `Goodput=received payload bits / measurement time` excludes lost packets and protocol overhead. ns-3 retransmission evidence is separately reported as failed MAC attempts and final packet failures.

## Age of Information

At server time t, `AoI_i(t)=t−g_i(t)`, where g_i is the generation timestamp of the latest successfully received valid packet. A new packet only resets server AoI when it arrives and is newer than the stored generation timestamp. The time-average over horizon T is `AoĪ_i=(1/T)∫₀ᵀ AoI_i(t)dt`. Weighted AoI uses weights 1/5/10 for Normal/Moderate/Critical. Recorded-event replay integrates the piecewise-linear age trajectory between receive events, ignores stale out-of-order generations, and includes the ns-3 drain period.

## Rectenna and battery

ngspice-calibrated conversion is `P_DC=η_rect(P_RF)P_RF`, where η is an input-power-dependent lookup, not a constant peak. Stored charge is at most `P_DC Δt η_PMU η_charge`. Battery conservation is `E_next=clip(E_current+E_stored−E_sensor−E_loss,0,E_capacity)`. Sensor spend includes idle/sleep, sampling, processing, transmission, reception, retries and finite-buffer cost as configured. A battery-backed run does not prove energy neutrality. The RF link and energy ledger are model evidence; rectenna data are circuit simulation; no physical hardware measurements are included.

## Controllers

Python mode supports `fair`, `aoi`, `equal`, `edf`, `geometry`, `mahdrl`, and `mahdrl_geometry`. A learned run loads an explicit checkpoint and reports it in result metadata. ns-3 currently uses an offline phase code/AP association and cannot consume per-interval policy actions. Do not interpret paired model outputs as synchronized learning/network experiments.

## Closed-loop measurements

The epoch controller consumes measured ns-3 packet-event PDR, delay, goodput and time-integrated AoI. PHY SINR is computed at AP monitor reception as `γ = 10^((P_signal,dBm − P_noise,dBm)/10)` and reported as the arithmetic mean of linear per-frame ratios, with the number of samples. It is an aggregate radio observation, not Shannon capacity and not a patient-specific link estimate.

Per-sensor epoch energy uses packet counts from ns-3: `E_spent = P_sleep Δt + N_gen(E_sample + E_process + E_TX + E_sample-active + E_TX-active) + N_rx E_RX + N_retry-share E_retry + P_leak Δt`. Retries are allocated proportionally because current MAC tracing exports a per-run aggregate only. Modeled harvested energy is `E_store = P_rect( P_charger × G_RIS(code, patient) ) Δt × duty × η_PMU × η_charge`. Battery update is `E_next = clip(E_before + E_store − E_spent, 0, E_capacity)`. The ledger separately records energy unserved when spend exceeds available stored energy and capacity overflow when the battery is full. No negative balance is clamped into a claim of neutrality.

At a topology barrier, a dynamic configuration can replace ward/bed counts. Existing patient battery state is keyed by stable patient ID; new IDs start at configured initial charge. ns-3 starts a fresh network for the next epoch, so MAC queues and association state do not persist. This barrier model is explicit in results.
