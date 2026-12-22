# RF harvesting and rectenna validation

The default dedicated charger uses 5.8 GHz while sensors use 2.4 GHz.
The propagation model assumes 80 dB adjacent-band isolation at the
communication receiver. Same-band continuous operation includes modeled
charger interference without that rejection. The alternative time-switch
mode assigns a configurable portion of the interval to charging and the
remainder to communication. This fallback is evaluated separately.

Charger EIRP equals configured RF transmit power times linear antenna gain.
The shared RIS state sets incident RF power at each rectenna. The battery
ledger applies RF-to-DC conversion, PMU and charging efficiencies, subtraction
of consumption and leakage, and capacity clipping with overflow accounting.
The simulator debits idle load, sampling, processing, transmit, receive and
retransmission energy. An independent backup scenario can cover a shortfall
and records the joules supplied. Otherwise the patient must meet the cold-start
threshold and be able to pay for an action from existing battery charge.
Harvesting and leakage still apply after an unavailable or failed transmission.
Reported battery status distinguishes net change, low charge, full charge and
energy outage.

The default 5.8 GHz path uses the packaged calibration table generated with
ngspice 47. The RF port is a 50 Ω Thévenin source, with amplitude chosen
from available RF power. The unmatched circuit has a generic Schottky diode
(`Is=3 µA`, `N=1.06`, `Rs=6 Ω`, `Cjo=0.18 pF`), 2 pF output
capacitance and a 1 kΩ load. A zero-volt series source measures RF-port
current. The sweep averages port power and output voltage over 128 cycles
after settling and computes load DC power from mean voltage squared over load.
Efficiency is reported both per available source watt and per absorbed watt.

```bash
.venv/bin/python -m wardrl.hospital.calibrate
```

The table spans −95 to +10 dBm in 5 dB increments. The model interpolates
DC watts between adjacent available-power points, returns zero below the
calibrated range, and holds DC watts at the upper calibrated value above it.
Alternate charging frequencies currently use the historical analytical
sensitivity and saturation model. To calibrate one separately, pass
`--frequency` and `--output` and instantiate `CalibratedRectenna` with the
matching file and frequency. The circuit quantities are ngspice results.
The generic diode, port mismatch, layout parasitics and rectenna pattern
need hardware characterization before translating the values to hardware.

## Measured feasibility (final study)

`wardrl/hospital/energy_analysis.py` evaluates the deployed topology with
closed-form two-leg free-space propagation and the calibrated rectenna table.
At the default geometry (charger 1.19 m from the RIS, rectenna 15.2 m from the
RIS) a 1 W EIRP charger delivers 5.23 nW to a rectenna and the calibrated
rectifier produces 4.94 fW of DC power. The sensor consumes 2.1 mW, so the
harvest-to-consumption ratio is 2.0e-16 and energy neutrality would need about
48 MW EIRP, seven orders of magnitude above the 4 W unlicensed ceiling at
5.8 GHz. The live simulator agrees: net balance is -3.4e-4 J per patient per
0.25 s interval and a full 5 J battery lasts about one hour.

This is a sensitivity-limited far-field transfer problem, not a controller
problem. The fitted rectenna threshold is 0.58 mW (-2.4 dBm); below it the
diode produces essentially nothing. Larger RIS apertures, shorter distances, a
lower-power sensor or a different energy source are the only levers that change
the conclusion. Every AoI and delivery result in the final study is therefore
conditional on the initial battery charge and on a horizon far shorter than one
hour. See `outputs/final-research/energy-analysis/` for the full sweep.

### Placement and ultra-low-power sweep

`wardrl/hospital/placement_analysis.py` measures the three levers directly with
the simulator's own propagation and rectenna model, at the 4 W EIRP ceiling:

| Lever | Best measured effect |
|---|---|
| RIS and charger beside the bed cluster (15.2 m -> ~3 m mean path) | x30-x160 harvested power |
| Ward shrunk from 24 x 12 m to 12 x 8 m | x3.5 |
| RIS 64 -> 256 elements | x30 (2.29 uW RF, 3.52 nW DC per bed) |

The best combination still needs 888 kW EIRP (2.2e5 times the ceiling) and
sustains 2.53 nW of average node power, while a sensor that samples often
enough for the AoI targets draws hundreds of microwatts. A 1 sample/min node
would draw 1.3 uW from an 80 uJ sample, still three orders of magnitude above
the sustainable budget. There is no duty cycle between the two that satisfies
both freshness and energy. The per-case numbers are in
`outputs/final-research/placement/placement-study.json` and `.csv`.

### Sensor architecture is a second-order lever

`wardrl/hospital/sensor_analysis.py` re-measures freshness while varying only
the energy-model hardware constants. At unchanged weighted AoI (0.381 s), an
efficient radio (50 uW idle, 100 uJ per attempt) raises battery life from 0.64 h
to 1.53 h, and a low-energy sampling front end reaches 1.95 h. Transmission and
idle draw dominate; sensing is the smallest term. The required harvested power
falls from 2.2 mW to 0.7-0.9 mW, still five orders of magnitude above the 2.5 nW
delivered at the best placement. The constants are representative of a low-power
MCU with a wake radio, not of a specific part, and the negative energy
conclusion is unchanged.
# ICU six-hour battery result

The current 110-sensor outage configuration uses a 32 J rechargeable battery
per sensor at full charge. In a full 21,600 s simulation (seed 701), all 110
sensors remained above the modeled 0.01 J cold-start threshold; mean and
minimum final energy were 14.603 J and 2.515 J. The total battery change was
−1,913.68 J across the hospital, approximately −17.4 J per sensor. This
validates battery-supported six-hour operation for one modeled seed only. It
does not establish RF energy neutrality, battery safety margin or physical
cell performance. Independent seeds 702–703 are in progress. The previous
16.67 J sizing trial did not sustain six hours. The exact measured traces are
in `outputs/final-research/icu-research/outage-6h-32j/`.
