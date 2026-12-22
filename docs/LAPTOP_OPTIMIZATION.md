# Lenovo IdeaPad training profile

The machine exposed a Ryzen 7 7735HS with 8 cores and 16 logical threads,
14 GiB usable RAM, 7.1 GiB swap, Radeon 680M graphics and about 111 GiB free
in the repository filesystem at inspection. Python 3.14.10 remains the
system Python. The project uses a local Python 3.11.18 and PyTorch 2.7.1
CPU wheel. The installation script retains its managed interpreter under
the repository so the virtual environment survives reboot.

| Profile | Torch threads | Steps per rollout |
| --- | ---: | ---: |
| ECO | 4 | 16 |
| BALANCED | 6 | 32 |
| PERFORMANCE | 8 | 64 |

The simulation caches phase codebooks, per-ward channels and inter-ward
gain matrices, vectorizes static propagation and uses explicit bounded
arrays, event queues and rollout storage. Runtime checkpoints and the log
are lightweight. Application sites stream at up to four refreshes per
second. SQLite summaries are batched 16 samples per transaction.

Measured smoke-run CPU percentage, peak resident memory and steps/s are
in the validation output. The profiles are CPU budgets and the 6 GB target
is an initial operating goal. Longer sessions add no rollout-memory
growth with update count, but geometry and optimizer work still scale with
ward and bed counts.

Effective logind settings on this host showed `HandleLidSwitch=ignore`,
`HandleLidSwitchExternalPower=ignore` and `HandleLidSwitchDocked=ignore`.
Desktop idle management and the power state can also affect suspend. Before
a long run, test your lid behavior while plugged in and detached with
`scripts/training-status.sh` on reopening. If your session suspends on a lid
event, keep the lid open with the display off or use your existing desktop
power settings. Suspend and hibernation pause training. No system-wide
power settings were changed.
