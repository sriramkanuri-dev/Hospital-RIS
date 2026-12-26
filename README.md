# MAHDRL: Multi-Agent Hybrid Deep Reinforcement Learning for RIS-Assisted Energy-Efficient Hospital Monitoring

MAHDRL controls a simulated 110-patient hospital. Battery-powered BLE sensors report
patient data, two passive reconfigurable intelligent surfaces (RIS) strengthen the ICU
links, and ward RF chargers keep the sensors powered. One agent per ward learns, with a
hybrid of DQN, DDPG and QMIX, which RIS configuration and gateway to use, how long to
charge and how much TX power to spend. This repository holds the one active MAHDRL
system; earlier development stages appear only as history.

This is the lightweight distribution of the project. The complete research archive, with
every raw trace, build and earlier experiment, is kept separately and unchanged; what was
left out, and why, is listed in [delivery/EXPORT_MANIFEST.csv](delivery/EXPORT_MANIFEST.csv).

**Research objective.** Keep every ICU reading fresher than 0.5 s, deliver at least 99.9%
of ICU packets and keep every sensor energy-neutral under staff movement, interference,
gateway failure and charger obstruction.

## Hospital

11 wards, 110 patients (10 ICU at exactly 5 Hz, 100 normal at 1 Hz), 23 BLE gateways
(3 dedicated to the ICU), 55 RF chargers and two 512-element passive RIS panels.
Configuration: [configs/mahdrl/hospital.json](configs/mahdrl/hospital.json).

## Main results (simulation, 30 unseen seeds 100801-100830, combined worst case)

| Measure | 30 s evaluation | 300 s evaluation |
|---|---|---|
| Energy-neutral patients | 108.42 / 110 on average (98.56%) | 110 / 110 (100%) |
| ICU packet delivery ratio | 99.975% | 99.970% |
| ICU AoI violations (> 0.5 s) | 0 | 0 |

* The 30 s results are used for short-term performance and the controller comparison;
  the 300 s results for sustained energy.
* MAHDRL-DDM has the best mean return of 9 controllers (-79.441). All 8 differences are
  significant after Holm-Bonferroni correction; the margin over DQN is small
  (+0.132, p = 5.97e-6).
* **Not met:** strict 100% energy neutrality over 30 s (108.42/110).
* **Not verified:** physical hardware measurements and Bluetooth SIG qualification.

## Documents

| Document | File |
|---|---|
| Professor report (12 pages, visual) | [docs/MAHDRL_Complete_Project_Report.docx](docs/MAHDRL_Complete_Project_Report.docx) |
| IEEE research paper | [docs/MAHDRL_IEEE_Research_Paper.docx](docs/MAHDRL_IEEE_Research_Paper.docx) |
| Technical documentation (36 chapters) | [docs/MAHDRL_TECHNICAL_DOCUMENTATION.md](docs/MAHDRL_TECHNICAL_DOCUMENTATION.md) |
| Research graphs (SVG) and index | [figures/](figures/), [delivery/FIGURE_INDEX.csv](delivery/FIGURE_INDEX.csv) |
| Final research evidence | [outputs/mahdrl-final-gap0093-20261225/](outputs/mahdrl-final-gap0093-20261225/) |
| Trained models | [models/MODEL_INDEX.csv](models/MODEL_INDEX.csv) |
| Verification of this distribution | [delivery/FINAL_VERIFICATION.txt](delivery/FINAL_VERIFICATION.txt), [delivery/STORAGE_OPTIMIZATION_REPORT.txt](delivery/STORAGE_OPTIMIZATION_REPORT.txt) |

PDF copies of the two Word documents are not stored here. To make them:
`soffice --headless --convert-to pdf --outdir docs docs/*.docx`.

## Supported system

Tested only on CachyOS Linux (kernel 7.3.9) with Python 3.11.18 and CPU-only
PyTorch 2.7.1. Other operating systems were not tested.

## Installation

```bash
scripts/install_external_tools.sh   # checks for, or installs, uv (no sudo needed)
scripts/setup_linux.sh --no-pacman  # Python 3.11 .venv with the pinned packages (needs network)
scripts/mahdrl doctor               # must end with "status": "OK"
```

On CachyOS/Arch, `scripts/setup_linux.sh` without `--no-pacman` also installs the system
packages with pacman. `scripts/setup_linux.sh --with-ns3` also builds ns-3.44 from the
vendored source in `NS-3 Simulation/vendor/` and the `hospital-ns3` simulator.

## Quick start

```bash
scripts/mahdrl compare                          # final results table (frozen evidence)
scripts/mahdrl simulate                         # one 30 s episode, MAHDRL-DDM, combined worst case
scripts/mahdrl simulate --controller dqn --scenario gateway_failure --seed 7 --duration 60
scripts/mahdrl evaluate --out runs/repro        # full final protocol, about 6 minutes on 16 threads
scripts/start-mahdrl-web.sh                     # local website at http://127.0.0.1:8510
scripts/run-tests.sh                            # 345 regression tests (also: scripts/mahdrl test)
```

Other commands: `mahdrl train --dry-run` (training writes only to a new, empty folder),
`mahdrl plot --input <json> --out <dir>`, `mahdrl report --input <json> --out <dir>`.
All arguments are listed in chapters 16-17 and 29 of the technical documentation.

## Code layout

* `wardrl/mahdrl/`: the public interface (environment, RIS, BLE, gateways, harvesting,
  energy, controllers, training, evaluation, statistics, plots, website API).
* `wardrl/version4/`: the frozen implementation behind it; the checkpoints depend on it.
* `configs/mahdrl/hospital.json`: the single canonical configuration.
* `outputs/`: research evidence and checkpoints; `figures/`: every research graph as SVG.
* `NS-3 Simulation/`: ns-3.44 source and the earlier packet-level simulator.
* `PHYSICAL_HARDWARE_VERIFICATION/`, `hardware/`: firmware sources.

## Scope

All results come from simulation, firmware compilation and emulation. No physical sensor,
radio or RF charger was measured, the BLE stack is a custom model rather than a qualified
Bluetooth implementation, RF exposure is modelled, and no regulatory approval is claimed.
## Installation
For step-by-step instructions on installing dependencies, running simulations, reproducing results, generating graphs, and launching the hospital dashboard, refer to the [MAHDRL Execution and Results Guide](docs/MAHDRL_GitHub_Execution_and_Results_Guide%281%29.docx).
