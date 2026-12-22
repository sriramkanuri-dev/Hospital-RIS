# Runbook

Operational procedure for the 10,000-episode campaign. Read
`MAHDRL_TRAINING_READINESS_REPORT.docx` before the first start.

## 0. Preconditions

- The project environment exists at `PROJECT/.venv` and imports CPU torch.
- `PROJECT/outputs/guided-experiments-10000` is configured and empty of weights.
- The host is on mains power and idle suspend is disabled.
- No other trainer holds the output directory lock.
- The preserved reference checkpoint is present and its SHA-256 matches the
  campaign. The first start copies its weights into the new model; the file is
  never written.

Check:

```bash
cd "/home/ideapad/Documents/CNNP/MAHDRL Training"
./scripts/check-environment.sh
./scripts/preflight.sh
```

Expected: 29 tests pass, the dry-run writes `checkpoint_files_written: 0`, the
inference check reports `weights_changed: []`, and the output directory has
0 checkpoints and 0 metrics files.

## 1. Start

```bash
./scripts/start-training-10000.sh
```

The script:

1. refuses to start if a tmux session or another lock exists;
2. removes a stale `STOP` file only for a fresh start;
3. passes `--resume` automatically when `latest.pt` or `best.pt` exists;
4. launches `python -u -m mahdrl_training.trainer` in session `mahdrl-10000`,
   appending to `PROJECT/outputs/guided-experiments-10000/logs/trainer.log`.

If it printed `Existing checkpoint found: resuming automatically.`, the run is
continuing an existing campaign, not starting a new one.

## 2. Monitor

```bash
./scripts/status.sh
```

Fields:

- `state` - `running`, `complete`, `stopped_signal`, `stopped_request`,
  `stopped_memory`, `stopped_divergence` or `failed`;
- `episode` - last completed episode and percentage;
- `latest AoI` / `latest PDR` - last episode's training metrics;
- `validation` - rotating held-out probe (not used for selection);
- `best sweep` - current best three-seed mean;
- `monitor` - `learning`, `worsening`, `plateau` or `diverged`, with flags;
- `elapsed` / `ETA` - wall clock;
- `checkpoints` - archived episode files retained (5 by default).

Continuously refresh:

```bash
./scripts/monitor-training-10000.sh
```

Raw files are in the run directory: `metrics.jsonl`, `monitor.json`,
`STATUS.json`, `checkpoints/`, `validation/validation.jsonl`.

Detach from tmux with `Ctrl+b`, then `d`. Reattach with
`tmux attach -t mahdrl-10000`. Do not close the machine; closing the terminal
does not stop tmux.

## 3. Stop

Graceful:

```bash
./scripts/stop-training-10000.sh
```

It writes `STOP`, sends SIGINT, and waits up to 10 minutes for the episode
boundary. The trainer finishes the current episode, writes `latest.pt`, sets
`STATUS.json` to `stopped_signal`, and exits 0.

Hard stop (only if graceful fails and you accept losing the current episode):

```bash
tmux kill-session -t mahdrl-10000
```

`latest.pt` still holds the last completed episode.

## 4. Resume

```bash
./scripts/resume-training-10000.sh
```

This requires `latest.pt` and starts the same detached command. After a reboot,
run it once. The trainer records `resume_source` in `STATUS.json` and in the
next metrics row. If `latest.pt` is unreadable it falls back to the newest
readable archive in `checkpoints/`; if the model hash differs it refuses with an
actionable error instead of silently continuing a different experiment.

## 5. Completion

`status.sh` reports `state: complete`. Then:

```bash
./scripts/plot-results.sh     # run/graphs/fig_training_curves.png, fig_full_validation.png
./scripts/validate-model.sh   # run/validation/final-validation.json
./scripts/build-reports.sh    # rebuild the three DOCX reports
./scripts/verify-package.sh   # document, figure, hash and manifest checks
```

`validate-model.sh` evaluates `best.pt` on seeds 9401-9403 plus 9501-9502 and
writes per-seed values. Report the mean and every seed; do not select a seed.

## 6. Failure handling

| Symptom | Action |
| --- | --- |
| `another trainer holds .training.lock` | Find and stop the other process; do not delete the lock blindly |
| `no readable checkpoint` | Start without `--resume` only if a fresh campaign is intended |
| `different model or deployment` | Restore the matching campaign file; do not force |
| `checkpoint already has 10000 ...` | The campaign is complete; do not resume |
| `stopped_memory` | Close other applications or lower the profile, then resume |
| `failed` with non-finite loss | Inspect `logs/trainer.log`; resume from `latest.pt` |
| No ntfy message | Check network and the outbox; training is unaffected |
| Host rebooted | `./scripts/resume-training-10000.sh` |

## 7. What not to do

- Do not edit `campaign.json` or `training-10000.json` mid-run. The model hash
  covers the learned function and environment, and a mismatch blocks resume.
- Do not copy `best.pt` over `latest.pt` to "continue from the best". The
  optimizer and RNG state belong to the latest episode.
- Do not delete `metrics.jsonl` or `validation/validation.jsonl`; they are the
  evidence for the report and for the monitor.
- Do not run a second campaign in the same directory to "warm it up".
- Do not report the training curve as a validation result. Selection uses the
  three-seed sweep only.
- Do not compare with the heuristic from this single run. A matched comparison
  needs the same seeds and settings.
