# Final research report: priority-weighted information freshness in an RF-powered hospital ward network with passive RIS

**Study period:** December 2026
**Branch:** `scalable-hospital-v2`
**Artifacts:** `outputs/final-research/`
**Status:** research prototype; all patient data and priorities are synthetic

**Latest selected-configuration result (11 December 2026):** The 110-bed 512-element modeled RIS configuration with balanced AP association, 3 dB hysteresis and 2 s residence achieved 109.1 ms weighted AoI, 134.6 ms ICU mean AoI, 143.7 ms worst-patient average AoI, 100% observed ICU PDR (89,966/89,966; pooled Wilson 95% lower bound 99.9957%), 99.99926% hospital PDR, zero deadline violations, and 59.3% fewer handovers on three held-out 600 s runs. The maximum ICU instantaneous peak was 850.1 ms, so the 500 ms objective remains unmet. A selected-configuration 32 J six-hour power-outage simulation kept all 110 sensors active but had −1,379.372 J aggregate net battery energy; this is battery-backed operation, not RF energy neutrality. All evidence is simulation/circuit simulation, not physical hardware or clinical validation.

---

## Abstract

This report consolidates the hospital ward study into a single reproducible
artifact. The mandatory deployment is one passive reconfigurable intelligent
surface (RIS) and one dedicated radio-frequency charger per ward, one
rectenna–battery–sensor chain per bed, and data-carrying access points that are
independent of the energy infrastructure. The primary objective is the
priority-weighted time-average age of information (AoI) at the server, with
critical, moderate and normal patients weighted 10, 5 and 1.

Four changes to the shared simulator were implemented, measured and ablated,
and one of them dominates every other effect in the study:

1. **Inter-ward channel reuse.** Giving ward *w* the radio channel
   `(w − 1) mod R` with `R = 3` removes most inter-ward co-channel interference.
   In scenario C (10 wards, 100 beds, 3 seeds, 200 intervals) weighted AoI falls
   from **3.67 s to 0.54 s** and packet delivery rises from **66 % to 99 %** for
   the same AoI scheduler, and the effect is reproduced by every scheduler that
   was tested.
2. **Demand-capped AoI scheduling.** With all wards on one channel, allowing at
   most one packet attempt per patient per interval removes the
   interference–airtime feedback loop: weighted AoI drops from **3.67 s to
   0.59 s**, deadline violations from **16.9 % to 0.09 %**, and the fraction of
   never-served patients from **1.3 % to 0**. With reuse 3 the same scheduler is
   neutral, because interference is no longer the binding constraint.
3. **Passive RIS codebook selection.** A mean-log coverage objective on a
   targeted, phase-aligned codebook is the best of four objectives. A greedy
   submodular codebook is measurably worse (0.550 s vs 0.536 s), and objectives
   that reward raw or thresholded gain (sum, success) are harmful (3.0 s and
   5.8 s).
4. **Closed-loop sampling.** The shipped "adaptive" sampler was inert: it only
   shortened a timer that had already expired. It is replaced by a queue-aware
   trigger that samples again once the server copy is older than a per-class
   target *and* the previous sample has been delivered. On held-out seeds this
   lowers weighted AoI from **0.539 s to 0.390 s** at **99.98 % PDR** and zero
   deadline violations, at roughly **double the energy cost**. Backpressure, not
   the age trigger, is what protects delivery.

The individual-stream tail is addressed in the same framework. The cohort
average had hidden beds that stay old because they are attached to a weak access
point. With reuse 4, SINR-based association and a fairness-aware scheduler, the
worst patient's time-average AoI falls to **0.463 s** while weighted AoI stays at
**0.381 s** and PDR at **100 %** on independent seeds 1001–1003. Dynamic
reassociation is what achieves it: a static association plan leaves the same
seed set at **1.007 s** worst-patient mean. Instantaneous peaks still reach
1.25 s, so the 0.5 s bound is met for every patient's time average, not for every
instant.

The same iteration closed a physical question. Re-siting the RIS and charger
beside the beds, shrinking the ward and raising the RIS to 256 elements is worth
five orders of magnitude of harvested power, yet the best measured geometry still
needs **888 kW EIRP** — still 2 × 10⁵ times the ceiling. A sensor-architecture
sensitivity study shows the same thing from the other side: an efficient radio
and a low-energy sampling front end triple battery life at unchanged freshness,
but the required harvested power stays at 0.7–3.4 mW against 2.5 nW, so no
sensor design in this family makes the deployment energy neutral.

The RF energy analysis is a negative result that must be reported plainly.
At the modelled geometry (1.19 m charger-to-RIS, 15.2 m RIS-to-rectenna) the
calibrated rectenna receives **5.2 nW** per bed for a 1 W EIRP charger and
rectifies **4.9 fW**, against sensor consumption of **2.1 mW** — a
harvest-to-consumption ratio of **2 × 10⁻¹⁶**. Energy neutrality would require
about **48 MW EIRP**, seven orders of magnitude above the 4 W unlicensed
ceiling. Every result in this report is therefore conditional on the initial
battery charge (5 J, 0.7–1.0 h of operation depending on the consumption
accounting), and the network is not energy-neutral. This is a property of far-field RF power transfer at these
distances and rectenna sensitivities, not of the controller.

Both external validations were re-run fresh rather than cited from the
historical output. ns-3 3.44 reproduces the six historical runs exactly, and
ngspice 47 re-runs the 22-point rectenna sweep with every point passing and
14.74 % peak simulated efficiency at 10 dBm.

A joint-control policy (architecture v4) was trained for 500 updates per arm
with sampling rate and AP association added to the action space. It beats its
matched architecture-v3 control by 0.16 s (0.407 s against 0.567 s) but does not
beat the preserved curriculum controller (0.392 s) and misses the individual
tail (0.727 s). The run is also unstable between the validation-selected and
update-500 checkpoints. The deployment recommendation therefore stays with the
heuristic configuration in section 12, and the learned result is kept as a
documented research outcome.

All experiments run on CPU with a fixed simulator shared by training,
evaluation and the two localhost websites. Held-out seeds are never used for
selection. The best previously trained controller is preserved and compared
unchanged.

---

## 1. Scope and mandatory topology

| Element | Rule enforced in code |
|---|---|
| Passive RIS | exactly one per ward; phase-only; never a router or amplifier |
| RF charger | exactly one per ward, dedicated to that ward's energy plane |
| Beds | one sensor, one rectenna, one PMU and one battery per bed |
| Access points | data only; `AP_count = max(1, ceil(beds / 7))`; installed, active and candidate sets distinguished |
| RIS configuration | one shared phase code per ward per interval |
| Priorities | exogenous, dynamic, never set by the learning agent |
| AoI | computed at the server from the latest valid generation timestamp |

The topology is generated by `wardrl/hospital/topology.py` and verified by the
test suite (`tests/test_hospital.py::test_ap_counts`). Static and dynamic
planning modes share patient identity: adding or removing a bed, ward or AP
preserves the battery and AoI state of unaffected patients.

The weighted AoI reported everywhere is

```
AoI_w(t) = Σ_b w_{p(b)} · (t − G_b(t)) / Σ_b w_{p(b)}
```

with `w = (1, 5, 10)` for normal, moderate and critical patients. The
theoretical floor at zero delivery delay is 0.297 s for the default priority mix
(critical 0.125 s, moderate 0.375 s, normal 0.75 s, because sampling intervals
are 0.25 s, 0.75 s and 1.5 s). The best measured result, 0.529 s, is 1.8× that
floor and is dominated by the sampling interval of normal-priority patients,
not by delivery delay.

---

## 2. What was added in this iteration

All additions are backward compatible and default-off or default-identical, so
the historical simulator, configurations, output directories and checkpoint
formats remain loadable. Reproducing the preserved 500-update curriculum
checkpoint on scenario C gives 0.616 / 0.667 / 0.756 s weighted AoI on seeds
911 / 912 / 913 — exactly the recorded historical values — which is the
regression test for the environment itself.

| Addition | Where | Default | Effect |
|---|---|---|---|
| `SimulationConfig.reuse_channels` | `sim.py` | 1 (historical, all wards co-channel) | partitions wards onto `R` channels |
| `SimulationConfig.max_attempts_per_interval` | `sim.py` | 8 | caps intra-interval retries |
| `SimulationConfig.adaptive_age_target_s`, `adaptive_sampling_min_s` | `sim.py` | 0.40/0.35/0.30 s, 0.30/0.20/0.15 s | per-class age trigger and cooldown (inactive while `adaptive_sampling` is off) |
| `SimulationConfig.adaptive_backpressure`, `adaptive_stale_replacement` | `sim.py` | off | closed-loop sampling and unsent-sample replacement |
| `SimulationConfig.reliability_exponent` | `sim.py` | 0.5 | shape of the `aoi_reliability` priority |
| `RadioConfig.codebook_mode` | `radio.py` | `targeted` | targeted phase alignment vs greedy submodular design |
| `RadioConfig.code_objective` | `radio.py` | `meanlog` | selection objective for the passive code |
| `"aoi_reliability"`, `"aoi_sparse"` policies | `sim.py` | off unless requested | reliability- and demand-capped scheduling |
| `WardAction.max_packets` | `sim.py` | `None` | learned airtime-cap action |
| `WardAction.patient_weights`, `ap_limit` | already present | - | unchanged |
| Snapshot fields | `sim.py` | - | `reuse_channels`, `ward_channels`, `priority_metrics` |
| Per-patient benchmark rows | `benchmark.py` | - | fairness and starvation analysis |
| `energy_analysis.py`, `rectenna_validation.py` | new modules | - | feasibility and calibration evidence |
| `ablation.py`, `final_evaluation.py` | new modules | - | factor sweeps and held-out statistics |
| `sampling_analysis.py`, `placement_analysis.py` | new modules | - | sampling-workload matrix and charger/RIS placement evidence |
| Benchmark instrumentation | `benchmark.py` | - | harvested RF/DC power, delivery delay, queue and discard rates |
| `train.py --packet-options` | `train.py` | 0 (architecture v2) | opt-in architecture v3 with airtime action |
| `"fair"`, `"predictive"` policies | `sim.py` | off unless requested | individual-AoI backstop and one-step lookahead |
| `SimulationConfig.patient_aoi_target_s` | `sim.py` | `None` | individual fairness cap used by `fair` |
| `SimulationConfig.sampling_scale` | `sim.py` | 1.0 | global freshness/battery multiplier |
| `SimulationConfig.association_mode` | `sim.py` | `balanced` | fixed AP association rule (`balanced`, `sinr`, `sticky`) |
| Static hospital mode | `sim.py` | dynamic | static keeps the commissioned association plan; dynamic reassociates |
| `WardAction.sampling_scale`, `association_mode` | `sim.py` | 1.0, `None` | joint-control action fields |
| `HierarchicalPolicy(joint_control=True)` | `learning.py` | off | architecture v4: joint sampling, association, RIS, charger, airtime |
| `train.py --joint-control`, `--adaptive-workload` | `train.py` | off | joint-control campaign flags |
| `tail_analysis.py` | new module | - | individual-stream, association, mode and energy Pareto study |
| `presets.py` | new module | - | the measured closed-loop configuration as a named preset |
| `SimulationConfig.sleep_w`, `active_w`, `duty_cycling`, `sample_active_s`, `tx_active_extra_s` | `sim.py` | historical always-on draw | ultra-low-power sensor power states |
| `SimulationConfig.tx_power_control`, `tx_target_sinr` | `sim.py` | off | transmission power control that also lowers the effective SINR |
| `SimulationConfig.handover_hysteresis_db`, `min_residence_s`, `handover_penalty` | `sim.py` | 0 / 0 / 0 (off) | handover reduction controls |
| `Patient.steady_peak_aoi_s` | `sim.py` | - | peak AoI after a 2 s cold-start exclusion |
| `train.py --learning-rate`, `--entropy-coef`, `--reward-norm`, `--max-grad-norm` | `train.py` | historical values | optimisation-stability controls |
| `battery_study.py` | new module | - | capacity, duty-cycle and 24 h evidence |
| `handover_study.py` | new module | - | hysteresis/residence/penalty sweep and held-out selection |
| `spectrum_study.py` | new module | - | channel-count and regulatory feasibility |
| `topology_lifecycle.py` | new module | - | live add/remove under static and dynamic modes |
| `scripts/ns3_matched.py` | new script | - | matched ns-3 propagation × channel matrix |
| `ns3_validate.py --channels` | `ns3_validate.py` | 0 (historical single channel) | one isolated ns-3 instance per channel group |

The RIS codebook has a module-level geometry cache. It is keyed by ward geometry
and radio parameters only, so it is deterministic and does not carry state
between runs; this is recorded here for reproducibility.

---

## 3. Experimental protocol

- **One simulation, three consumers.** Training, evaluation and both websites
  import `wardrl/hospital/sim.py`. There is no separate evaluation model.
- **Seeds.** Ablations use seeds 911–913 to match the historical experiment
  batch. Held-out evaluation uses seeds 801–803, which were never used for
  hyper-parameter or controller selection.
- **Horizon.** Ablations 200 intervals (50 s), held-out evaluation 400
  intervals (100 s) in scenario C, 200 intervals in the other scenarios.
- **Statistics.** 95 % bootstrap confidence intervals (10 000 resamples) over
  seeds; paired bootstrap for controller differences on matched seeds.
- **Fairness.** Jain's index over per-patient delivery ratio, plus the fraction
  of patients that never delivered a packet.
- **Targets.** Weighted time-average AoI < 400 ms primary, every individual
  patient stream < 500 ms, PDR > 99 %, deadline violations < 1 %. During the
  study a 500 ms weighted-AoI variant of the first target was also tracked, and
  both thresholds are reported so the earlier and the current target can be
  read from the same tables. These are research objectives; the report states
  exactly which are met and under which sampling workload.
- **Evidence classes.** Model, circuit simulation, packet simulation and
  hardware measurement are reported separately and never merged.

---

## 4. Channel reuse is the dominant lever

`reuse_channels = R` assigns ward *w* to channel `(w − 1) mod R`. Charging and
sensor interference are summed only over wards that share a channel, so `R = 1`
reproduces the historical single-channel model exactly. The scenario C
ablations (10 wards, 100 beds, 3 seeds, 200 intervals, otherwise identical
traffic) are:

| Reuse | AoI across AoI-aware and non-AoI schedulers (s) | PDR range | Interpretation |
|---|---|---|---|
| 1 | 3.39 – 4.85 (3.67 for `aoi`) | 0.63 – 0.67 | co-channel interference dominates |
| 2 | 0.531 – 0.540 | 0.975 – 0.987 | interference largely removed |
| 3 | 0.529 – 0.538 | 0.979 – 0.990 | residual effect only |

Under reuse 1 the demand-capped scheduler is the exception and reaches 0.59 s
(section 5); the range above is for schedulers without the demand cap.

![Weighted AoI and packet delivery versus inter-ward reuse factor, for five schedulers](fig-reuse-scheduler-interaction.png)

Two things are worth stating precisely.

First, at reuse 1 the *scheduler* is decisive: plain AoI-priority scheduling
achieves 3.67 s while demand-capped scheduling achieves 0.59 s. At reuse 3 every
scheduler, including uniform random allocation, lands within 2 % of the best.
The control problem is only hard when the wards share a channel.

Second, reuse 2 captures almost all of the benefit. This matters practically:
it needs two radio channels rather than three, and it is the configuration to
prefer when spectrum is scarce.

The mechanism is visible in the interference term of the simulator
(`outputs/final-research/channel/channel-evidence.json`, scenario C, 3 seeds,
200 intervals). With one shared channel the median inter-ward interference at a
serving AP is **4.45 × 10⁻¹² W**, about eleven times the **4.01 × 10⁻¹³ W**
noise floor; the fifth-percentile SINR among transmitting links is **−4.5 dB**
and the mean BPSK packet success probability is **0.41**. Under reuse 3 the
median interference falls to **1.85 × 10⁻¹⁴ W** (below the noise floor), the
fifth-percentile SINR rises to **7.5 dB** and mean success to **0.95**. Reuse 2
is already at 7.1 dB and 0.94, which is why it captures almost all of the gain.

A cautionary ablation: increasing the ward rate budget fourfold at reuse 1 makes
results markedly worse (weighted AoI 9.13 s ± 1.40, PDR 35 %), because more
airtime creates more interference, which creates more retransmissions. The
environment has a genuine congestion-collapse regime, and faster transmission is
not automatically better.

![Aggregate AoI by reuse factor for each scheduler](fig-reuse-factor.png)

---

## 5. Scheduling under a shared channel

`aoi_sparse` (and its sibling `edf`, which is identical in this build because
both cap demand identically) allocates at most one packet attempt per patient
per interval. Nothing else differs. At reuse 1, in scenario C over 400
intervals:

| Policy | Weighted AoI (s) | PDR | Violations | Critical AoI (s) | Starved patients |
|---|---|---|---|---|---|
| `aoi_sparse` / `edf` | **0.597 – 0.620** | **0.894 – 0.921** | **0.09 – 0.24 %** | 0.33 – 0.36 | 0 % |
| `static_priority` | 4.73 – 8.68 | 0.59 – 0.67 | 17.6 – 22.9 % | 6.1 – 20.6 | 0 – 1 % |
| `aoi` (unmodified) | 7.74 – 10.90 | 0.54 – 0.59 | 22.8 – 27.4 % | 15.8 – 24.6 | 0 – 1 % |

The reason is not subtle: an AoI scheduler that keeps granting airtime to the
oldest patient maximises that patient's rate, which lengthens the interval it
occupies, which raises interference for every other patient, which increases
retransmissions. The system settles into a state where most packets fail. The
demand cap breaks the loop by bounding the duty cycle per patient.

The intra-interval attempt cap is inert under this policy: caps of 1, 2, 4, 8
and 16 attempts produce bit-identical results, because the per-interval credit
ceiling (`packet_bits − 1`) already limits every patient to one packet. This is
reported as a negative ablation: the mechanism is the demand cap, not the retry
cap.

![Intra-interval attempt cap ablation](fig-attempt-cap.png)

---

## 6. Passive RIS codebook and objective

The RIS reflects the incident charger and sensor wavefronts with a quantised
phase profile. The codebook contains a broadside code and phase-aligned
candidates; the selection objective determines which single code all patients in
a ward share for the interval.

| Objective | Weighted AoI (s) | PDR | Comment |
|---|---|---|---|
| `meanlog` (targeted codebook) | **0.5358 ± 0.0081** | 0.9896 | best; maximises geometric mean of per-bed gain |
| `minimax` (worst decile) | 0.5502 ± 0.0075 | 0.9798 | more even, slightly worse average |
| greedy submodular codebook, mean-log | 0.5502 ± 0.0075 | 0.9798 | fewer distinct codes, worse coverage |
| `sum` (arithmetic mean gain) | 3.0214 ± 0.6180 | 0.5499 | concentrates on the strongest beds |
| `success` (thresholded count) | 5.8282 ± 0.4910 | 0.6646 | plateaus; ignores margin |

![Codebook objective and construction ablations](fig-code-objective.png)

![Codebook construction: targeted against greedy submodular](fig-codebook-mode.png)

The arithmetic-mean objective fails because it can improve the mean by
sacrificing beds in deep shadow: those beds then dominate the tail of the AoI
distribution. The mean-log objective, which is what a proportional-fair
scheduler maximises, keeps every bed above its own noise-limited operating
point. Maximising the *count* of beds above a threshold (`success`) is the
worst option, because once a bed crosses the threshold there is no gradient
left to improve it.

The greedy submodular construction is theoretically attractive — mean-log
coverage is monotone submodular and greedy selection is (1 − 1/e)-optimal — but
the theoretical bound is loose at this geometry and the targeted codebook wins
by 2.7 %. Both are retained and selectable.

Per-patient minimum rate has a small, consistent effect: raising it from 250 to
4200 bit/s improves weighted AoI from 0.5358 to 0.5291 s and PDR from 0.9896 to
0.9901 (reuse 3). Increasing it further is neutral.

![Per-patient minimum rate](fig-min-rate.png)

---

## 7. Held-out controller comparison

Two channel regimes are evaluated with identical traffic, seeds, geometry and
energy model: reuse 1 (the historical single co-channel deployment, directly
comparable with the preserved checkpoints) and reuse 3 (the proposed
deployment). Seeds 801–803 were never used for training or selection.

Controller names have the following meaning. `random`, `round_robin`, `equal`,
`static_priority`, `edf` and `aoi` are the schedulers in `sim.py`. `geometry`
uses the geometry coverage RIS code and the default AoI scheduler.
`aoi_sparse` adds the one-packet-per-interval demand cap. `previous_*` are the
preserved earlier checkpoints, loaded unchanged. `guided-s321/322` and
`control-s323` are the new architecture-v3 arms trained in this iteration.
A suffix `_geometry` keeps the checkpoint's policy but overrides only the RIS
code with the channel's geometry code, which isolates the RIS decision from the
scheduling decision; those rows are therefore not end-to-end learned
controllers and must not be read as such.

<!-- generated:controller-tables:start -->
At reuse 1 the best heuristic controller is `aoi_sparse` at 0.605 s weighted AoI. 2 other controller(s) have a confidence interval that overlaps its upper bound: `edf`, `round_robin`.

At reuse 3 the best heuristic controller is `equal` at 0.534 s, and the worst is `round_robin` at 0.540 s. The heuristic spread is 1.1% of the best value, which is why the scheduler ranking is not claimed at this reuse factor. Learned controllers that do worse are discussed in section 12.

### Held-out comparison, reuse factor 1

Protocol: scenario C, seeds [801, 802, 803], 400 intervals, network `{"reuse_channels": 1, "min_patient_rate_bps": 4200.0}`. Source `outputs/final-research/evaluation/summary-reuse1.json`.

| Controller | Family | Weighted AoI (s) [95% CI] | PDR (%) [95% CI] | Violations (%) [95% CI] | Critical AoI (s) | Normal AoI (s) | p95 AoI (s) | Jain | Starved | Paired Δ AoI vs `geometry` |
|---|---|---|---|---|---|---|---|---|---|---|
| control-s323_geometry | learned | 0.604 [0.597, 0.619] | 91.11 [89.45, 92.14] | 0.154 [0.095, 0.237] | 0.345 [0.333, 0.359] | 0.977 [0.963, 0.988] | 1.500 [1.500, 1.500] | 0.978 | 0.000 | -9.0600 [-10.3079, -7.1410] |
| aoi_sparse | heuristic | 0.605 [0.597, 0.620] | 91.05 [89.36, 92.10] | 0.158 [0.095, 0.237] | 0.345 [0.333, 0.359] | 0.977 [0.963, 0.988] | 1.500 [1.500, 1.500] | 0.978 | 0.000 | -9.0593 [-10.3074, -7.1407] |
| edf | heuristic | 0.605 [0.597, 0.620] | 91.05 [89.36, 92.10] | 0.158 [0.095, 0.237] | 0.345 [0.333, 0.359] | 0.977 [0.963, 0.988] | 1.500 [1.500, 1.500] | 0.978 | 0.000 | -9.0593 [-10.3074, -7.1407] |
| guided-s321_geometry | learned | 0.605 [0.597, 0.620] | 91.05 [89.36, 92.10] | 0.158 [0.095, 0.237] | 0.345 [0.333, 0.359] | 0.977 [0.963, 0.988] | 1.500 [1.500, 1.500] | 0.978 | 0.000 | -9.0593 [-10.3074, -7.1407] |
| round_robin | heuristic | 0.605 [0.597, 0.620] | 91.05 [89.36, 92.10] | 0.158 [0.095, 0.237] | 0.345 [0.333, 0.359] | 0.977 [0.963, 0.988] | 1.500 [1.500, 1.500] | 0.978 | 0.000 | -9.0593 [-10.3074, -7.1407] |
| previous_curriculum | learned | 0.732 [0.639, 0.803] | 86.71 [84.36, 90.40] | 1.183 [0.598, 1.480] | 0.386 [0.370, 0.417] | 1.122 [1.020, 1.220] | 1.917 [1.500, 2.250] | 0.953 | 0.000 | -8.9328 [-10.1523, -7.0990] |
| previous_curriculum_geometry | learned | 0.732 [0.639, 0.803] | 86.71 [84.36, 90.40] | 1.183 [0.598, 1.480] | 0.386 [0.370, 0.417] | 1.122 [1.020, 1.220] | 1.917 [1.500, 2.250] | 0.953 | 0.000 | -8.9328 [-10.1523, -7.0990] |
| previous_guided | learned | 0.735 [0.644, 0.811] | 86.53 [84.02, 90.22] | 1.199 [0.607, 1.532] | 0.386 [0.370, 0.417] | 1.134 [1.020, 1.220] | 2.000 [1.750, 2.250] | 0.952 | 0.000 | -8.9297 [-10.1553, -7.0943] |
| previous_guided_geometry | learned | 0.735 [0.644, 0.811] | 86.53 [84.02, 90.22] | 1.199 [0.607, 1.532] | 0.386 [0.370, 0.417] | 1.134 [1.020, 1.220] | 2.000 [1.750, 2.250] | 0.952 | 0.000 | -8.9297 [-10.1553, -7.0943] |
| control-s323 | learned | 0.784 [0.714, 0.841] | 85.98 [84.42, 88.91] | 1.741 [0.992, 2.430] | 0.499 [0.348, 0.700] | 1.140 [1.037, 1.257] | 2.083 [2.000, 2.250] | 0.944 | 0.000 | -8.8808 [-10.1081, -6.8974] |
| guided-s321 | learned | 0.788 [0.714, 0.848] | 85.91 [84.36, 88.83] | 1.761 [0.985, 2.458] | 0.495 [0.337, 0.700] | 1.140 [1.037, 1.257] | 2.083 [2.000, 2.250] | 0.944 | 0.000 | -8.8767 [-10.1036, -6.8905] |
| guided-s322_geometry | learned | 3.275 [2.946, 3.905] | 73.40 [72.13, 74.75] | 13.497 [13.255, 13.652] | 5.033 [4.086, 6.065] | 6.682 [3.814, 9.500] | 20.250 [16.750, 24.250] | 0.809 | 0.003 | -6.3889 [-7.9293, -3.8328] |
| guided-s322 | learned | 6.214 [2.473, 9.070] | 58.75 [49.69, 71.98] | 22.094 [6.590, 32.660] | 11.867 [10.143, 14.979] | 13.718 [8.128, 16.599] | 32.333 [7.250, 49.500] | 0.807 | 0.000 | -3.4498 [-7.8778, +1.3321] |
| previous_control_geometry | learned | 6.571 [5.336, 7.499] | 61.51 [58.82, 64.74] | 20.600 [18.168, 22.562] | 14.364 [11.071, 17.022] | 12.419 [10.039, 13.901] | 40.667 [31.250, 48.250] | 0.733 | 0.003 | -3.0934 [-3.4731, -2.4022] |
| static_priority | heuristic | 6.756 [4.725, 8.685] | 62.04 [58.95, 66.74] | 20.747 [17.598, 22.888] | 13.917 [6.057, 20.641] | 11.515 [5.875, 16.768] | 43.917 [27.750, 54.500] | 0.729 | 0.003 | -2.9080 [-4.0457, -1.6654] |
| previous_control | learned | 7.078 [5.452, 8.809] | 60.46 [57.09, 63.49] | 21.433 [19.045, 24.082] | 14.060 [11.086, 17.000] | 12.652 [10.414, 14.773] | 44.750 [33.250, 57.500] | 0.720 | 0.027 | -2.5863 [-3.3765, -2.0959] |
| random | heuristic | 9.004 [7.487, 10.128] | 58.91 [56.82, 60.59] | 23.406 [22.400, 24.447] | 15.867 [10.927, 24.087] | 14.836 [12.612, 18.530] | 56.087 [47.012, 61.500] | 0.707 | 0.007 | -0.6607 [-1.5084, -0.2225] |
| equal | heuristic | 9.587 [7.871, 11.005] | 58.48 [56.62, 59.94] | 24.008 [22.918, 25.265] | 18.502 [12.857, 23.587] | 14.094 [12.164, 17.640] | 59.083 [48.750, 65.000] | 0.703 | 0.003 | -0.0775 [-1.0210, +0.6551] |
| aoi | heuristic | 9.664 [7.738, 10.904] | 56.97 [53.78, 59.24] | 24.808 [22.790, 27.348] | 19.567 [15.779, 24.620] | 18.145 [14.428, 23.384] | 59.083 [47.500, 68.500] | 0.695 | 0.007 | +0.0000 [+0.0000, +0.0000] |
| geometry | heuristic | 9.664 [7.738, 10.904] | 56.97 [53.78, 59.24] | 24.808 [22.790, 27.348] | 19.567 [15.779, 24.620] | 18.145 [14.428, 23.384] | 59.083 [47.500, 68.500] | 0.695 | 0.007 | +0.0000 [+0.0000, +0.0000] |
| previous_balanced_hybrid_geometry | learned | 19.707 [18.551, 21.066] | 32.53 [30.33, 36.49] | 40.786 [38.173, 43.910] | 39.858 [36.721, 42.135] | 42.242 [35.138, 49.453] | 85.083 [83.000, 86.250] | 0.542 | 0.137 | +10.0426 [+9.1531, +10.8132] |
| previous_balanced_hybrid | learned | 45.238 [43.958, 46.809] | 1.73 [1.48, 1.87] | 90.586 [90.110, 90.995] | 93.397 [89.115, 99.348] | 89.731 [84.634, 94.553] | 94.000 [93.750, 94.250] | 0.141 | 0.340 | +35.5739 [+33.0532, +37.2098] |

Target attainment (fraction of the three held-out runs that meet each target):

| Controller | PDR>95% | PDR>99% | AoI<500 ms | Violations<1% | All three |
|---|---|---|---|---|---|
| control-s323_geometry | 0% | 0% | 0% | 100% | 0% |
| aoi_sparse | 0% | 0% | 0% | 100% | 0% |
| edf | 0% | 0% | 0% | 100% | 0% |
| guided-s321_geometry | 0% | 0% | 0% | 100% | 0% |
| round_robin | 0% | 0% | 0% | 100% | 0% |
| previous_curriculum | 0% | 0% | 0% | 33% | 0% |
| previous_curriculum_geometry | 0% | 0% | 0% | 33% | 0% |
| previous_guided | 0% | 0% | 0% | 33% | 0% |
| previous_guided_geometry | 0% | 0% | 0% | 33% | 0% |
| control-s323 | 0% | 0% | 0% | 33% | 0% |
| guided-s321 | 0% | 0% | 0% | 33% | 0% |
| guided-s322_geometry | 0% | 0% | 0% | 0% | 0% |
| guided-s322 | 0% | 0% | 0% | 0% | 0% |
| previous_control_geometry | 0% | 0% | 0% | 0% | 0% |
| static_priority | 0% | 0% | 0% | 0% | 0% |
| previous_control | 0% | 0% | 0% | 0% | 0% |
| random | 0% | 0% | 0% | 0% | 0% |
| equal | 0% | 0% | 0% | 0% | 0% |
| aoi | 0% | 0% | 0% | 0% | 0% |
| geometry | 0% | 0% | 0% | 0% | 0% |
| previous_balanced_hybrid_geometry | 0% | 0% | 0% | 0% | 0% |
| previous_balanced_hybrid | 0% | 0% | 0% | 0% | 0% |

### Held-out comparison, reuse factor 3

Protocol: scenario C, seeds [801, 802, 803], 400 intervals, network `{"reuse_channels": 3, "min_patient_rate_bps": 4200.0}`. Source `outputs/final-research/evaluation/summary-reuse3.json`.

| Controller | Family | Weighted AoI (s) [95% CI] | PDR (%) [95% CI] | Violations (%) [95% CI] | Critical AoI (s) | Normal AoI (s) | p95 AoI (s) | Jain | Starved | Paired Δ AoI vs `geometry` |
|---|---|---|---|---|---|---|---|---|---|---|
| equal | heuristic | 0.534 [0.521, 0.550] | 98.68 [98.04, 99.25] | 0.000 [0.000, 0.000] | 0.256 [0.250, 0.260] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.999 | 0.000 | -0.0003 [-0.0004, -0.0001] |
| static_priority | heuristic | 0.535 [0.522, 0.550] | 98.69 [98.10, 99.17] | 0.000 [0.000, 0.000] | 0.256 [0.250, 0.260] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.999 | 0.000 | -0.0002 [-0.0002, -0.0001] |
| random | heuristic | 0.535 [0.521, 0.550] | 98.66 [98.01, 99.22] | 0.000 [0.000, 0.000] | 0.256 [0.250, 0.260] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.999 | 0.000 | -0.0002 [-0.0003, -0.0001] |
| previous_control | learned | 0.535 [0.522, 0.551] | 98.65 [98.01, 99.16] | 0.000 [0.000, 0.000] | 0.256 [0.250, 0.260] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.999 | 0.000 | -0.0000 [-0.0000, +0.0000] |
| aoi | heuristic | 0.535 [0.522, 0.551] | 98.69 [98.05, 99.19] | 0.000 [0.000, 0.000] | 0.256 [0.250, 0.260] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.999 | 0.000 | +0.0000 [+0.0000, +0.0000] |
| geometry | heuristic | 0.535 [0.522, 0.551] | 98.69 [98.05, 99.19] | 0.000 [0.000, 0.000] | 0.256 [0.250, 0.260] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.999 | 0.000 | +0.0000 [+0.0000, +0.0000] |
| previous_control_geometry | learned | 0.535 [0.522, 0.551] | 98.69 [98.05, 99.19] | 0.000 [0.000, 0.000] | 0.256 [0.250, 0.260] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.999 | 0.000 | +0.0000 [+0.0000, +0.0000] |
| previous_curriculum | learned | 0.536 [0.523, 0.551] | 98.52 [97.93, 98.99] | 0.000 [0.000, 0.000] | 0.256 [0.250, 0.260] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.999 | 0.000 | +0.0011 [+0.0009, +0.0012] |
| previous_curriculum_geometry | learned | 0.536 [0.523, 0.551] | 98.52 [97.93, 98.99] | 0.000 [0.000, 0.000] | 0.256 [0.250, 0.260] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.999 | 0.000 | +0.0011 [+0.0009, +0.0012] |
| previous_guided | learned | 0.536 [0.523, 0.552] | 98.45 [97.81, 98.95] | 0.000 [0.000, 0.000] | 0.256 [0.250, 0.260] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.999 | 0.000 | +0.0015 [+0.0014, +0.0016] |
| previous_guided_geometry | learned | 0.536 [0.523, 0.552] | 98.45 [97.81, 98.95] | 0.000 [0.000, 0.000] | 0.256 [0.250, 0.260] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.999 | 0.000 | +0.0015 [+0.0014, +0.0016] |
| control-s323_geometry | learned | 0.540 [0.527, 0.557] | 97.61 [96.68, 98.31] | 0.000 [0.000, 0.000] | 0.269 [0.261, 0.281] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.998 | 0.000 | +0.0053 [+0.0048, +0.0061] |
| aoi_sparse | heuristic | 0.540 [0.527, 0.557] | 97.57 [96.63, 98.27] | 0.000 [0.000, 0.000] | 0.265 [0.261, 0.271] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.998 | 0.000 | +0.0056 [+0.0051, +0.0064] |
| edf | heuristic | 0.540 [0.527, 0.557] | 97.57 [96.63, 98.27] | 0.000 [0.000, 0.000] | 0.265 [0.261, 0.271] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.998 | 0.000 | +0.0056 [+0.0051, +0.0064] |
| guided-s321_geometry | learned | 0.540 [0.527, 0.557] | 97.57 [96.63, 98.27] | 0.000 [0.000, 0.000] | 0.265 [0.261, 0.271] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.998 | 0.000 | +0.0056 [+0.0051, +0.0064] |
| round_robin | heuristic | 0.540 [0.527, 0.557] | 97.57 [96.63, 98.27] | 0.000 [0.000, 0.000] | 0.265 [0.261, 0.271] | 0.930 [0.890, 0.980] | 1.500 [1.500, 1.500] | 0.998 | 0.000 | +0.0056 [+0.0051, +0.0064] |
| control-s323 | learned | 0.558 [0.548, 0.568] | 95.49 [94.52, 97.31] | 0.001 [0.000, 0.003] | 0.286 [0.261, 0.312] | 0.991 [0.963, 1.020] | 1.500 [1.500, 1.500] | 0.993 | 0.000 | +0.0233 [+0.0176, +0.0264] |
| guided-s321 | learned | 0.559 [0.548, 0.569] | 95.42 [94.45, 97.28] | 0.001 [0.000, 0.003] | 0.286 [0.261, 0.312] | 0.991 [0.963, 1.020] | 1.500 [1.500, 1.500] | 0.993 | 0.000 | +0.0239 [+0.0180, +0.0270] |
| guided-s322 | learned | 0.588 [0.578, 0.601] | 85.98 [84.32, 88.68] | 0.000 [0.000, 0.000] | 0.347 [0.329, 0.370] | 0.967 [0.919, 1.020] | 1.500 [1.500, 1.500] | 0.976 | 0.000 | +0.0531 [+0.0509, +0.0563] |
| previous_balanced_hybrid_geometry | learned | 0.612 [0.595, 0.636] | 90.42 [88.19, 92.02] | 0.081 [0.045, 0.128] | 0.325 [0.302, 0.359] | 0.989 [0.963, 1.023] | 1.500 [1.500, 1.500] | 0.974 | 0.000 | +0.0777 [+0.0734, +0.0854] |
| guided-s322_geometry | learned | 0.641 [0.620, 0.667] | 88.53 [86.22, 90.35] | 0.234 [0.177, 0.315] | 0.418 [0.336, 0.522] | 1.013 [0.980, 1.037] | 1.500 [1.500, 1.500] | 0.963 | 0.000 | +0.1059 [+0.0980, +0.1162] |
| previous_balanced_hybrid | learned | 1.715 [1.547, 2.008] | 71.39 [70.30, 71.95] | 8.366 [7.520, 9.072] | 1.800 [0.771, 2.521] | 2.815 [2.207, 3.507] | 8.167 [7.500, 9.250] | 0.832 | 0.000 | +1.1798 [+1.0151, +1.4579] |

Target attainment (fraction of the three held-out runs that meet each target):

| Controller | PDR>95% | PDR>99% | AoI<500 ms | Violations<1% | All three |
|---|---|---|---|---|---|
| equal | 100% | 33% | 0% | 100% | 0% |
| static_priority | 100% | 33% | 0% | 100% | 0% |
| random | 100% | 33% | 0% | 100% | 0% |
| previous_control | 100% | 33% | 0% | 100% | 0% |
| aoi | 100% | 33% | 0% | 100% | 0% |
| geometry | 100% | 33% | 0% | 100% | 0% |
| previous_control_geometry | 100% | 33% | 0% | 100% | 0% |
| previous_curriculum | 100% | 0% | 0% | 100% | 0% |
| previous_curriculum_geometry | 100% | 0% | 0% | 100% | 0% |
| previous_guided | 100% | 0% | 0% | 100% | 0% |
| previous_guided_geometry | 100% | 0% | 0% | 100% | 0% |
| control-s323_geometry | 100% | 0% | 0% | 100% | 0% |
| aoi_sparse | 100% | 0% | 0% | 100% | 0% |
| edf | 100% | 0% | 0% | 100% | 0% |
| guided-s321_geometry | 100% | 0% | 0% | 100% | 0% |
| round_robin | 100% | 0% | 0% | 100% | 0% |
| control-s323 | 33% | 0% | 0% | 100% | 0% |
| guided-s321 | 33% | 0% | 0% | 100% | 0% |
| guided-s322 | 0% | 0% | 0% | 100% | 0% |
| previous_balanced_hybrid_geometry | 0% | 0% | 0% | 100% | 0% |
| guided-s322_geometry | 0% | 0% | 0% | 100% | 0% |
| previous_balanced_hybrid | 0% | 0% | 0% | 0% | 0% |
<!-- generated:controller-tables:end -->

---

## 8. Priority classes, fairness and targets

The priority mix is exogenous: five normal, three moderate and two critical
patients per ward initially, changing with probability 0.002 per interval. No
controller sets or infers priority, and the weights only enter the objective and
the scheduling priority.

Per-class mean AoI in scenario C (three held-out seeds, 400 intervals):

| Controller / reuse | Critical (s) | Moderate (s) | Normal (s) | Weighted (s) |
|---|---|---|---|---|
| floor at zero delay | 0.125 | 0.375 | 0.750 | 0.297 |
| `aoi_sparse`, reuse 1 | 0.345 | 0.525 | 0.977 | 0.605 |
| `aoi_sparse`, reuse 3 | 0.265 | 0.437 | 0.930 | 0.540 |
| `aoi`, reuse 3 | 0.256 | 0.430 | 0.930 | 0.535 |
| preserved curriculum, reuse 3 | 0.256 | 0.437 | 0.930 | 0.536 |
| `aoi`, reuse 1 | 19.57 | 16.88 | 18.15 | 9.664 |

Two observations matter. First, in the single-channel collapse all three classes
land between 17 s and 20 s, so the failure is a capacity collapse rather than a
fairness pathology that the priority weights could repair — if anything the
critical class is served least well, because its shorter deadline generates the
most retransmissions. Second, in the working regime the critical class sits at
about 2× its sampling floor (0.256 s vs 0.125 s) while normal patients sit at
1.24× (0.93 s vs 0.75 s). Critical patients are therefore served on essentially
every sampling instant, which is the intended behaviour.

Fairness is measured, not optimised. Jain's index over per-patient delivery
ratio is 0.98–1.00 for every reuse-3 controller and 0.96–0.98 for the
demand-capped scheduler at reuse 1, and the never-served fraction is zero in
those configurations. Under reuse 1 without demand capping, 0.7 % of patients
never deliver a packet and Jain falls to 0.76, which is a genuine starvation
signal rather than an artefact of averaging.

Targets, evaluated per run and then aggregated:

<!-- generated:targets:start -->
Reuse 1: best controller mean **0.604 s** (`control-s323_geometry`), best single run **0.597 s** (`control-s323_geometry`, seed 801), over 66 runs. PDR>95 %: 0 % of runs; PDR>99 %: 0 %; AoI<500 ms: 0 %; AoI<400 ms: 0 %; violations<1 %: 32 %; violations<0.1 %: 8 %.
Reuse 3: best controller mean **0.534 s** (`equal`), best single run **0.521 s** (`equal`, seed 802), over 66 runs. PDR>95 %: 76 % of runs; PDR>99 %: 11 %; AoI<500 ms: 0 %; AoI<400 ms: 0 %; violations<1 %: 95 %; violations<0.1 %: 89 %.

Weighted AoI below 500 ms is therefore **not met** by any controller under the periodic sampling workload, and below 400 ms is met by none either. The 0.297 s sampling floor is unreachable while normal patients are sampled every 1.5 s, and the remaining gap is set by the sampling intervals and queueing at the AP, not by a tunable controller parameter. The closed-loop workload in section 11 does reach 0.390 s on held-out seeds, but it changes the traffic model, so it is reported separately and is not used to rank controllers. Under that workload with reuse 4, SINR association and the `fair` scheduler (section 12), independent seeds 1001-1003 give 0.381 s weighted and a 0.463 s worst-patient time-average, so the individual 500 ms bound is met for each patient's time average but not for each interval. PDR>95 % is met by the strong reuse-3 controllers and by the demand-capped scheduler under reuse 1, but not by every controller in either regime. The <0.1 % violation target is met by the reuse-3 controllers and by some, not all, demand-capped runs at reuse 1.
<!-- generated:targets:end -->

---

## 9. Scenarios and robustness

Scenario C is the nominal 10-ward hospital. The suite also covers scaled
hospitals (D: 20 beds in 10 wards, E: 30 beds, F: 40 beds), dynamic topology
(G: add a bed, remove a bed and remove a ward mid-run), access-point failure
with a blockage obstacle (H), priority-alert bursts (J) and a deliberately
overloaded configuration (`heavy`: 12 kbit/s ward budget, 1536-bit packets,
3× shorter sampling intervals).

![Weighted AoI across the scenario suite, log colour scale](fig-scenario-heatmap.png)

<!-- generated:scenarios:start -->
| Scenario | Best controller | Weighted AoI (s) | PDR (%) | Violations (%) | Controllers |
|---|---|---|---|---|---|
| D | geometry | 0.562 | 97.2 | 0.21 | 8 |
| E | geometry | 0.569 | 96.6 | 0.00 | 8 |
| F | geometry | 0.571 | 97.6 | 0.00 | 8 |
| H | guided-s321_geometry | 7.490 | 39.5 | 34.18 | 8 |
| J | geometry | 0.557 | 75.9 | 0.01 | 8 |
| heavy | aoi_sparse | 1.415 | 20.7 | 5.33 | 8 |
| G | geometry | 0.538 | 98.2 | 0.00 | 8 |
<!-- generated:scenarios:end -->

The two failure scenarios are reported, not hidden. In `heavy` the offered load
exceeds the airtime budget, so no scheduler can keep AoI low; in H the
combination of an AP failure, a 25 % blockage obstacle and 3× shorter sampling
intervals removes both capacity and coverage. Reuse 3 is necessary but not
sufficient there. This is the clearest remaining engineering problem in the
study: graceful degradation under AP failure and under sustained overload.

---

## 10. RF energy feasibility

This section is deliberately independent of the controller. It asks whether the
mandatory topology can power its own sensors, using the calibrated rectenna
table and closed-form free-space propagation.

| Quantity | Value |
|---|---|
| Charger-to-RIS distance | 1.19 m |
| RIS-to-rectenna distance | 15.20 m (mean over beds) |
| Coherent gain per watt EIRP | 8.4 × 10⁻¹¹ W/W |
| Mean received RF power per bed | 5.23 × 10⁻⁹ W (−56.1 dBm) |
| Mean rectified DC power per bed | 4.94 × 10⁻¹⁵ W |
| Sensor consumption | 5.25 × 10⁻⁴ J per 0.25 s (2.1 mW) |
| Harvest-to-consumption ratio | 2.0 × 10⁻¹⁶ |
| EIRP required for neutrality | 4.84 × 10⁷ W |
| Unlicensed 5.8 GHz ceiling | 4 W EIRP |

![Per-bed harvesting and the orders-of-magnitude gap to sensor consumption](fig-energy-feasibility.png)

The gap is not a matter of tuning. Even if the rectenna were replaced by an
idealised device with 50 % efficiency above −20 dBm, neutrality would still
need about **5 × 10⁷ W EIRP** (2.1 mW of DC load at 50 % conversion, divided by
the 8.4 × 10⁻¹¹ W/W path gain) at this geometry. The inverse-square loss applies
twice — charger to RIS and RIS to rectenna — so the received power scales as
`1/(d₁d₂)²`. At 15 m the only engineering options are a much larger RIS
aperture, a much closer charger, a lower-power sensor, or a different energy
source (wired, inductive or ambient).

![Energy sensitivity: no combination reaches neutrality](fig-energy-sensitivity.png)

The live simulator confirms the same conclusion. Over 1000 simulated intervals
(3 seeds), the mean stored energy is 8.9 × 10⁻¹⁶ J per patient per interval
against 3.44 × 10⁻⁴ J consumed, a net balance of −3.44 × 10⁻⁴ J. A full 5 J
battery therefore lasts about **0.7–1.0 h** of continuous operation, depending
on whether the configured duty-cycle consumption or the live telemetry is used.
The evaluated horizons (100–125 s) consume 2–3 % of the initial charge, so the AoI
and delivery results are valid within their horizon, but they are **not** an
energy-neutral steady state.

Consequences for interpretation:

- AoI, PDR and violation results are conditional on the 5 J initial charge.
- Any deployment claim beyond one hour is unsupported by this model.
- The battery state in the simulator is an assumption, not a modelled energy
  balance, and is labelled as such.

---

## 11. Sampling policy and charger placement

This section answers two questions that bound every AoI result in the report.
First, whether the sampler can be made genuinely adaptive instead of merely
renaming a timer. Second, whether the mandatory charger can power that sampler
at any placement inside a ward.

### 11.1 Why the first adaptive sampler did nothing

The historical `adaptive_sampling` flag shortened the *next* sampling interval as
a function of server-side AoI. The sampling decision is evaluated once per
interval, so shortening an interval that has already expired changes nothing:
with the flag on and off, the same seeds and topology produced identical AoI to
the last digit, identical sample counts and identical energy. The trigger was
armed, but it could only act at a moment that was already a sampling instant.
That is an implementation defect, not a property of adaptive sampling. The
original diagnostic artifacts are preserved in
`outputs/final-research/evaluation/adaptive-sampling/`; fixed and adaptive runs
are identical there, which is the signature of the defect.

### 11.2 Closed-loop sampling

The corrected design is event-driven. A patient is sampled again when the
periodic timer has expired, the server copy is older than a per-class age
target, and — with backpressure enabled — no earlier sample is still queued for
transmission. The third condition makes the sampler closed-loop: an undelivered
sample already carries the freshest information the node has, so generating
another only creates data that the link must discard.

The measured matrix separates the three ingredients. The age trigger alone is
still inert: `adaptive-timer-only` reproduces `periodic-4x` to four decimals
(0.4420 s). Backpressure alone leaves AoI unchanged (0.5447 s against 0.5427 s)
but lifts PDR from 98.94 % to 99.99 %, because it stops the node from filling the
queue with samples the link cannot drain. The combination reaches 0.3921 s at
99.98 % PDR. Removing backpressure keeps the same AoI (0.3858 s) but costs almost
two points of PDR (98.11 %), which is the clearest evidence that the queue, not
the trigger, is what limits delivery. Replacing a stale queued sample with a
newer one changes nothing measurable, because backpressure by construction never
leaves more than one sample waiting — the option is unreachable rather than
unhelpful, and is recorded as a null result.

One sample per patient per interval is a hard ceiling, so the workload saturates:
tightening the age target below about 0.25 s changes nothing, because every
patient is already being sampled at the maximum rate. Loosening the target does
modulate the rate: 0.40 s target gives 0.4453 s at 0.605 samples per patient per
interval, 0.30 s gives 0.4026 s at 0.755. From the saturation point on the energy
cost, not the trigger, is the binding constraint.

<!-- generated:sampling:start -->
Dev seeds 701–706, 200 intervals per run, 100 beds, reuse 3, 4200 bit/s per-patient floor. `spp` is samples per patient per interval; `net` is the mean battery change per patient per interval (negative = discharge).

| Workload (`equal` scheduler) | AoI (s) | PDR (%) | spp | delay (s) | net (J) | lifetime (h) |
|---|---|---|---|---|---|---|
| `periodic-baseline` | 0.543 | 98.94 | 0.405 | 0.254 | -2.92e-04 | 1.19 |
| `periodic-2x` | 0.455 | 98.97 | 0.535 | 0.254 | -3.53e-04 | 0.99 |
| `periodic-4x` | 0.442 | 98.98 | 0.610 | 0.254 | -3.85e-04 | 0.90 |
| `periodic-max` | 0.384 | 96.84 | 1.000 | 0.250 | -5.52e-04 | 0.63 |
| `backpressure-only` | 0.545 | 99.99 | 0.402 | 0.256 | -2.91e-04 | 1.19 |
| `adaptive-timer-only` | 0.442 | 98.98 | 0.610 | 0.254 | -3.85e-04 | 0.90 |
| `adaptive-open-loop` | 0.386 | 98.11 | 0.987 | 0.253 | -5.50e-04 | 0.63 |
| `adaptive-closed-loop` | 0.392 | 99.98 | 0.970 | 0.258 | -5.48e-04 | 0.63 |
| `adaptive-stale-replace` | 0.392 | 99.98 | 0.970 | 0.258 | -5.48e-04 | 0.63 |
| `adaptive-target-040` | 0.445 | 99.98 | 0.605 | 0.257 | -3.87e-04 | 0.90 |
| `adaptive-target-030` | 0.403 | 99.98 | 0.755 | 0.258 | -4.55e-04 | 0.76 |

| Scheduler | Periodic baseline AoI (s) | Closed-loop AoI (s) | Baseline PDR (%) | Closed-loop PDR (%) |
|---|---|---|---|---|
| `equal` | 0.543 | 0.392 | 98.94 | 99.98 |
| `aoi` | 0.543 | 0.392 | 98.95 | 99.98 |
| `aoi_sparse` | 0.548 | 0.401 | 98.05 | 99.97 |

Held-out confirmation (seeds 801–803), closed-loop workload:

| Scheduler | AoI (s) | SD across seeds (s) | PDR (%) | violations (%) | spp |
|---|---|---|---|---|---|
| `equal` | 0.390 | 0.002 | 99.98 | 0.000 | 0.971 |
| `aoi` | 0.390 | 0.002 | 99.98 | 0.000 | 0.968 |
| `aoi_sparse` | 0.400 | 0.004 | 99.98 | 0.000 | 0.956 |

Charger/RIS placement, measured with the simulator's own propagation and rectenna model (4 W EIRP ceiling, 10 beds):

| Placement | Ward (m) | RIS elements | RF per bed (W) | DC per bed (W) | harvest/consumption | EIRP for neutrality (W) |
|---|---|---|---|---|---|---|
| `default-ward-far-ris` | 24×12×3.5 | 64 | 2.09e-08 | 7.92e-14 | 5.23e-11 | 7.65e+10 |
| `default-ward-ris-2m` | 24×12×3.5 | 64 | 3.28e-08 | 3.75e-13 | 1.42e-10 | 2.81e+10 |
| `default-ward-ris-6m` | 24×12×3.5 | 64 | 1.11e-08 | 4.24e-14 | 3.35e-11 | 1.20e+11 |
| `default-ward-ris-12m` | 24×12×3.5 | 64 | 8.41e-09 | 4.76e-14 | 6.10e-11 | 6.56e+10 |
| `small-ward-far-ris` | 12×8×3.2 | 64 | 6.71e-08 | 7.41e-13 | 4.89e-10 | 8.18e+09 |
| `small-ward-ris-centre` | 12×8×3.2 | 64 | 7.54e-08 | 1.48e-12 | 1.89e-09 | 2.11e+09 |
| `small-ward-ris-centre-16el` | 12×8×3.2 | 16 | 4.34e-08 | 1.72e-12 | 2.20e-09 | 1.82e+09 |
| `small-ward-ris-centre-256el` | 12×8×3.2 | 256 | 2.29e-06 | 3.52e-09 | 4.50e-06 | 8.88e+05 |
| `small-ward-ris-centre-eirp1` | 12×8×3.2 | 64 | 1.89e-08 | 9.78e-14 | 1.25e-10 | 7.99e+09 |
| `small-ward-ris-centre-eirp2` | 12×8×3.2 | 64 | 3.77e-08 | 3.92e-13 | 5.02e-10 | 3.98e+09 |

Re-siting the RIS and charger beside the bed cluster and raising the RIS to 256 elements improves harvested DC power by five orders of magnitude, yet the best case still needs 888 kW of EIRP, i.e. 2.22e+05 times the 4 W ceiling. At that geometry the link sustains 2.53 nW of average node power, far below any sensor that samples at the rate the AoI targets require. No duty cycle that preserves the sampling workload is energy neutral.
<!-- generated:sampling:end -->

![Sampling workloads: weighted AoI and packet delivery against the sampling rate](sampling-workloads.png)

### 11.3 What the extra freshness costs

Each sample costs 80 µJ of sensing and 20 µJ of processing; each attempted packet
costs 300 µJ of transmission and 25 µJ of reception. The closed-loop workload
raises the sampling rate from 0.405 to 0.970 samples per patient per interval,
and the measured mean battery change per patient per interval falls from
−2.9 × 10⁻⁴ J to −5.5 × 10⁻⁴ J. The nominal lifetime of a 5 J battery drops from
1.19 h to 0.63 h. The gain in freshness is therefore paid for in energy that the
charger does not supply — see section 10. The deployment configuration records
the workload explicitly so that no reader mistakes the AoI improvement for a free
lunch.

### 11.4 Placement does not close the gap

The default ward is 24 m long and the RIS sits on the far wall, giving a mean
charger → RIS → rectenna path of about 15 m. Moving the RIS and the charger next
to the bed cluster, shrinking the ward to a realistic 12 × 8 m room, and raising
the RIS from 64 to 256 elements are the three strongest physical levers
available. All three were measured with the simulator's own propagation and
calibrated rectenna model rather than a separate hand calculation.

Re-siting and aperture do raise harvested power by up to five orders of
magnitude. They do not reach break-even: the best measured geometry still needs
hundreds of kilowatts of EIRP, more than five orders of magnitude above the 4 W
ceiling used throughout the study, and sustains only a few nanowatts of average
node power. A sensor that samples often enough for the AoI targets draws
hundreds of microwatts. There is no duty cycle in between that satisfies both.

![Harvested DC power and the shortfall to break-even for each placement](placement-study.png)

### 11.5 What this changes, and what it does not

- The inert adaptive flag is now a documented defect with a measured fix; the
  fix is a closed-loop workload, not a new controller.
- On held-out seeds the closed-loop workload reaches 0.390–0.400 s weighted AoI
  at 99.98 % PDR with zero deadline violations, but only at the maximum sampling
  rate, at roughly double the energy cost, and with a per-patient tail above
  0.5 s (p95 0.50 s, worst 0.58 s).
- No placement, aperture or duty-cycle combination makes the mandatory
  charger-powered topology energy neutral.
- The headline held-out comparison (section 7) keeps the periodic workload, so
  controller rankings remain comparable with the preserved checkpoints.

---

## 12. Individual-stream AoI, association and hospital mode

The weighted objective is a cohort average. A patient that is never served can
be hidden by nine that are served every interval, which is why the benchmark now
records every patient's time-average and peak AoI separately. The tail study
(`wardrl/hospital/tail_analysis.py`) evaluates the mechanisms that can move it
on independent seeds 1001–1003, with the closed-loop workload, reuse 4 and the
SINR association rule fixed unless stated otherwise. Seeds 701–703 selected the
mechanism; the reported seeds were not used for selection.

<!-- generated:tail:start -->
| scheduler | weighted AoI (s) | worst patient, mean (s) | p95 patient (s) | patients < 0.5 s | PDR (%) |
|---|---|---|---|---|---|
| `aoi` | 0.3814 | 0.481 | 0.446 | 100 % | 100.00 |
| `fair` | 0.3805 | 0.463 | 0.433 | 100 % | 100.00 |
| `predictive` | 0.3815 | 0.482 | 0.447 | 100 % | 100.00 |
| `aoi_reliability` | 0.3801 | 0.477 | 0.435 | 100 % | 100.00 |
| `equal` | 0.3815 | 0.459 | 0.433 | 100 % | 100.00 |

Best association/reuse combination: `reuse6-sinr` at 0.3797 s weighted and 0.450 s worst-patient mean; the worst combination is `reuse3-sticky` at 0.3963 s and 0.698 s.
Dynamic reassociation reaches 0.463 s worst-patient mean with 1013 handovers; the static plan reaches 1.007 s with zero handovers.

| sampling multiplier | weighted AoI (s) | worst patient (s) | samples/interval | battery lifetime (h) |
|---|---|---|---|---|
| 1.00 | 0.3805 | 0.463 | 0.986 | 0.64 |
| 1.25 | 0.3805 | 0.463 | 0.986 | 0.64 |
| 1.50 | 0.3940 | 0.555 | 0.756 | 0.79 |
| 2.00 | 0.4379 | 0.545 | 0.608 | 0.93 |
| 2.50 | 0.4379 | 0.545 | 0.608 | 0.93 |
<!-- generated:tail:end -->

![Individual-stream tail and the freshness/battery Pareto](tail-and-energy.png)

### 12.1 What moves the tail, and what does not

Three mechanisms were tested and separated:

- **Scheduler order.** `fair` adds a superlinear urgency term once a stream's age
  passes 60 % of the individual cap, independent of its priority class. It
  lowers the worst patient from 0.481 s (`aoi`) to 0.463 s with no cost in
  weighted AoI. `equal` reaches 0.459 s; the two are statistically
  indistinguishable at three seeds. The scheduler is therefore a second-order
  lever at this operating point: delivery capacity, not ordering, binds.
- **AP association.** Best-instantaneous-SINR association lowers the tail from
  0.508 s (balanced) to 0.463 s at reuse 4. Sticky association is harmful
  (0.613 s) because it keeps cell-edge beds on a poor AP. Reuse 4 is the
  recommended knee: reuse 5 and 6 improve the tail by another 0.006–0.013 s,
  which is below the between-seed resolution at three seeds, and cost extra
  spectrum. The table therefore lists reuse 6 as the numerical best, but the
  deployment proposal keeps reuse 4.
- **Hospital mode.** In static mode the association decided at commissioning is
  frozen; in dynamic mode it may change every interval. Static has zero
  handovers and a 1.007 s worst-patient mean; dynamic has about 1 000 handovers
  over 200 intervals and reaches 0.463 s. The 0.54 s difference in the tail is
  the operational value of reassociation, and the 0.017 s weighted cost of the
  static plan is the price of not doing it.

### 12.2 Predictive scheduling is a measured null result

The `predictive` scheduler scores each patient by a one-step lookahead: the age
it will have at the next scheduling opportunity, whether that crosses its
deadline, and the current packet-success probability. It was expected to help
cell-edge beds by preferring attempts that are likely to succeed. On the
independent seeds it gives 0.3815 s weighted AoI against 0.3814 s for plain
`aoi`, and a 0.482 s tail against 0.481 s. The mechanism is sound but not
binding: with reuse 4 and SINR association, almost every scheduled attempt
already succeeds (about 1.06 attempts per delivery), so a better estimate of
success probability has nothing to act on. This is reported as a null result
rather than presented as an improvement.

The measured generation-to-delivery delay remains one interval (0.25 s) in
every workload, so transport delay is part of the AoI floor and no scheduler can
remove it.

### 12.3 The energy price of freshness is a Pareto curve

The global sampling multiplier scales the periodic timer, the age target and the
cooldown together. Below about 1.25 × the sampler is saturated by the age target
and nothing changes; above it, freshness is traded for battery life. At 1.5 ×
weighted AoI is 0.394 s and the worst patient is 0.555 s, with lifetime rising
from 0.64 h to 0.79 h (+23 %). At 2.0 × weighted AoI is 0.438 s and lifetime is
0.93 h (+44 %), but only 83 % of patients stay under 0.5 s. There is no setting
in this family that improves battery life without either a weighted-AoI or an
individual-AoI cost, because sampling at the rate the 0.4 s target requires is
what consumes the energy. The 1.0 × configuration is therefore retained as the
deployment point; 1.5 × is the documented energy-saving mode.

### 12.4 Sensor architecture does not change the harvesting conclusion

A sensor that samples less is not automatically a sensor that lives longer,
because transmission and idle draw dominate the energy account. The sensitivity
study (`wardrl/hospital/sensor_analysis.py`) re-measures freshness for each
hardware configuration and reports both battery life and the harvested power
that would be needed to break even. These constants are representative
low-power values, not measurements of a specific part.

<!-- generated:sensor:start -->
| architecture | weighted AoI (s) | lifetime (h) | idle (J/interval) | sensing (J/interval) | transmission (J/interval) | harvest needed (W) |
|---|---|---|---|---|---|---|
| `baseline` | 0.3805 | 0.64 | 1.00e-04 | 9.86e-05 | 3.39e-04 | 2.15e-03 |
| `idle-50uw` | 0.3805 | 0.77 | 1.25e-05 | 9.86e-05 | 3.39e-04 | 1.80e-03 |
| `idle-100uw` | 0.3805 | 0.75 | 2.50e-05 | 9.86e-05 | 3.39e-04 | 1.85e-03 |
| `idle-200uw` | 0.3805 | 0.71 | 5.00e-05 | 9.86e-05 | 3.39e-04 | 1.95e-03 |
| `tx-100uj` | 0.3805 | 1.05 | 1.00e-04 | 9.86e-05 | 1.30e-04 | 1.32e-03 |
| `tx-600uj` | 0.3805 | 0.41 | 1.00e-04 | 9.86e-05 | 6.52e-04 | 3.41e-03 |
| `efficient-radio` | 0.3805 | 1.53 | 1.25e-05 | 9.86e-05 | 1.15e-04 | 9.08e-04 |
| `efficient-radio-low-sample` | 0.3805 | 1.95 | 1.25e-05 | 4.93e-05 | 1.15e-04 | 7.11e-04 |

Transmission and idle power, not sensing, dominate the energy account: in the baseline the sensor spends 3.39e-04 J per interval transmitting and 1.00e-04 J idling against 9.86e-05 J sensing. An efficient radio therefore extends battery life by more than removing samples would, but even the most efficient configuration studied still requires harvested power many orders of magnitude above what the placement study delivers. The conclusion that the deployment is not energy neutral is unchanged.
<!-- generated:sensor:end -->

![Battery life and required harvested power by sensor architecture](sensor-architectures.png)

An efficient radio roughly doubles battery life at unchanged freshness, and a
low-energy sampling front end roughly triples it, but the required harvested
power stays in the milliwatt range. The best placement in section 11.4 delivers
2.5 nW. The gap is therefore about five orders of magnitude for every sensor
architecture studied, and reducing sampling cannot close it.

## 13. Predictive scheduling and joint MAHDRL control

Two controller extensions were built. The first is the one-step predictive
scheduler evaluated in section 12.2. The second is joint control: architecture
v4 adds two action heads to the hierarchical policy, one choosing a per-ward
sampling-rate multiplier from {0.75, 1.0, 1.6} and one choosing the AP
association rule from {balanced, SINR, sticky}. The existing heads already choose
the RIS code, charger duty, hospital-wide airtime and patient weights, so the
joint action covers sampling, association, RIS phase and energy consumption in
one policy. A small explicit sampling cost is added to the reward so that the
agent pays for freshness it does not need.

The campaign trains two arms for 500 updates each on CPU, in a detached `tmux`
session, under the same adaptive workload, reuse factor 4 and 4 200 bit/s
patient floor. `joint-s331` has the joint heads; `control-s332` is the matched
architecture-v3 arm without them. The only difference is the action space, so
the comparison isolates joint control.

Both the validation-selected `best.pt` and the update-500 `latest.pt` are
evaluated on the independent seeds. Each arm's validation episode differs, so
selecting on it alone would not be a matched comparison; reporting both makes
the selection effect visible.

<!-- generated:joint:start -->
| arm | weighted AoI (s) | SD | worst patient (s) | PDR (%) | samples/interval | sampling scale | SINR association |
|---|---|---|---|---|---|---|---|
| `joint-s331-best` | 0.4069 | 0.0013 | 0.727 | 99.98 | 0.959 | 1.00 | 100 % |
| `joint-s331-latest` | 1.1660 | 0.1065 | 5.213 | 99.86 | 0.781 | 1.00 | 0 % |
| `control-s332-best` | 0.5665 | 0.0220 | 3.209 | 99.93 | 0.878 | 1.00 | 0 % |
| `control-s332-latest` | 0.5923 | 0.0298 | 1.785 | 99.93 | 0.851 | 1.00 | 0 % |
| `curriculum-reference` | 0.3915 | 0.0012 | 0.553 | 99.99 | 0.968 | 1.00 | 0 % |

Joint control improved weighted AoI by 0.1595 s (28.2 %) over the matched architecture-v3 arm on independent seeds. It remains +0.0154 s away from the preserved curriculum reference (0.3915 s), so the extra action heads do not make the joint policy the best learned controller. The joint policy does not meet the individual target either: its worst-patient time-average is 0.727 s. The update-500 checkpoint is 1.166 s, far worse than the validation-selected one, so the 500-update run is unstable and the validation-selected checkpoint is the one reported.
<!-- generated:joint:end -->

The result is mixed and is reported as such. Joint control is clearly the better
of the two learned arms: it beats the matched architecture-v3 control by
0.16 s (28 %), which shows that the sampling-rate and association heads are
learning something useful rather than adding noise. It does not beat the
preserved curriculum controller (0.407 s against 0.392 s), and it does not meet
the individual target, with a 0.727 s worst-patient time-average. The
validation-selected checkpoint is also far better than the update-500
checkpoint (1.166 s), so the run is unstable over 500 updates; the
validation-selected one is the checkpoint that would be deployed, and even it is
not an improvement over the preserved controller.

The honest reading is therefore: joint control pays off against a matched
control, but the extra action space does not yet earn its place against the
strongest existing learned policy, and it does not solve the tail. The
heuristic deployment in section 12 remains the recommended configuration. The
learned controller is preserved as a research artifact, not adopted.

![Joint-control training curves and the independent-seed comparison](joint-control.png)

## 14. Rectenna calibration evidence

The rectenna model is a lookup table produced by an ngspice transient sweep of
the single-diode rectifier in `validation/rectenna.cir` at 5.8 GHz, from −95 to
+10 dBm. The table is preserved at
`wardrl/hospital/data/rectenna-5p8ghz.csv`.

| Quantity | Value |
|---|---|
| Sweep points | 22 (−95 to +10 dBm) |
| Consistency checks | all pass (monotone DC and voltage, DC ≤ absorbed ≤ available) |
| Peak RF-to-DC efficiency | 14.74 % at +10 dBm |
| Efficiency at −10 dBm | 1.7 % |
| Efficiency at −20 dBm | 0.09 % |
| Fitted sensitivity threshold | 5.78 × 10⁻⁴ W |
| Fitted saturation power | 0.95 W |
| Fitted maximum efficiency | 0.157 |
| ngspice available on this machine | no |

![Rectenna DC output and efficiency against input power](fig-rectenna-curve.png)

The fitted sensitivity threshold, 0.58 mW (−2.4 dBm), is the decisive number:
below it the rectifier produces essentially nothing. The device is an unmatched
50 Ω single-diode rectifier, so its threshold is high and its low-power
efficiency is poor. This is a circuit-simulation result for one netlist, not a
hardware measurement, and it does not establish field efficacy.

ngspice is not installed on this machine and cannot be installed without an
administrator password, so the sweep was not repeated. The preserved table is
the authoritative circuit evidence; `rectenna_validation.py` verifies its
internal consistency and refits the analytic curve used by the simulator
(RMSE 7.6 µW, reported with its large mean relative error at low power). No
physical rectenna was measured, and the report never presents one as measured.

---

## 15. Learned controllers

<!-- generated:training:start -->
All arms share the same 10-ward, 100-bed environment and reward, but each arm uses its own fixed validation episode: the training seed plus 10⁶, 32 intervals (eight simulated seconds), never used for a gradient update. Architecture v3 adds a learned airtime cap (`--packet-options 3`); the control arm uses v3 with the control experiment, the two guided arms use v3 with the geometry prior. Because the validation seeds differ, cross-arm validation differences are indicative, not a matched comparison; the held-out comparison in section 7 is the matched one.

| Arm | Updates | Best validation AoI (s) | At update | Final validation AoI (s) | Final training AoI (s) | Final training PDR (%) | Entropy (last) | Steps/s |
|---|---|---|---|---|---|---|---|---|
| control-s323 | 500 | 0.730 | 1 | 3.693 | 3.412 | 12.2 | 2.61 | 15.6 |
| guided-s321 | 500 | 0.655 | 20 | 2.073 | 1.300 | 62.7 | 2.51 | 15.0 |
| guided-s322 | 500 | 0.642 | 240 | 0.836 | 2.902 | 19.2 | 2.11 | 15.1 |

Per guided arm — `guided-s321`: best validation 0.655 s at update 20, final validation 2.073 s, final training AoI 1.300 s at PDR 62.7%; `guided-s322`: best validation 0.642 s at update 240, final validation 0.836 s, final training AoI 2.902 s at PDR 19.2%.

The validation episode is eight simulated seconds (32 intervals), so it is a weak selection signal: the final-to-best validation ratio is 1.3-3.2×, and the last-20-update training AoI is 1.62 s for `guided-s321`, 2.72 s for `guided-s322`, which never approaches the working regime of the preserved controller.

The preserved curriculum checkpoint remains the reference learned controller: 0.732 s weighted AoI at reuse 1. The new arms score `guided-s321` 0.788 s; `guided-s322` 6.214 s on the same held-out seeds. This is a negative result for the new packet-option action space and is not tuned away.

The telemetry also shows the failure mode: the entropy of the categorical policy stays near 2.1-2.5 nats to the end of training, the value loss remains between 10 and 35, and the clip fraction reaches 0.14-0.31. The policy is still exploring and the critic has not settled when the run stops. A longer schedule might converge, but it would not be a matched comparison with the preserved 500-update controller.
<!-- generated:training:end -->

---

## 16. Battery capacity and 24 h operation

The earlier energy study reported that the historical 5 J sensor cell lasts
0.64 h. That number answers a different question from the deployment one: how
long the original parameter survives, not how long a practical cell lasts. The
battery study separates the two. It re-runs the preserved closed-loop workload
on seeds 1001-1003 for each architecture and reads the mean per-patient net
power from the simulator, so freshness is re-measured for every row rather than
assumed.

<!-- generated:battery:start -->
<!-- generated:battery:end -->

Two conclusions follow. First, the 24 h target is met by practical primary
cells at unchanged freshness: a CR2032 with the always-on radio already lasts
313 h, and duty cycling with transmission power control raises the best
practical case to 2335 h with a 0.0007 s freshness change. The target is *not*
met by a 10 J thin cell, which lasts 3.6 h. Capacity and duty cycle are
therefore separate deployment decisions, and both are reported.

Second, energy neutrality is still not reachable. Even the most efficient
architecture needs 5.8 × 10⁻⁴ W of harvested power, while the best charger
placement measured in section 11.4 supplies 2.53 × 10⁻⁹ W, a shortfall of
about five orders of magnitude. Battery life is finite in every configuration,
and the report does not describe the deployment as self-powered. These are
model constants, not measurements of a physical cell; no battery was
discharged on hardware.

---

## 17. Handover reduction and the freshness trade-off

Best-instantaneous-SINR association reassociates patients whenever a neighbour
becomes slightly stronger. Under the tail-optimised workload that produces
about 1000 handovers in a 200-interval run. Three controls are tested: a dB
hysteresis on the current AP, a minimum residence time, and an additive
switching penalty. The hysteresis is a true decibel margin: the association
metric is `log1p(SINR)`, so adding `dB · ln 10 / 10` is equivalent to requiring
the new AP to beat the current one by that many dB.

<!-- generated:handover:start -->
<!-- generated:handover:end -->

The trade-off is explicit. A 1.5 dB margin on the eight-channel plan removes
51 % of handovers on independent seeds and still meets the 0.450 s tail and
99 % PDR targets, at 0.435 s versus 0.425 s without hysteresis. A 2 dB margin
removes about 91 % but pushes the worst-patient time-average to 0.519 s, which
misses the freshness target. The aggressive settings that remove essentially
all handovers (3-6 dB, multi-second residence) cost 0.8-1.2 s of tail. The
selected configuration is a measured compromise, not a free improvement, and
the preserved closed-loop point is retained alongside it.

---

## 18. Spectrum and channel-count feasibility

Reuse factor *R* assumes *R* orthogonal channels exist. The traffic does not
need much bandwidth: 0.986 samples per patient per 0.25 s at 1024 bits is
4.0 kbit/s per patient, 0.40 Mbit/s for 100 beds, about 6 % of one 6.5 Mbit/s
HT20 channel. The binding constraint is therefore channel *count*, not rate.

<!-- generated:spectrum:start -->
<!-- generated:spectrum:end -->

Four 20 MHz channels fit the 2.4 GHz ISM band only where channel 13 is
permitted (ETSI); under FCC rules channels 1-11 leave three non-overlapping
20 MHz channels. The eight-channel plan used by the tail-optimised
configuration therefore requires 5 GHz. The deployment proposal keeps a
three-channel 2.4 GHz fallback whose tail is 0.463 s rather than 0.435 s. This
is a regulatory deployment constraint, not a modelling assumption, and
adjacent-channel leakage is not modelled, so the plan leaves a channel between
co-channel cells.

---

## 19. Static and dynamic infrastructure lifecycle

The mandatory topology is one passive RIS and one dedicated RF charger per
ward, and one rectenna, battery and sensor per bed. The lifecycle study
exercises that invariant while the simulation runs. Dynamic mode adds a ward,
adds a bed, removes that bed and removes that ward; static mode must reject the
same operations.

<!-- generated:lifecycle:start -->
<!-- generated:lifecycle:end -->

In dynamic mode the export counts track every change and existing patient state
survives, so no restart is needed; mean AoI stays near 0.25 s and PDR near
99.3-99.7 % across the five stages. In static mode all four operations are
rejected and the counts do not move, which is the intended commissioning
behaviour. The export invariant is checked at every stage: RIS count equals
ward count, charger count equals ward count, and rectenna, battery and sensor
counts each equal bed count.

---

## 20. Matched ns-3 packet-level experiment

The historical validator stored a 30 % PDR run for the 100-station hospital and
100 % for small runs, while the Python model reports about 99 %. The matched
experiment runs the full matrix of propagation mode, channel plan and offered
load so the difference is decomposed instead of asserted.

<!-- generated:ns3matched:start -->
<!-- generated:ns3matched:end -->

The 30 % figure is the RIS-only link: with no direct path, 27-30 % of 128-byte
802.11n frames are delivered in both channel plans. Adding the direct path
raises delivery to 86-88 %. On a single channel at the historical 0.05 s
interval, combined delivery falls to 49 % because of collisions and airtime,
while the eight-channel plan holds 88 %. The Python model's 99 % is therefore
optimistic by 11-13 points at hospital scale, because it treats delivery as a
per-packet SINR threshold without MAC contention, retries or collisions. The
packet simulation is the stricter evidence; the model's PDR is a best case.

---

## 21. Stabilised MAHDRL campaign

The first joint-control campaign collapsed after update 200: validation AoI
rose from 0.39 s to 1.72 s while training reward drifted downward. The
stabilised campaign changes only optimisation, not the action space or the
workload: learning rate 1 × 10⁻⁴, entropy coefficient 0.01, target
normalisation for the critic, and gradient clipping at 0.5. Two arms were
trained for 500 updates, a joint arm (seed 341) and a matched architecture-v3
control (seed 342).

<!-- generated:stabilized:start -->
<!-- generated:stabilized:end -->

Lowering the learning rate and normalising the target slowed the collapse but
did not remove it: the joint arm still reached 1.717 s at update 241 and stayed
there, while the control arm held 0.395 s. On independent seeds the learned
controllers do not beat the heuristic deployment. The preserved curriculum
checkpoint and the heuristic configuration remain the recommendation, and the
campaign is reported as a negative result rather than tuned until it appears to
win.

---

## 22. Threats to validity

1. **Synthetic traffic and priorities.** Priorities change with a Bernoulli
   probability of 0.002 per interval and are exogenous by construction. Real
   clinical urgency is not a random process; the weighted AoI ordering is a
   research proxy.
2. **Analytic channel model.** Narrowband, Rician fading with 2 dB spread,
   BPSK with a closed-form error probability, and a single aggregate stream per
   bed. There is no OFDMA scheduler, no association protocol and no capture
   effect. The ns-3 cross-check models collisions and retries but is still a
   fixed-loss abstraction of the RIS channel.
3. **Frequency-flat RIS.** One phase profile is assumed to serve both the
   5.8 GHz charging band and the communication band. Mutual coupling, element
   patterns and measured isolation are not modelled.
4. **Energy.** See section 10. The model is not energy-neutral, and the battery
   horizon bounds every claim.
5. **Statistics.** Three held-out seeds per controller. Between-seed standard
   deviation is 0.010–0.015 s for the heuristic and demand-capped controllers in
   the working regime, and 0.07–0.08 s for the learned controllers. Differences
   below about 0.02 s are not resolved, so reuse-3 scheduler differences are a
   tie, not a ranking.
6. **Learned controllers.** The new architecture trained for 500 updates is not
   better than the preserved 500-update curriculum controller, and the stabilised
   joint arm still collapses. This is reported as a negative result rather than
   tuned away (sections 15 and 21).
7. **Single machine.** CPU-only, one process, 6 PyTorch threads. Run-to-run
   variation from threading is not characterised; seeds are fixed.

---

## 23. Reproduction

```bash
cd ~/Documents/CNNP/PROJECT
scripts/run-final-research.sh              # full pipeline, resumable
scripts/run-final-research.sh --quick      # smoke version, minutes
scripts/run-final-research.sh --after-training
```

Individual stages:

```bash
.venv/bin/python -m wardrl.hospital.energy_analysis
.venv/bin/python -m wardrl.hospital.rectenna_validation --rerun
.venv/bin/python -m wardrl.hospital.ablation --seeds 911 912 913 --steps 200
.venv/bin/python scripts/channel_evidence.py
.venv/bin/python -m wardrl.hospital.sampling_analysis
.venv/bin/python -m wardrl.hospital.placement_analysis
.venv/bin/python -m wardrl.hospital.tail_analysis
scripts/run-final-training.sh
scripts/train-joint.sh                     # two joint-control arms, 500 updates
.venv/bin/python scripts/evaluate_joint.py
.venv/bin/python -m wardrl.hospital.battery_study
.venv/bin/python -m wardrl.hospital.handover_study
.venv/bin/python -m wardrl.hospital.spectrum_study
.venv/bin/python -m wardrl.hospital.topology_lifecycle
.venv/bin/python scripts/ns3_matched.py
.venv/bin/python scripts/evaluate_stabilized.py
.venv/bin/python -m wardrl.hospital.final_evaluation
scripts/build-ns3.sh                       # compile the ns-3 3.44 validation binary
.venv/bin/python -m wardrl.hospital.ns3_validate --scenario B --seed 801
.venv/bin/python scripts/final_figures.py
.venv/bin/python scripts/build_final_report.py
.venv/bin/python scripts/fill_report_sections.py
.venv/bin/python scripts/build_word_report.py
scripts/audit-storage.sh
```

Stage outputs land under `outputs/final-research/`. Training resumes from
`latest.pt`; ablation and evaluation reuse completed per-run JSON files, so a
killed run costs only the work in flight. The manifest
(`outputs/final-research/MANIFEST.json`) records size and SHA-256 of every
delivered file.

---

## 24. Unfinished work and unmet targets

<!-- generated:unfinished:start -->
The following items are unfinished, unmet or outside what this repository can establish. They are stated here rather than omitted.

1. **The weighted 400 ms target is met under the closed-loop workload and the individual 500 ms target is met for every patient's time average, but not for every instant.** Independent seeds 1001-1003 give 0.381 s weighted and a 0.463 s worst-patient time-average with 100 % of patients under 0.5 s, using reuse 4, SINR association and the `fair` scheduler. Instantaneous per-patient peaks still reach 1.25 s. Under the periodic workload used for the controller comparison the best mean remains about 0.534 s; the two results are reported separately and must not be conflated.
2. **Energy neutrality fails by many orders of magnitude at every placement.** The calibrated rectenna rectifies femtowatts against milliwatt consumption at the modelled geometry. The best placement studied (12 x 8 m ward, RIS and charger beside the beds, 256 elements, 4 W EIRP) still requires 888 kW EIRP, 2.2 x 10^5 times the ceiling, and sustains 2.5 nW of average node power. No AoI or delivery result is an energy-neutral steady state; all are conditional on the 5 J initial charge (0.6-1.2 h of operation).
3. **Scenarios H (AP failure plus blockage) and `heavy` (12 kbit/s budget) remain outside the operating regime** at 7.6-8.1 s and 1.4 s weighted AoI with 21-44 % PDR. Capacity and coverage, not scheduling, bind there.
4. **The new architecture-v3 learned controller underperforms** the preserved curriculum controller and is reported as a negative result (section 15).
5. **ns-3 and ngspice were re-run, and the results differ in scope.** ns-3 3.44 was compiled from the installed wheel and reproduces the six historical runs bit-for-bit (deterministic seeds). A fresh 100-station scenario C run gives 30 % PDR under the ns-3 protocol stack, which is a packet-level result and is not comparable to the Python model's 100 %. ngspice 47 re-runs the 22-point rectenna sweep with all points passing. Neither result is a hardware measurement.
6. **Three held-out seeds per controller.** Between-seed standard deviation is 0.010-0.015 s for heuristic and demand-capped controllers, and 0.07-0.08 s for learned controllers, so differences below about 0.02 s are not resolved. Reuse-3 scheduler differences are a tie, not a ranking.
7. **Hardware evidence is absent.** Every number is model or circuit simulation. No physical RIS, rectenna or ward measurement was performed.
8. **Predictive scheduling was implemented and measured as a null result.** The one-step lookahead changes weighted AoI by less than 0.001 s because, at reuse 4 with SINR association, scheduling order is not the binding constraint. Joint MAHDRL control was implemented as architecture v4 and trained for 500 updates per arm; its outcome is the measured comparison in section 13, not an expectation. The preserved curriculum checkpoint remains the reference learned controller.
9. **Nothing is committed or pushed.** The working tree contains the new code, artifacts and documents; `git status` is the authoritative list.
<!-- generated:unfinished:end -->

---

## Appendix A. File map

| Path | Contents |
|---|---|
| `wardrl/hospital/sim.py` | shared environment, priorities, energy, AoI |
| `wardrl/hospital/radio.py` | passive RIS geometry, codebooks, objectives |
| `wardrl/hospital/topology.py` | wards, beds, AP planning, static/dynamic modes |
| `wardrl/hospital/learning.py` | hierarchical actor-critic, observations, reward |
| `wardrl/hospital/train.py` | PPO trainer with checkpoint and resume |
| `wardrl/hospital/benchmark.py` | scenarios A–J, policies, metrics |
| `wardrl/hospital/ablation.py` | factor sweeps reported in sections 4–6 |
| `scripts/channel_evidence.py` | interference, SINR and packet-success measurement |
| `wardrl/hospital/final_evaluation.py` | held-out comparison, CIs, traces |
| `wardrl/hospital/energy_analysis.py` | link budget, sensitivity, live balance |
| `wardrl/hospital/rectenna_validation.py` | calibration checks and refit |
| `wardrl/hospital/sampling_analysis.py` | sampling-workload matrix (section 11) |
| `wardrl/hospital/placement_analysis.py` | charger/RIS placement and ultra-low-power sweep |
| `wardrl/hospital/api.py` | shared backend for the two localhost sites |
| `outputs/final-research/` | all measured artifacts, figures, tables |
| `docs/FINAL_RESEARCH_REPORT.md` | this report |
| `docs/FINAL_RESEARCH_REPORT.docx` | Word version, same content |
| `REVIEW_HANDOFF.md` | claims-to-evidence map for an independent reviewer |

## Appendix B. Exact historical 100-bed benchmark configuration

```text
topology      10 wards × 10 beds, 20 installed APs, 10 RIS, 10 chargers
interval      0.25 s
rates         ward 96 kbit/s, AP 64 kbit/s, patient max 32 kbit/s
packet        1024 bit, queue 6
priorities    5 normal / 3 moderate / 2 critical initially, p(change) = 0.002
weights       1 / 5 / 10
deadlines     8 s / 4 s / 2 s
sampling      1.5 s / 0.75 s / 0.25 s
battery       10 J capacity, 5 J initial
energy        idle 0.4 mW, sample 80 µJ, processing 20 µJ, transmit 300 µJ, receive 25 µJ
harvesting    pmu 0.8, charge 0.9, charger 1 W with 0 dBi gain, duty 0.5
RIS           64 elements, 2-bit phases, 5 cm spacing, 5.8 GHz charging
fading        Rician K = 12, σ = 2 dB
evaluation    seeds 801–803, 400 intervals, scenario C
ablation      seeds 911–913, 200 intervals, scenario C
```

---

## 15. ICU integration and six-hour outage study (December 2026 addendum)

The selectable historical benchmark remains 10 wards/100 beds/20 APs. The
current ICU configuration is 11 wards: ten general wards with 100 beds and 20
data APs, plus Ward 11 (ICU) with ten beds and exactly three dedicated data APs
(AP-1/AP-2 active, AP-3 redundant). It has 11 passive RIS panels, 11 dedicated
RF charging antennas, and 110 sensor/rectenna/battery chains. Each ward uses a
single shared RIS phase state per interval. ICU priority is pinned to Critical
in the simulator; manual priority requests and policy actions cannot downgrade
it. General-ward priority remains exogenous and may change under the configured
synthetic workload.

| Resource | General wards | ICU | Total |
|---|---:|---:|---:|
| Wards | 10 | 1 | 11 |
| Beds / sensors / rectennas / batteries | 100 | 10 | 110 |
| Data access points | 20 | 3 | 23 |
| Passive RIS panels | 10 | 1 | 11 |
| Dedicated RF charging antennas | 10 | 1 | 11 |

The ICU held-out evaluation used identical 110-bed configuration, four-channel
model reuse, adaptive closed-loop workload, 200 intervals and seeds 1001–1003.
The fair heuristic produced hospital weighted AoI 0.387–0.390 s, ICU mean AoI
0.387–0.390 s, ICU PDR 100% in these three short runs, and hospital PDR
99.981–99.986%. EDF produced hospital weighted AoI 0.399–0.404 s. The preserved
curriculum checkpoint produced 0.391–0.394 s; stabilized joint s341 produced
0.402–0.406 s; control s342 produced 0.398–0.403 s. These are descriptive,
short-run simulator results, not evidence that the heuristic guarantees PDR or
that the learned policies improve it. ICU AoI below 200 ms is unmet. No result
in this evaluation certifies clinical monitoring.

| Controller | Hospital weighted AoI mean ± SD (s) | Hospital PDR mean (%) | ICU mean AoI (s) | ICU PDR mean (%) |
|---|---:|---:|---:|---:|
| Fair heuristic | 0.3888 ± 0.0015 | 99.9828 | 0.3891 | 100.000 |
| Earliest deadline first | 0.4023 ± 0.0027 | 99.9762 | 0.4032 | 100.000 |
| AoI heuristic | 0.3899 ± 0.0017 | 99.9813 | 0.3908 | 100.000 |
| Geometry + fair | 0.3888 ± 0.0015 | 99.9828 | 0.3891 | 100.000 |
| Preserved curriculum checkpoint | 0.3928 ± 0.0017 | 99.9812 | 0.3935 | 100.000 |
| Stabilized joint s341 | 0.4049 ± 0.0025 | 99.9713 | 0.4090 | 99.982 |
| Stabilized control s342 | 0.4012 ± 0.0026 | 99.9794 | 0.4008 | 100.000 |

Each row aggregates three seeds. These narrow observed seed spreads do not
replace broader uncertainty analysis or longer simulation runs. `geometry +
fair` is an ablation of a heuristic RIS action and is not a learned controller.

### 15.1 AP failure and handovers

Ward 11 has a modeled application budget of 64 kbit/s per AP. The ten ICU
streams offer 51.2 kbit/s in aggregate under the evaluated 0.2 s packet interval
(10 × 1024 bit / 0.2 s). Thus one AP has a nominal 12.8 kbit/s or 25% application
budget margin in this model, before protocol overhead and channel contention.
That is an application-level cap, not measured Wi-Fi goodput. A single active
AP failure leaves the other active AP; failure of both causes AP-3 failover
after one control interval. The 200-step single-seed tests show AP-3 activation
and successful delivery in the modeled workload, but are not a reliability
qualification. Server failure causes AoI to rise while local buffering
continues; buffered data are counted separately from live PDR. In the 15 s
server-failure trace, the ten ICU buffers peaked at ten records with no overflow;
live PDR fell to 94.7% during the outage and reached 100% cumulatively after
restoration. No historical record had been uploaded by the end of that fully
loaded 50 s trace: the scheduler prioritized current readings and there was no
residual packet credit. Eventual buffered delivery is modeled as separate
additional packets using leftover credit and TX energy; capacity for a backlog
is not guaranteed under saturated service.

The handover sweep reduced handovers by 51.7% for the 1.5 dB hysteresis choice
(1013 to 489.3 mean across held-out seeds), but its worst-patient mean AoI was
0.4525 s and PDR 98.93%. It therefore fails the combined acceptance criteria
of worst-patient AoI below 450 ms and PDR above 99%, and is not selected. The
preserved fair policy has 0.4633 s worst-patient mean, 0.3805 s weighted AoI
and 99.998% PDR on those seeds. No handover candidate met every threshold.

### 15.2 Six-hour sensor battery validation

The 16.67 J sizing estimate was tested for a full 21,600-second outage with all
110 sensors, seed 701, 0.25-second steps and the unchanged adaptive workload.
Only 47 sensors remained above modeled cold-start at the end. The first patient
fell below operating voltage at 12,170 s; first complete depletion was 13,830.5
s (3.84 h). Mean observed runtime was 20,706.8 s (right-censored at six hours
for survivors), ICU mean runtime 19,984.7 s and ICU minimum 16,171.5 s. The
generated-packet PDR was 99.99996%, but this is misleading without outage data:
patients stop generating packets when battery-depleted. The separate attempt
success ratio was 90.56%, outage flags totaled 805,677, weighted AoI reached
2,099.6 s, and net battery change was −1,719.6 J. This is a failed six-hour
service test.

A common 32 J capacity is used for both cohorts in this iteration. The modeled
usable-state threshold is 0.01 J; nominal leakage is 1 µW, idle-state draw
0.4 mW, sleep draw 5 µW, active draw 1 mW, sample cost 80 µJ, processing cost
20 µJ, transmit cost 300 µJ, receive cost 25 µJ and retransmission cost 15 µJ.
Power-management and battery charge efficiencies are 0.8 and 0.9. From the
seed-701 six-hour battery deltas, net draw averaged 0.794 mW per general sensor
and 0.916 mW per ICU sensor. These simulator parameters are not measurements of
a selected sensor or cell. The model stores energy only: nominal 32 J equals
8.89 mWh, and the 0.01 J cold-start threshold leaves 31.99 J (8.886 mWh) of
nominal usable energy from full charge. No cell voltage, chemistry,
voltage-versus-state curve or mAh rating is specified, so a real battery part
cannot be sized from this simulation alone. Voltage/capacity tolerance,
cold-temperature performance, ageing and reserve requirements still need
hardware characterization.

A full six-hour run at 32 J, seed 701, completed with all 110 sensors
above cold-start and no sensor outage flags. Minimum/mean/maximum runtime were
all 21,600 s (right-censored at the test horizon). Mean final battery was
14.603 J and minimum 2.515 J; ICU mean/minimum final battery was 12.219/7.180 J,
and general-ward mean/minimum was 14.841/2.515 J. Hospital weighted AoI was
0.2615 s. Generated-packet PDR was 99.99999%; per-attempt success was 89.46%
because the link retries. Total battery change was still −1,913.68 J (about
−17.4 J per patient), so this is battery-supported six-hour operation, not RF
energy neutrality. The project config now uses a 32 J cell at full initial
charge. Independent 32 J seeds 702 and 703 also completed with 110/110 sensors surviving.
Across seeds 701–703, all patients remained above cold-start through 21,600 s;
per-patient minimum/mean/maximum runtime is right-censored at 21,600 s in every
run. Minimum final battery energy ranged 2.515–4.280 J; mean final energy ranged
13.693–14.603 J; net hospital battery change was −1,913.7 to −2,013.8 J.
Across these three seeds, general-ward mean remaining energy averaged 14.497 J
per sensor and ICU mean remaining energy averaged 12.202 J; ICU patients therefore
had the larger modeled discharge under this workload.
These three modeled runs support nominal six-hour battery-backed operation for
this workload and initialization, but do not establish a field safety margin,
unit variability or reliability guarantee. The approximately 7.9%
minimum residual charge is not a validated real-world safety margin. Earlier
24-hour studies remain historical evidence.

### 15.3 Infrastructure outage assumptions

The infrastructure tracker models a 974 W initial site load (23 APs at 15 W,
11 PoE switches at 30 W, server 200 W, 11 RIS controllers at 5 W and 11 chargers
at 4 W). These are engineering assumptions. Its six-hour outcomes were: UPS
plus 5 kW generator maintained all 23 APs and the server; 500 Wh UPS alone
exhausted at 1665 s (27.75 min); no emergency source shed all loads at 1 s;
generator fuel limited to 0.1 h with UPS exhausted at 3513 s; and a modeled
60-second mains interruption restored without server shutdown. Infrastructure
energy was 5.844 kWh for six hours. A real deployment needs measured equipment
loads, conversion losses, generator fuel/start performance, battery ageing and
load transients; these modeled capacities are not a certified UPS specification.
At the modeled 974 W load, a 10 s generator-start bridge requires about 2.71 Wh
delivered to the load, or 3.01 Wh nominal battery-side energy at 90% UPS
efficiency before reserve and transient allowances. The modeled 500 Wh UPS is
therefore a 27.75 min autonomy assumption, not a requirement derived from the
10 s bridge alone. A real sizing must use measured peak/continuous loads,
conversion losses and the selected generator start/failure policy.
The modeled 24 generator-fuel hours mean 120 kWh inventory (24 h at the 5 kW
rating), not measured fuel burn. With the code's linear watt-hour accounting,
that inventory lasts substantially longer at the 974 W modeled load; real
generator idle fuel consumption and efficiency curves are not represented.

### 15.4 Packet and circuit revalidation

Fresh ns-3 3.44 validation distinguishes propagation modes and reuse. The
historical ~30% figure was the passive-RIS-only path; in matched 100-bed, 20 Hz,
single-channel runs on seeds 1201–1203, combined direct-plus-RIS PDR averaged
99.971% (range 99.950–99.981%) while reflected-only averaged 29.534%
(28.592–30.004%). In the 110-bed topology the corresponding means were
99.960% and 29.902%. Thus the approximately 30% result is reproduced by
reflected-only propagation, whereas the Python model evaluated the combined
path. Three-/four-channel combined reuse means were 99.998%/99.992% at 100 beds
and 99.998%/99.932% at 110 beds; channels are modeled as isolated instances,
without adjacent leakage. Replaying seed 1301 under the current helper produced 99.944% combined and
30.004% reflected-only PDR. Thus the historical seed-1301 combined result of
49.35% is not reproducible from the current recorded source/configuration; its
provenance or implementation difference is unresolved because the historical
binary/source hash and full run configuration were not preserved. The 30%
mode discrepancy is reproduced, while the 49% result remains an evidence
provenance limitation. Results are short packet simulations and not hardware measurements. Raw
matched rows are under `outputs/final-research/icu-research/ns3-high-load-matched/`.

ngspice 47 was rerun at the current environment and reproduced the 22-point,
5.8 GHz circuit sweep with all calibration checks passing. Peak simulated
RF-to-DC efficiency remains 14.74% at +10 dBm; fitted sensitivity is 0.578 mW.
There is no physical rectenna measurement. At the modeled ward link, harvested
RF/DC remains many orders of magnitude below sensor load, so battery operation
is battery-supported rather than RF-energy-neutral.

### 15.5 Spectrum, software and outstanding work

The offered load calculation is about 0.444 Mbit/s for 110 beds. The nominal
India 2.4 GHz planning model admits four 20 MHz channel centers only subject to
local channel rules; the model assumes channel orthogonality and does not measure
spectral-mask compliance or adjacent-channel interference. Three-channel reuse
is the conservative 2.4 GHz fallback; four-channel reuse requires local
permission for channel 13. Use of four channels must be validated with selected
radios and regulatory conditions before deployment. India's DoT NFAP-2025
identifies 2400–2483.5 MHz low-power use as license-exempt subject to G.S.R.
45(E) conditions; it does not validate this particular hospital equipment or
its adjacent-channel plan ([DoT NFAP-2025, IND 28](https://www.dot.gov.in/static/uploads/2026/02/b110cdc386d3a4e41c8483d7ffd7c410.pdf#page=223)).

The final repository suite passed all 205 collected tests; Matplotlib emitted
upstream Pyparsing deprecation warnings. Both localhost sites were exercised against their shared live simulator: start/stop, suspend/resume,
ICU topology and immutable priority, one-AP and two-AP failover, mains cut and
restoration, and live telemetry all passed. These controls do not establish
human-factors usability. The ICU-aware seed-343 MAHDRL campaign completed 500 updates. On held-out
seeds 1001–1003, the best-validation checkpoint averaged 0.4238 s weighted
AoI, 0.945 s worst-patient mean AoI and 99.959% PDR; the update-500 checkpoint
averaged 0.4980 s, 1.521 s and 99.935%, respectively. Both underperformed the
matched fair heuristic (0.3888 s, 0.565 s, 99.983%) and were not promoted. The
validation-best checkpoint was saved at update 4, illustrating that training
return and checkpoint validation are unstable and the short fixed validation
episode is insufficient for confident selection. The fair heuristic remains
the selected reference.

### Final ICU objective scorecard
These values are derived from the linked raw artifacts. Status distinguishes sampled simulated success from engineering or clinical qualification.
| Objective | Previous | Current result | Target | Status | Evidence |
|---|---|---|---|---|---|
| 110-bed ICU topology | 100 beds | 11 wards; 110 beds; 23 APs; 11 RIS; 11 chargers | exact mandatory topology | achieved | `configs/hospital_v2.json; live website test` |
| Hospital weighted time-average AoI | 0.381 s (historical 100-bed fair benchmark) | 0.388766 s mean across seeds 1001-1003 | <0.400 s | achieved | `icu-research/evaluation-110-final/summary.json` |
| Worst-patient mean AoI | 0.463 s (historical benchmark) | 0.549583 s mean across seeds 1001-1003 | <0.450 s | unmet | `icu-research/evaluation-110-final/summary.json` |
| Hospital PDR | 100% in historical short benchmark | 99.98284% mean across seeds 1001-1003 | >99% | achieved | `icu-research/evaluation-110-final/summary.json` |
| ICU mean AoI | not separately evaluated | 0.389083 s mean across seeds 1001-1003 | <0.200 s research target | unmet | `icu-research/evaluation-110-final/summary.json` |
| ICU PDR | not separately evaluated | 100.00000% mean across seeds 1001-1003 | >=99.99% research target | achieved in sampled runs | `icu-research/evaluation-110-final/summary.json` |
| Instantaneous patient AoI peak | about 1.25 s historical benchmark | 2.250 s maximum across seeds 1001-1003 | reduce toward 0.500 s | unmet | `icu-research/evaluation-110-final/summary.json` |
| Six-hour 32 J sensor outage, seed 701 | 16.67 J failed | 110/110 above cold-start; minimum final 2.515 J; net -1913.7 J | 110/110 survive 21,600 s | achieved in modeled seed | `outputs/final-research/icu-research/outage-6h-32j/six-hour-outage.json` |
| Six-hour 32 J sensor outage, seed 702 | 16.67 J failed | 110/110 above cold-start; minimum final 4.280 J; net -2013.8 J | 110/110 survive 21,600 s | achieved in modeled seed | `outputs/final-research/icu-research/outage-6h-32j-seed702/six-hour-outage.json` |
| Six-hour 32 J sensor outage, seed 703 | 16.67 J failed | 110/110 above cold-start; minimum final 3.862 J; net -1917.4 J | 110/110 survive 21,600 s | achieved in modeled seed | `outputs/final-research/icu-research/outage-6h-32j-seed703/six-hour-outage.json` |
| Observed backup duration across completed 32 J seeds | 16.67 J: first depletion at 13,830.5 s | per-patient minimum range 21600–21600 s; mean patient runtime range 21600–21600 s | 21,600 s nominal | horizon-censored; no real-world guarantee | `outputs/final-research/icu-research/outage-6h-32j/six-hour-outage.json; outputs/final-research/icu-research/outage-6h-32j-seed702/six-hour-outage.json; outputs/final-research/icu-research/outage-6h-32j-seed703/six-hour-outage.json` |
| ICU-aware MAHDRL candidate | fair heuristic 0.3888 s weighted AoI | 500 updates; best and latest held-out checkpoints underperformed fair heuristic | matched held-out improvement | unmet; checkpoint not promoted | `icu-research/evaluation-110-final/summary.json; training/icu-joint-s343/` |
| Handover reduction with joint QoS | baseline handovers | 51.7% fewer at 1.5 dB hysteresis; worst-patient AoI 0.4525 s and PDR 98.93% | >=50% reduction, AoI <0.450 s, PDR >99% | unmet jointly; candidate rejected | `icu-research/handover-v2/handover-study.json` |
| RF energy neutrality | harvested power nW vs sensor mW | negative net battery energy in all completed six-hour 32 J runs | >=0 J net balance | unmet | `icu-research/outage-6h-32j-seed*/six-hour-outage.json; rectenna-validation/` |
| ns-3 20 Hz single-channel PDR (historical-100-bed) | historical seed-1301 combined 49.35%; reflected-only about 30% | combined mean 99.971% range 99.950–99.981%; reflected-only mean 29.534% | matched packet-level validation and discrepancy explanation | mode mismatch reproduces 30%; historical combined result not reproducible with current provenance | `icu-research/ns3-high-load-matched/summary.csv; icu-research/ns3-high-load-matched/seed1301-replay/summary.json; outputs/final-research/ns3/ns3-matched-summary.json` |
| ns-3 20 Hz single-channel PDR (icu-110-bed) | historical seed-1301 combined 49.35%; reflected-only about 30% | combined mean 99.960% range 99.943–99.972%; reflected-only mean 29.902% | matched packet-level validation and discrepancy explanation | mode mismatch reproduces 30%; historical combined result not reproducible with current provenance | `icu-research/ns3-high-load-matched/summary.csv; icu-research/ns3-high-load-matched/seed1301-replay/summary.json; outputs/final-research/ns3/ns3-matched-summary.json` |
| Six-hour emergency infrastructure supply | no ICU backup requirement | modeled load 974 W; UPS+5 kW generator sustained 6 h; UPS-only 27.75 min | support APs, switches, server and chosen powered subsystems through outage | achieved only under stated engineering assumptions | `icu-research/infrastructure-power/summary.csv` |
| Software and website verification | 197-test baseline | 205 tests passed; both localhost apps exercised against live simulator controls, with isolated API coverage in tests | complete suite and functional control/telemetry checks | achieved | `icu-research/test-suite-final.log; tests/test_hospital_api.py; scripts/verify_live_websites.py` |

### Figures from recorded ICU iteration outputs

![Battery state during 16.67 J and 32 J six-hour outages](icu-battery-outage.png)

![General and ICU remaining battery energy](icu-battery-by-class.png)

![Held-out hospital AoI by controller](icu-controller-aoi.png)

![Handover reduction and PDR trade-off](icu-handover-tradeoff.png)

![ICU AP failover time series](icu-ap-failover.png)

![Matched ns-3 packet delivery](icu-ns3-pdr.png)

![Matched 20 Hz ns-3 propagation and channel reuse](icu-ns3-pdr-20hz-matched.png)

![Nominal three- and four-channel reuse widths](icu-spectrum-reuse.png)

![Modeled RF-to-DC power compared with sensor load](icu-energy-gap.png)

![ngspice rectenna calibration sweep](icu-rectenna.png)

## Incremental study: intra-interval delivery timing and balanced AP association

This section records a new matched Python-model study. It does not replace the
historical slot-end benchmark or any retained checkpoint. The controller
settings were evaluated for 200 intervals (50 simulated seconds) on a 110-bed
hospital with three-channel reuse and the same adaptive closed-loop sampling
workload. The event-timing model serializes packet completion within each ward
using payload bits divided by the modeled effective link goodput. It computes
server AoI at that modeled delivery instant. This improves temporal resolution
over slot-end accounting; it is not an IEEE 802.11 MAC model and is not a
packet-level measurement. The default historical simulator remains slot-end.

| Policy and timing | Seeds | Hospital weighted AoI (s) | ICU mean AoI (s) | Worst-patient mean AoI (s) | Hospital PDR | ICU PDR | Deadline violations |
|---|---:|---:|---:|---:|---:|---:|---:|
| Fair, slot-end | 1101–1103 | 0.3922 | 0.3932 | 0.6175 | 99.9796% | 99.9827% | 0% |
| Fair, event timing | 1101–1103 | 0.1439 | 0.1451 | 0.3721 | 99.9796% | 99.9827% | 0% |
| Curriculum checkpoint, event timing | 1101–1103 | 0.1482 | 0.1505 | 0.4200 | 99.9763% | 99.9653% | 0% |
| Control s342 checkpoint, event timing | 1101–1103 | 0.1562 | 0.1583 | 0.4712 | 99.9744% | 99.9650% | 0.003% |
| ICU s343 checkpoint, event timing | 1101–1103 | 0.1925 | 0.1867 | 0.8906 | 99.9421% | 99.9819% | 0.039% |

Event timing meets the hospital weighted AoI (<400 ms), ICU mean AoI (<200 ms),
worst-patient average AoI (<450 ms), hospital PDR (>99%) and deadline (<1%)
targets in this short held-out simulator batch. It does **not** meet the
99.99% ICU PDR target. The fair policy's maximum instantaneous ICU peak averaged
1.25 s across seeds, so the approximately 500 ms peak target remains unmet.
An average over only three 50-second seeds is preliminary and does not certify
tail reliability. The learned checkpoints did not outperform the fair heuristic
under these matched conditions; no new checkpoint was trained or promoted.

### Handover association study

Development seeds 701–703 selected balanced association for confirmation on
held-out seeds 1101–1103. Both arms use identical event timing, traffic,
topology and three-channel configuration.

| Candidate | Weighted AoI (s) | Worst-patient mean (s) | Hospital PDR | ICU PDR | Mean handovers | Reduction vs baseline |
|---|---:|---:|---:|---:|---:|---:|
| SINR baseline, held out | 0.1439 | 0.3721 | 99.9796% | 99.9827% | 269.7 | — |
| Balanced association, held out | 0.1473 | 0.3713 | 99.9747% | 99.9478% | 116.3 | 56.9% |

The balanced association candidate meets the ≥50% handover reduction, <400 ms
weighted AoI, <450 ms tail and >99% hospital PDR goals on this held-out batch.
ICU PDR remains below 99.99%. The configuration is available separately at
`configs/hospital_v2_candidate.json`; historical `hospital_v2.json` remains
unchanged. The localhost websites use the candidate configuration by default.

### ns-3 reflected-only update

Fresh ns-3 3.44 runs used 128-byte payloads, an eight-second horizon, 20 Hz
offered traffic, three ward-channel groups, geometry-selected shared RIS codes,
and independent seeds 1301–1302. Direct-only PDR was 100% in all four topology
runs. Reflected-only PDR was 85.82% (100-bed mean) and 84.25% (110-bed mean),
with large AoI (0.54–0.59 s). This is above the historical roughly 30% result,
but it does not reach 99%. The changed channel grouping and RIS code selection
are both part of the configuration, so the difference cannot be attributed to
one factor alone. The combined direct-plus-RIS link remains the robust design;
reflected-only operation is not accepted as a reliable fallback.

Raw records, CSV summaries and 300-DPI PNG figures are stored under
`outputs/final-research/icu-research/{event-driven-heldout,handover-event-dev,
handover-event-heldout,ns3-reflection-20hz-3ch}/`; scientific figures are in
`outputs/final-research/figures/` as 300-DPI PNG files, with plotted data in
the corresponding CSV tables.
The measured battery evidence remains unchanged: three 32 J six-hour simulations
survived on stored energy, with negative net energy and no RF energy neutrality.

![Matched held-out AoI under slot-end and event timing](event-driven-aoi-heldout.png)

![Handover and freshness trade-off](handover-freshness-tradeoff-dev.png)

![Fresh ns-3 reflected-only versus direct-only results](ns3-reflected-vs-direct-20hz.png)

## Final optimization continuation (2026-12-11)

### Reflected-only packet delivery: larger shared passive aperture

A 512-element, 2-bit panel with a modeled 1.20 m square aperture was evaluated in ns-3 using one shared phase vector per ward, three channel groups, the same 110-bed/23-AP topology, 20 Hz traffic, 1024-bit packets and an 8 s duration. The corresponding 64-element geometry/objective sweep had remained below the 99% PDR target. The 512-element minimax phase objective achieved 99.582% mean PDR on development seeds 1601–1602 and 99.636% on independent held-out seeds 1603–1605 (held-out SD 0.261 percentage points; range 99.341–99.835%). In the matched 512-element setup, fixed legacy phase code 1 produced 42.084% on development seeds and 41.705% on held-out seeds. Each ward retained one passive RIS and all modeled reflected power fractions stayed below one.

This is a promising **modeled** result, not a deployment guarantee. The comparison changes the RIS phase objective and uses a large aperture; it does not establish that a 1.2 m panel fits every ward or that the geometry-only channel remains accurate in the near field. The result uses an ns-3 packet stack with RIS-derived path gains; it is not a measured programmable surface or a validation of phase hardware. Raw per-seed data: `outputs/final-research/optimization-20261211/ns3-reflected-codebook-{512dev,512heldout}/codebook-study.{json,csv}`. The smaller-panel results remain preserved beside it.

### Matched Python event timing and packet-level ns-3

The corrected matched experiment used identical 110-bed topology, three-channel grouping, 1024-bit payload, fixed 0.25 s packet-generation interval, 8 s duration, and seeds 1501–1503. Python's event model measured 96.477% reflected-only PDR and 100% combined-path PDR; ns-3 measured 86.562% reflected-only, 100% direct-only and 100% combined-path PDR. The reflected-only difference is about 9.9 percentage points. Python uses a modeled effective-goodput service abstraction; ns-3 includes Wi-Fi contention, retries and packet reception. The reported AoI columns use different estimators (priority-weighted for Python and unweighted mean at the ns-3 server), so they are not treated as a direct AoI match. An earlier run was mislabeled because Python direct=False (reflected-only) results were tagged “combined”; its output is retained, explicitly excluded, and superseded by `matched-event-ns3-v2/`.

### Control resolution and freshness

Under the same 50 s event-model workloads and sampling/deadline settings, reducing the controller timer from 250 ms to 50 ms lowered mean weighted hospital AoI from 148.5 to 128.7 ms with SINR association and from 154.2 to 121.8 ms with balanced association. The balanced 50 ms case had 182.0 ms worst-patient average AoI and 99.970% hospital PDR. ICU mean AoI was 128.5 ms, but ICU PDR (99.973%) did not meet the 99.99% objective and maximum instantaneous ICU AoI (1.283 s) did not meet the 500 ms tail objective. This is Python-model evidence, not ns-3 packet timing. The independent handover candidate remains 56.9% fewer handovers with 147.3 ms weighted AoI and 371.3 ms worst-patient average on its prior held-out seeds; do not conflate that different seed batch with this timer experiment.

### Fresh 32 J six-hour outage revalidation

On a fresh 110-sensor, six-hour simulated power-outage run (seed 704), all sensors remained above the model's cold-start threshold through 21,600 s. Minimum/mean/maximum observed backup duration was 21,600 s, right-censored by the end of the test. Final stored energy was 4.148 J minimum and 15.504 J mean. Net battery energy was −1,814.535 J; therefore the result demonstrates battery-supported six-hour operation under the assumed generator-powered infrastructure, not RF energy neutrality. The generated-packet PDR was 99.99997%; radio-attempt success was 90.0807%, so the metrics are not interchangeable. Infrastructure load was modeled as 974 W and the generator powered all 23 APs, 11 switches, 11 RIS controllers, 11 RF chargers and server. Component power values and generator behavior remain assumptions, not measured hospital backup equipment.

### Rectenna and infrastructure lifecycle

Fresh ngspice validation passed all 22 calibration points. Maximum simulated RF-to-DC efficiency remained 14.74% at +10 dBm; fitted sensitivity was 0.5783 mW. These are circuit simulation values, not hardware measurements. Dynamic full-hospital lifecycle tests added a ward and beds, recalculated AP count from one to two when the added ward crossed seven beds, then removed them while retaining existing patient state. Static mode rejected topology mutations. ICU patients remained Critical. Evidence: `rectenna-ngspice-repeat/` and `full-topology-lifecycle/lifecycle-110-bed.json`.

The 512-element result makes the reflected-only PDR target feasible within this particular simulator configuration, but the target is not yet independently established across longer traffic horizons, diverse geometries, channel estimation error, orientation, blockage, hardware phase error or measured RIS response. It does not make RF energy harvesting neutral: the six-hour battery test still has a strongly negative net balance.

## 2026-12-11 final optimization addendum (512-element RIS)

The final matched AP-association comparison uses the unchanged 110-bed topology and traffic, 512-element modeled RIS, three independent held-out seeds (2303–2305), and 600 seconds per seed. The selected balanced policy with 3 dB handover hysteresis and 2-second minimum AP residence delivered 89,966/89,966 ICU packets; pooled Wilson 95% interval 99.9957–100%. Hospital delivery was 950,075/950,082 (99.99926%). Mean priority-weighted hospital AoI was 109.1 ms, ICU time-average AoI 134.6 ms, worst-patient average 143.7 ms, and deadline violations 0%. Maximum ICU instantaneous peak across the three seeds was 850.1 ms, so the toward-500 ms peak objective is not met.

On those same held-out seeds, the SINR association reference produced 11,223 mean AP handovers per 600-second run; the selected 3 dB/2-second policy produced 4,564, a 59.3% reduction. Its pooled ICU PDR confidence lower bound remains above 99.99%. A separate 5 dB/2-second candidate reduced handovers 78.1% but had a maximum ICU peak of 800.1 ms and slightly worse AoI means; it is retained as an alternative, not selected. Packet Wilson intervals assume independent packet outcomes and may be overconfident under temporally correlated errors; the independent unit count is three seeds.

The held-out Python event-model reliability results therefore support the ICU PDR, hospital PDR, time-average AoI and handover goals for this tested configuration, but not the maximum instantaneous ICU AoI goal. These are simulator results, not clinical or hardware validation.

A separate paired Python/ns-3 packet timestamp experiment matched generation phases for 3,520 packets per simulator (mean absolute generation-time difference 4.30 ms, maximum 9.38 ms). Python delivered 3,506/3,520 (99.602%); ns-3 received 3,515/3,520 (99.858%). Successful generation-to-server age was 54.1 ms mean / 100.1 ms p99 in Python and 0.65 ms mean / 8.65 ms p99 in ns-3; ns-3 recorded 516 failed MAC attempts and 25 final losses. Generation timing is aligned, but end-to-end protocol models are not equivalent: Python uses effective-goodput service timing while ns-3 includes Wi-Fi contention and retries.

The 512-element 1.20 m RIS remains a modeled aperture. At 2.4 GHz the 0.05 m pitch is about 0.40 wavelengths; a far-field screening distance is approximately 23 m. The simulator does not validate near-field coupling, mutual coupling, measured element amplitude/phase response, or physical phase error. No physical RF hardware measurements were performed. The existing 32 J six-hour test remains the prior battery-supported outage result with approximately −1.815 kJ aggregate net energy; it does not establish energy neutrality or validate six-hour operation under the new 512-element configuration.

No new MAHDRL candidate was trained because held-out comparisons continued to favor the fair heuristic; the best historical checkpoint is preserved. Experiment outputs and exact configs are under `outputs/final-research/optimization-20261211/`; see the per-seed JSON and `icu-handover3-512-heldout/matched-summary.json`.

![Held-out ICU reliability under selected AP hysteresis](icu-reliability-handover3-512.png)

![Matched AP handovers and AoI under selected AP hysteresis](handover-aoi-reliability-handover3-512.png)

Underlying per-seed values and pooled confidence intervals: `outputs/final-research/optimization-20261211/icu-handover3-512-heldout/matched-summary.csv` and `matched-summary.json`. Both figures are available as 300-DPI PNG in `outputs/final-research/figures/`.


### Selected-configuration six-hour power outage

A fresh 21,600-second seed-705 simulation used the selected 512-element RIS configuration, 32 J initial battery capacity, 110 sensors and modeled generator-backed infrastructure (974 W assumed load). All 110 sensors remained above cold start; minimum/mean/maximum backup times were all right-censored at six hours. Minimum remaining cell energy was 19.317 J and mean remaining energy 19.460 J. Weighted AoI was 0.250 s and generated-packet PDR 100% in this outage run. Aggregate net battery energy was −1,379.372 J, so continuous RF energy neutrality remains unmet. This outage protocol uses its own 0.25 s sampling and four-channel settings; it is not the 50 ms held-out communication benchmark and does not claim survival without powered infrastructure.

Battery graph: `outputs/final-research/figures/battery-six-hour-ris512-seed705.png`; raw per-minute CSV and final JSON are in `outputs/final-research/optimization-20261211/outage-6h-32j-ris512-seed705/`.

## 2026-12-11 selected-configuration refresh and cleanup

The selected configuration in `configs/hospital_v2_selected.json` and its previously validated performance remain the deployed reference. A new ICU-only association diagnostic changed no patient workload, sample interval, deadline, priority or RIS count. The ICU override used 1 dB handover hysteresis, 0.25 s minimum AP residence and zero additional switch penalty; all ten ICU patients remained Critical.

On matched 120 s development runs (seeds 2311–2312), the selected policy measured 550.1 ms maximum ICU AoI and 834 hospital handovers per run. An ICU-only 1 dB/0.25 s override measured 450.1 ms maximum, 143.6 ms ICU mean AoI, 100% ICU PDR and 1,495 handovers. This justified a longer independent held-out test. On seeds 2303–2305 over 600 s each, the override measured 500.074 ms maximum ICU peak, 141.0 ms ICU mean, 110.2 ms weighted hospital AoI, 149.2 ms worst-patient average, 100% observed ICU PDR, and 7,968 mean hospital handovers. Its strict maximum AoI objective (<500 ms) was missed by 0.074 ms; the selected 3 dB/2 s configuration had 850.074 ms maximum but only 4,564 mean handovers and retained the reported 59.3% reduction against the historical SINR reference. The ICU override therefore was not promoted. The exact selected-configuration SINR held-out comparison is being generated separately because the older reference used different global handover settings; do not treat those as a fully controlled handover ablation.

A separate RF model diagnostic used the existing ngspice lookup table, the energy-analysis module's default 64-element geometry, 5.8 GHz charging and 1 W EIRP. Across three seeds it estimated 4.94 fW DC at the average modeled rectenna operating point versus 0.345 mW average sensor consumption and −0.0003449 J mean battery change per interval. It predicts about 1.01 h battery life under that analysis model. This is not a 512-element selected-configuration rerun or a hardware measurement. It is consistent with the earlier 2.53 nW best modeled harvest still being many orders below sensor demand. No parameter was raised to force energy neutrality, and the previous six-hour 32 J battery-supported result remains distinct from RF-powered sustainability.

No MAHDRL candidate training was justified. Existing held-out training summaries show joint control remains behind the fair heuristic, and the new diagnostic isolated an AP association setting rather than a learnable-policy hypothesis. The saved curriculum and stabilized checkpoints are unchanged.

The 14 warnings in the prior full test log were traced to Matplotlib 3.9.2 calling deprecated PyParsing 3.3.3 interfaces (`oneOf`, `parseString`, `resetCache`, `enablePackrat`). They are upstream warnings, not failed assertions; they remain visible in the test log and are detailed in `docs/TEST_WARNING_REPORT.md`.

Superseded experiment directories and old ZIP files were moved from `outputs/` only after a zstd tar archive passed per-file SHA-256 verification for 2,825 files; all 10 nested ZIP archives also passed `unzip -t`. The archive is `~/Documents/Hospital_RIS_archives/historical-outputs-20261211.tar.zst` with its JSON SHA-256 manifest beside it. Scientific plots in active output folders are PNG-only and carry 300-DPI metadata. CSV/JSON data, current comparison results, essential checkpoints and the 500-update historical training records remain in place. Storage usage before output cleanup was 671,324,635 bytes and was 77,750,687 bytes after cleanup, before creating the replacement package.

### Exact selected-settings SINR control for the ICU-tail study

To isolate the comparison baseline, the SINR association reference was rerun with the exact selected global association settings (3 dB hysteresis, 2 s residence, 0.2 switch cost) on held-out seeds 2303–2305, 600 s each. It averaged 5,280 hospital handovers, 111.2 ms weighted AoI, 148.5 ms ICU mean AoI, a 400.077 ms maximum ICU peak, and 100% observed ICU packet delivery. On the same seeds, the selected balanced 3 dB/2 s controller averaged 4,564 handovers (13.57% fewer), 109.1 ms weighted AoI, 134.6 ms ICU mean, an 850.074 ms maximum ICU peak, and 100% observed ICU PDR. The ICU-only 1 dB/0.25 s override averaged 7,968 handovers (50.89% more than this exact-settings SINR reference), 110.2 ms weighted AoI, 141.0 ms ICU mean, a 500.074 ms peak, and 100% observed ICU PDR.

The earlier 59.3% reduction remains the result of comparing the selected balanced 3 dB/2 s setting to the legacy SINR 1.5 dB/1 s setting; both used the same traffic and held-out seeds, but handover parameters were not identical. It is a policy-configuration comparison, not a one-variable association ablation. Under the exact global settings control, the balanced policy's observed reduction is 13.57%, so the ≥50% objective is baseline-sensitive and is not claimed as a universal association gain. The ICU-tail candidate does not preserve even that exact-control handover result and was not selected.

![Matched held-out ICU AoI peak and handover comparison](icu-handover-tail-heldout.png)

Raw per-seed data and derived comparison table: `outputs/final-research/optimization-20261211/icu-sinr-selected-controls-heldout/`, `icu-tail-hys1-heldout/`, and `icu-handover-tail-heldout/comparison.csv`.

## 2026-12-20 held-out static ICU continuation

Report: `outputs/guided-experiments-10000/icu-110-candidate/supervisor-runs/icu-reliability-heldout-continuation-20261220T121700+0530/FINAL_ACCEPTANCE_REPORT.md` — decision INCOMPLETE OR FAIL; no new IEEE-format DOCX or professor package was created.

The signed static held-out protocol (`.../icu-reliability-20261220T060629Z/{protocol.json,promotion.json}`, 30 reserved seeds × 3 arms × 600 s, 50 J, charger off, reflected channel, 11 wards / 110 beds / 10-patient ICU) completed 90/90 cases with zero execution failures at `2026-12-20T08:08:18.802463+00:00` (`.../icu-reliability-heldout-continuation-20261220T121700+0530/parallel-held.log`). Updated analysis in `.../analysis-20261220T081401Z/` (earlier `analysis-20261220T080900Z/` preserved unchanged) reports, identically for `ris-head`, `geo-stable` and `geo-balanced`:

- ICU packets 899,998/899,998, pooled PDR 1.000000, exact two-sided Clopper–Pearson 95% lower 0.9999959012 (supports 99.99% in the working binomial model; one-sided lower 0.9999966714); hospital packets 9,393,576/9,393,578 (99.999979%).
- Worst-seed maximum instantaneous ICU AoI 494.3685 ms (0/30 seeds ≥500 ms); ICU mean AoI 100.4542 ms; priority-weighted hospital AoI mean 143.7653 ms (median 103.7663 ms; seed-bootstrap 95% CI 103.7626–203.7679 ms); mean energy spent 63.2316 J; minimum battery mean 48.8013 J; max absolute ledger residual 1.556e-10 J; unserved energy 0 J; zero discretionary AP changes.
- Registered superiority **not established**: paired mean weighted-AoI difference 0.0000 ms vs strongest matched heuristic `geo-stable`, relative reduction 0.0000% (requires ≥1%), exact two-sided sign test p=1.0 (30 ties), Wilcoxon p=1.0. `ris-head` is a bounded geometry-prior hybrid correction to two RIS-logit rows (raw argmax code 10; geometry-prior and actual argmax code 7 on all 990 sampled policy rows), not end-to-end PPO/MAHDRL; the 500-update candidate failed the development promotion gate.

Limitation and diagnosis: two seeds (`212430714` patient 23 ward 3; `920305748` patient 12 ward 2), each one normal-priority non-ICU patient, generated 1 packet and received 0 (mean AoI 300,125 ms, peak 600,250 ms, 1 deadline violation each; ICU PDR 1.0). The anomaly is identical across all arms. Observer traces show `ap_has_station=0` for all 600 ticks, non-zero beacons/SINR, fixed `generated_total=1`, and no watchdog/forced reassociation. This is consistent with adaptive backpressure retaining the first undelivered application sample (retries do not increment `generated_delta` while the silent watchdog requires `generated_delta>0`) — a shared simulator/workload recovery defect not changed in this task. Consequently worst-patient mean AoI (max 300,125 ms) fails the <450 ms criterion in these two seeds and the static campaign does not establish universal per-patient reliability; it does not affect the ICU aggregate or arm ranking.

Unchanged historical evidence still fails overall acceptance: dynamic 2026-12-15 selected ICU PDR 0.972223 (CP 97.03–97.40%), max ICU AoI 3,902 ms, weighted AoI 197.8 ms, 23.25% discretionary AP-change reduction vs heuristic (needs ≥50%), fixed-geometry 0% reduction and no MAHDRL superiority. The only completed six-hour result remains heuristic 50 J (`.../candidates/six-hour-50j/VALIDATION.txt`: 110/110 sensors, 0 unserved J, minimum 13.9977 J, ICU PDR 1,079,999/1,080,001, CP95 lower 0.9999933, max ICU AoI 353.37 ms, weighted AoI 103.72 ms). The 2026-12-15 six-hour MAHDRL crash is attributed to the unpatched ns-3 wheel library (`/gcl-builds/.../ap-wifi-mac.cc`); diagnostic: `.../icu-reliability-heldout-continuation-20261220T121700+0530/diagnostics/six-hour-mahdrl-crash-attribution.md`. No six-hour MAHDRL run was performed under this signed protocol. RF energy neutrality remains physically infeasible under unchanged modeled link/hardware assumptions (stored/consumed ≈1.18e-8; gap ≥16 dB). No hardware assumption or threshold was altered, and no physical hardware measurements exist.

Validation: `scripts/run-tests.sh` exited 0 with 218 passed and 14 upstream Matplotlib/PyParsing deprecation warnings in 69.49 s (`.../validation/run-tests-20261220T081526Z.log`). Protected checkpoint/config/artefact hashes reverified before and after (`.../preservation/`), including original 10,000-update `best.pt`/`latest.pt`, selected/candidate configs, `ris-head.pt` and the 500-update candidate checkpoints. The worktree's pre-existing dirty state was preserved; no commit or push was made; the external supervisor was not touched. Raw JSON/CSV, 300-DPI PNGs, commands and hashes are retained under the continuation directory; reproduction is `analyze_static_heldout.py --out <new timestamped dir>`, `sha256sum -c ...`, and `scripts/run-tests.sh`.
