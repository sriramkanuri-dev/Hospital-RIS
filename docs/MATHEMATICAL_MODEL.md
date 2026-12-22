# Channel, network and freshness model

Let `λ = c/f`. A narrowband free-space leg at distance `d` is
`λ/(4πd) exp(-j2πd/λ)`. Distances are floored at one wavelength in the
path primitive. Material intersections independently multiply field amplitude by
`10^(-A_dB/20)`. The RIS coefficient is a coherent sum over the physical
element positions. For element n, the product of transmitter and receiver
legs is scaled by reflection magnitude, square-root incidence and emergence
cosines and element area relative to the isotropic effective aperture.
The outgoing leg is stored with the receiver convention that gives
`h_rx^H Θ h_tx`. With direct propagation enabled,
`h_eff = h_direct + h_reflected`. Geometric phase is recomputed at each
frequency. Both bands use the same per-element quantized state in an interval.

In the model, the candidate codebook contains the flat state and up to eight
quantized focusing targets from each of the communication and charging
links. An inactive or incorrectly oriented face receives no modeled
reflection. The passive normalization bounds the modeled sum of receiver
powers from reflected links by the input EIRP. These numerical bounds do
not establish measured panel efficiency or constitute an electromagnetic
scattering model. The stochastic uplink multiplies the static field by a
unit-mean-power Rician factor and an optional lognormal power factor.

Communication uses 2.4 GHz, 20 MHz and a 7 dB receiver noise figure by
default. Thermal noise is `kTB F` at 290 K. Signal power is
`P_tx |h_eff|²`. Interference includes charging leakage and previous-slot
inter-ward traffic activity. The simulator computes `SINR = signal/(I+N)`,
`B log2(1+SINR)` for Shannon capacity, and an uncoded BPSK packet-success
proxy based on SINR and payload length. These are distinct from ns-3 Wi-Fi
throughput and hardware measurements.

Payload allocation starts with nonnegative weights and a feasible minimum-rate
share, then redistributes remaining budget proportional to weights under
patient, AP and ward caps. Queue occupancy, freshness, channel quality and
past service shape the heuristic weights. Approximate airtime is the assigned
payload rate divided by 20% of Shannon capacity, with the ward sum bounded
by its communication duty. No Wi-Fi OFDMA resource units are simulated in
Python. Goodput counts delivered payload bits. Retry spending is recorded
even when delivery fails.

The server accepts a generation timestamp only when it advances the latest
valid update. Before the first delivery, the age clock starts at patient
admission, which is a modeling convention. Delivery is modeled at interval
end in Python. The continuous AoI integral between receptions uses the
trapezoid of the linear age trajectory before applying the reception jump.
The hospital’s objective averages interval age weighted by current priority.
Critical, moderate and normal targets are 2, 4 and 8 seconds by default.
These are synthetic research targets.

Custom codebooks can supply `phase_codebook` through the radio JSON settings.
Each of at most 17 rows lists one integer phase index per element, in the
range from zero through `2^phase_bits - 1`. That row still applies to both bands.
