# MAHDRL 10,000-episode training package

An isolated, CPU-only training and evidence package for the hospital RIS-MAHDRL
controller. It sits beside the research repository and does not edit it.

- **Repository:** `/home/ideapad/Documents/CNNP/PROJECT`
- **Package:** `/home/ideapad/Documents/CNNP/MAHDRL Training`
- **Configured output:** `/home/ideapad/Documents/CNNP/PROJECT/outputs/guided-experiments-10000`
- **Status:** prepared, tested and configured. **No training has been started.**
  The output directory holds no weights and no metrics.

## What this package is for

The preserved 500-episode campaign could not choose a RIS code: a geometry prior
of 4.56 nats on the reference ward was added directly to the code logits and
saturated the action. The preserved checkpoint still emits one code for every
ward in every tested state. This package provides a corrected policy head, an
independent validation design, recovery and monitoring, and a pinned
10,000-episode campaign to test whether the action becomes state-dependent when
the prior no longer pins it.

It does **not** claim that the corrected policy is better, and it does not
rescale observations or rewards to manufacture an energy result.

## Quick start

```bash
cd "/home/ideapad/Documents/CNNP/MAHDRL Training"

./scripts/check-environment.sh     # read-only host and Python report
./scripts/preflight.sh             # 29 tests, dry-run, inference, empty output
./scripts/start-training-10000.sh  # detached in tmux; auto-resumes
./scripts/status.sh                # progress, ETA, monitor state
./scripts/stop-training-10000.sh   # graceful stop at an episode boundary
```

Detach from tmux with `Ctrl+b`, then `d`. Reattach with
`tmux attach -t mahdrl-10000`.

After the run:

```bash
./scripts/status.sh
./scripts/plot-results.sh
./scripts/validate-model.sh
./scripts/build-reports.sh
./scripts/verify-package.sh
```

The full operator guide is `MAHDRL_COMPLETE_TRAINING_GUIDE.docx` and
`docs/RUNBOOK.md`. Platform notes are in `docs/PLATFORM_SUPPORT.md`.

## Campaign facts

| Item | Value |
| --- | --- |
| Episodes | exactly 10,000 |
| Environment steps | 32 per episode, 320,000 total |
| PPO updates | one per episode, 10,000 |
| Simulated time | 80,000 s (about 22.2 h of hospital time) |
| Training seed | 20261212, one new seed per episode |
| Validation seeds | 9401, 9402, 9403 (held out, disjoint) |
| Validation cadence | episode 1, then every 50 episodes through 10,000 (201 sweeps) |
| Best model | minimum three-seed mean full validation |
| Checkpoints | every episode, 5 archives plus `latest.pt` and `best.pt` |
| Initialisation | weights copied from the preserved `best.pt`, SHA-256 verified |
| CPU | 6 torch threads, CPU-only PyTorch 2.7.1+cpu |
| Projected wall time | 6.01 h from a measured 2.164 s/episode on this host |

A full sweep here is 3 seeds x 32 steps, not a 500-step evaluation. The
validation horizon is pinned in the campaign file.

## Layout

```
configs/training-10000.json              pinned campaign
configs/hospital-100-bed-reference.json  pinned 10-ward x 10-bed deployment
src/mahdrl_training/                     trainer, policy, monitor, plots, checks
scripts/                                 operator and verification scripts
tests/                                   29 regression tests
evidence/                                audit, recovery, sensitivity, test logs
graphs/                                  seven 300-DPI figures
docs/                                    platform, runbook, limitations, commands
*.docx                                   the three requested reports
```

## Evidence and integrity

- Preserved reference checkpoint:
  `outputs/guided-experiments-500/curriculum/best.pt`,
  SHA-256 `3460e89ae23b7661fa1b4cc2fc3ca24a2cb66190da0b29c6a5e1ac8b1e82811a`.
  It is only read (warm start and inference checks) and is verified by a test.
- No repository file was edited by this package.
- The 817 overwritten smoke-test files were searched for in Git, both project
  ZIPs, the historical output archive and manifest, the research archive, the
  trash and among surviving duplicates. None was recovered; the audit records
  that result instead of inventing replacements.
- `scripts/verify-package.sh` checks the documents, figures, campaign invariants,
  checkpoint hash and that the configured output directory is still empty.

## Reports

1. `ISSUES_FIXED_REPORT.docx` - sixteen findings, eight corrected, eight
   unresolved, plus the recovery audit.
2. `MAHDRL_TRAINING_READINESS_REPORT.docx` - conditional-go readiness, budget,
   validation redesign, recovery matrix, claim boundary.
3. `MAHDRL_COMPLETE_TRAINING_GUIDE.docx` - exact commands for Omarchy, Ubuntu,
   Windows (WSL2) and macOS.

Rebuild them with `./scripts/build-reports.sh`. Every number is read from
`evidence/`; the builder fails if a required evidence file is missing.

## Deliberate non-actions

- Training, pilot training, fine-tuning and weight updates were not run.
- Historical results, checkpoints, outputs and the 18 earlier defect
  corrections were not modified.
- Nothing was committed or pushed.
- Observation and reward scales were not changed to make the energy terms look
  responsive.

See `docs/LIMITATIONS.md` for the scientific limits that remain.
