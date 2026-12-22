# Hospital v2 validation report

All results below come from synthetic simulation artifacts in
[outputs/final-research/historical/hospital-v2-validation](../outputs/final-research/historical/hospital-v2-validation).
The cohort delivery ratio is delivered updates divided by generated
updates for patients present at the end of a run. AoI uses the latest
generation timestamp at the server. The Python result integrates age
within the interval. Deadline violation fractions sample its endpoint.

## Progressive topology checks

Seed 801, 80 intervals (20 simulated seconds), AoI-aware heuristic.

| Case | Initial beds | Installed APs | Weighted time-average AoI (s) | Final cohort PDR |
| --- | ---: | ---: | ---: | ---: |
| A · 3-bed ward | 3 | 1 | 3.419 | 77.7% |
| B · 10-bed ward | 10 | 2 | 3.928 | 52.6% |
| C · 10 × 10 beds | 100 | 20 | 8.401 | 3.8% |
| D · 10 unequal wards | 130 | 23 | 8.428 | 5.6% |
| E · 30-bed ward | 30 | 5 | 0.719 | 82.8% |
| F · 40-bed ward | 40 | 6 | 1.104 | 73.7% |
| G · Expansion and removal | 13 | 3 | 1.086 | 70.1% |
| H · AP failure and congestion | 22 | 4 | 5.221 | 12.9% |
| I · Low battery and power sweep | 10 | 2 | 9.935 | 41.7% |
| J · Alert burst | 12 | 2 | 1.758 | 43.6% |

The nominal 100-bed main-route case delivered 3.8% of its final-cohort updates in this run. The modeled 10-bed and
100-bed cases therefore fail to demonstrate sufficient reflected-only coverage.
Increasing bed count changes layout and candidate mounting, so the separate
30- and 40-bed runs cannot be interpreted as a monotonic bed-count trend.
The low-battery run averaged 1.16e-17 J stored per patient interval.
That is substantially below the modeled sensor load. With the nominal
charger geometry, continuous RF reception did not demonstrate net charging.
Same-band continuous operation obtained 0.0% delivery, and controlled time-switching obtained 51.9%, under the respective modeled interference and duty factors.

The decode-outage proxy evaluates whether every installed AP and code
falls below 50% packet success using static channel gains and thermal
noise. Code-recovery flags an interval where the deployed action falls
below 50% but a code evaluated under the same interference can cross that
threshold. These diagnostic flags are distinct from observed delivery
failures and exclude fading from the counterfactual estimate.

## Scheduling comparison

The table gives mean priority-weighted time-average AoI in seconds
over seeds 801, 802 and 803. Each run contains 100 intervals (25 seconds).
The MAHDRL checkpoint has two training updates on a three-bed setup.
These are held-out execution and discrimination checks. They are too
short to establish convergence or statistical superiority.

| Scheduler | Scenario J | Heavy load |
| --- | ---: | ---: |
| Random | 1.436 | 2.125 |
| Round robin | 1.396 | 2.287 |
| Equal | 1.437 | 2.189 |
| Static priority | 1.552 | 2.454 |
| Earliest deadline | 1.603 | 4.186 |
| AoI heuristic | 1.418 | 1.966 |
| MAHDRL smoke | 10.918 | 11.862 |

The smoke MAHDRL policy had higher AoI than the heuristic in both
scenarios. The historical MAPPO checkpoints remain available under their
original evaluation commands. They were not ported to the new action space.

![Per-seed AoI values and arithmetic means](../outputs/final-research/historical/hospital-v2-validation/policy-aoi-comparison.png)

## Packet-level ns-3.44 runs

| Scenario and profile | Path | Delivered / generated | Server mean AoI (s) |
| --- | --- | ---: | ---: |
| coverage_recovery · pi4 | direct | 181 / 181 | 0.0344 |
| coverage_recovery · pi4 | blocked | 60 / 181 | 1.0948 |
| coverage_recovery · pi4 | reflected | 121 / 181 | 0.5646 |
| coverage_recovery · pi4 | combined | 181 / 181 | 0.0344 |
| B · pi4 | reflected | 120 / 400 | 0.7996 |
| B · wifi6 | reflected | 120 / 400 | 0.7996 |

The controlled three-bed recovery geometry places a 60 dB obstruction
across two direct paths while leaving the corresponding reflected paths
available. Under one shared fixed code, the combined link recovered
those flows, while at least one link still benefited from the direct
component. Both 10-bed validation profiles used the same fixed
reflected-only matrix and had 30% PDR. Wi-Fi 6 also ran with the
ns-3 real-time scheduler. The Pi 4 profile represents 2.4 GHz 802.11n
at HT MCS 0. These profiles are simulations of selected operating modes.
Packet errors and retransmissions are handled by ns-3. The exported
MAC counters include failed station data attempts and final failures.

## CPU and process checks

Each row is one 100-bed update. The speed includes rollout and optimization.
Different horizon lengths and short-run CPU scheduling affect the comparison.

| Profile | Steps/s | Peak RSS (MiB) | Aggregate process CPU (%) |
| --- | ---: | ---: | ---: |
| ECO | 18.6 | 306.8 | 392 |
| BALANCED | 17.8 | 312.4 | 582 |
| PERFORMANCE | 16.2 | 322.8 | 755 |

The automated suite covers topology, association, RIS influence, energy
causality and clipping, paired scheduler discrimination, exact CPU
checkpoint recovery and shared API lifecycle. Local HTTP and SSE checks
used both ports. JavaScript syntax checks ran for both sites. Headless Chrome verified both page renders, live start, 100 patient rows and ward selection. A physical lid-close test remains open.

## Reproduction

```bash
scripts/run-tests.sh
scripts/start-simulation.sh --steps 80 --scenarios A B C D E F G H I J
scripts/start-simulation.sh --steps 100 --scenarios J heavy --seed 801 802 803 \
  --policies random round_robin equal static_priority edf aoi mahdrl \
  --checkpoint outputs/final-research/historical/hospital-v2-validation/eco-three-bed-smoke.pt
.venv/bin/python -m wardrl.hospital.ns3_validate --scenario coverage_recovery --mode combined --duration 3
```


## Investigation of the 30% delivery case

With ten beds, two installed APs, the reflected-only path, 2 seconds of
traffic and seed 801, fixed code 1 delivered 120/400 packets. Selecting a
single code per ward to maximize the geometric mean of the best installed-AP
gain across beds selected code 7 before packet simulation. With identical
power, geometry and traffic, this delivered 338/400 packets and reduced
server mean AoI from 0.800 s to 0.163 s. Association runs on the resulting
channel gains in both cases. The fixed-code result is configuration-dependent.
This comparison tests the geometry-based selector separately from learned
MAHDRL. Use `--code -1` to reproduce the selection.

[Matched ns-3 runs](../outputs/final-research/historical/hospital-v2-coverage)
