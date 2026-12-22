# Training and recovery

Install dependencies with `scripts/install-dependencies.sh`. Run
`scripts/run-tests.sh` and evaluate the deterministic baselines before
starting a long experiment. The default run directory is
`runs/hospital`, which the command centre monitors.

```bash
scripts/start-training.sh --profile eco --wards 1 --beds 3 --updates 10
scripts/training-status.sh
scripts/attach-training.sh
scripts/stop-training.sh
scripts/resume-training.sh --profile eco --wards 1 --beds 3 --updates 20
```

Detach with tmux's prefix followed by `d` (normally Ctrl+b, d). The
terminal can close after detaching. The process receives SIGTERM from the
stop script, finishes the current bounded update and writes its checkpoint.
Training only runs while the OS is awake. After reboot, resume from the
same project path. The trainer recovers its profile, seed, topology and target update count from the checkpoint. `--updates` is the target total, including completed updates.
Use `--directory` for independent experiments and `--retain` for recent
checkpoint count. The latest and current best are kept separately.

The actor, critic, optimizer and Torch RNG are serialized along with the
configuration hash, update number and metrics. The next environment
episode is rebuilt from the base seed plus update index, allowing
episode-boundary recovery. Checkpoints are atomically replaced each update.
If an abrupt shutdown interrupts an update, that update is replayed.
The latest smoke checkpoint in `outputs/final-research/historical/hospital-v2-validation` is a
working serialization artifact for a very short run.

Pass `--config configs/hospital_v2.json` or a customized JSON to train a
heterogeneous hospital. Keep the same configuration for recovery.
`--max-rss-gib` defaults to 6 and stops after saving the next completed update
if measured peak process memory exceeds the target.


Starting without arguments uses BALANCED, ten wards and ten beds per ward.
After dependency installation, training runs entirely in the local tmux
server using CPU PyTorch. Use `scripts/monitor-training.sh` for two-second
refreshes, or pass a custom run directory to the monitor and status scripts.
Closing Codex, disconnecting the network, locking the screen and detaching
the terminal leave the trainer running while Linux stays awake.

At every update boundary the trainer atomically saves its state. On the
tested hospital these boundaries are seconds apart. For larger workloads
the checkpoint interval is the duration of an update. The latest readable
archive or latest checkpoint is recovered automatically. Best checkpoint
selection uses post-update greedy inference on a fixed validation episode
(seed offset 1,000,000) and priority-weighted time-average AoI. Keep separate
seeds for final comparisons. ETA includes measured validation time.
