# Limitations and claim boundary

These are measured or documented constraints of the preserved simulator and the
10,000-episode campaign. They are not defects that a longer run can fix. The
package reports them so that no result is over-claimed.

## Evidence classes

Keep these separate in every report:

1. **Modelled signal** - channel gain, RIS response and link budget computed by
   `wardrl/channel.py`, `wardrl/radio.py` and the topology code.
2. **Circuit simulation** - rectenna DC power from the calibrated ngspice
   lookup table (`wardrl/rectenna.py`, `wardrl/hospital/data`).
3. **Packet simulation** - the Python hospital simulator and ns-3 packet
   outcomes.
4. **Hardware measurement** - none in this package.

Nothing here is a hardware measurement. A modelled harvest is not a measured
harvest.

## A9 - The energy terms in reward and observation are inert

Measured on the preserved 500-episode run:

- mean stored energy: `3.4e-14 J` per patient-interval (median `3.3e-14 J`);
- idle draw alone: `0.4 mW x 0.25 s = 1.0e-4 J` per interval;
- one transmission: `3.0e-4 J`;
- battery depletion: `100 %` of patients by the end of the run.

The harvesting term (`+0.02`), the progress term and the log-scaled
stored-energy features are therefore numerically negligible. Ten thousand
episodes cannot learn an energy trade-off that the physical model does not
expose.

**Forbidden claim:** that the trained controller is RF energy neutral, or that
it optimises an energy trade-off.

**What would be required:** a hardware or placement change that raises
harvested power, or a different energy model. Rescaling features would
manufacture sensitivity and is not done.

## A10 - One training seed is one sample

The campaign runs one trajectory with seed 20261212. The preserved single-seed
validation alone ranges from 0.61 s to 3.63 s across episodes, so run-to-run
variation is large relative to the differences usually claimed. A single
10,000-episode run is exploratory. A confirmatory claim needs independent
training seeds (at least three) with the same protocol.

**Forbidden claim:** that this run establishes superiority over the heuristic
or over another controller.

## A11 - No baseline at the same budget

No heuristic or fixed controller is trained or evaluated for 10,000 episodes in
this package. The preserved 500-episode controller comparison is not a matched
baseline.

**Forbidden claim:** a ranking against the heuristic derived from this run
alone.

**What would be required:** a matched comparison on identical seeds, horizon,
deployment and action set, with the same validation rule.

## A12 - The ns-3 comparison applies only part of the policy

`NS-3 Simulation/src/hospital_ns3/persistent_hospital.py` applies the ward RIS
code, charger fraction and sampling interval. It does not apply the patient
weights, the AP cardinality or the packet-count action. Combined with A1, the
earlier "MAHDRL equals fixed" result is expected: both controllers ran the same
code.

**Forbidden claim:** that the ns-3 result is a full hierarchical-policy
comparison.

**What would be required:** an adapter that applies every action head and a
re-run of both controllers on the same scenario.

## A13 - Two evaluation loaders drop the joint-control flag

`wardrl/hospital/benchmark.py` and `NS-3 Simulation/src/hospital_ns3/runner.py`
construct `HierarchicalPolicy` from `packet_options` alone. A joint checkpoint
cannot load through them, and the action space silently defaults. The package's
own loader reads the architecture and refuses a mismatch.

**Forbidden claim:** any joint-arm result produced through those two entry
points.

**What would be required:** pass `joint_control` in both call sites and add a
load test per entry point. This is a repository edit, so it is out of scope for
the isolated package.

## A14 - ns-3 inference observes and associates differently from training

Even after D5 and D14, the persistent mapper hardcodes the active-AP fraction to
1.0, uses the static maximum gain, and reports MAC queue and tick-level loss
where training uses the live queue and cumulative loss. ns-3 association ignores
the ICU primary/redundant rule, and learned association actions are not applied.
A checkpoint is evaluated on a different observation and association model.

**Forbidden claim:** that a ns-3 evaluation is a native deployment of the
trained policy.

**What would be required:** one shared, versioned observation encoder plus an
association adapter, and a feature-by-feature equivalence test.

## A15 - Charger power is a duty cycle in ns-3 but conducted power in Python

Python evaluates the nonlinear rectenna at `max_charging_w * fraction`. The
ns-3 ledgers evaluate it at `max_charging_w` and then multiply stored energy by
the fraction, which is equivalent only for a linear rectifier. Partial-duty
ns-3 harvest is therefore overstated and the RF observation ignores the action.

**Forbidden claim:** an energy-neutral or harvest-efficiency result from
partial-duty ns-3 runs.

**What would be required:** separate conducted-power and time-duty fractions in
every model and a fraction-equivalence test at 0.25, 0.6 and 1.0.

## A16 - The ARP watchdog has no regression test

The watchdog is demonstrated by one seed-9203 experiment (0/480 to 468/480
deliveries). No test asserts its trigger count, reset after delivery or
behaviour with disabled sensors.

**Forbidden claim:** that the watchdog is regression-protected or generally
validated.

**What would be required:** a deterministic replay of seed 9203 with explicit
assertions.

## Single deployment

The campaign is pinned to one 100-bed deployment (10 wards x 10 beds) exported
in `configs/hospital-100-bed-reference.json`. Results do not establish
generalisation to other layouts, ward mixes or patient loads.

## Validation horizon

A validation episode is 32 steps, the same length as a training episode, not
the longer evaluation used in some earlier reports. Comparisons across
different horizons are not valid.

## Best-model selection

`best.pt` is the minimum three-seed mean over full sweeps. This reduces the
winner's curse of the preserved single-seed design (44 distinct values in 500
evaluations, r=0.15 with training), but three seeds are still a small sample.
The selected episode and its per-seed values must be reported.

## Convergence flags are conventions

The monitor's `worsening`, `plateau` and `diverged` thresholds are stated in the
readiness report. They are operational signals, not statistical tests. A flat
tail is reported as flat; it is not silently truncated or re-tuned.

## Wall-time projection

The 6.01 h projection is a linear extrapolation from 1081.94 s for 500 episodes
on this laptop. Thermal throttling, validation sweeps, disk speed and background
load can change it. It is not a guarantee.

## Determinism

The package seeds Python, NumPy and torch, and stores the torch RNG state in
every checkpoint. Bitwise reproducibility across machines, thread counts or
library versions is not claimed.
