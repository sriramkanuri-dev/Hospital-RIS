# Platform support

The package is a Python 3.11 program with a `bash` launcher layer. It runs on
Linux and macOS directly; on Windows it runs inside WSL2. Only the Omarchy host
listed below was executed for this delivery. The other sections are
installation contracts, not measured results, and are labelled as such.

| Platform | Status in this delivery | Training entry point |
| --- | --- | --- |
| Omarchy / Arch Linux | Executed: tests, dry-run, inference | `scripts/*.sh` |
| Ubuntu / Debian | Documented, not executed here | `scripts/*.sh` |
| Windows 10/11 (WSL2 Ubuntu) | Documented, not executed here | `scripts/*.sh` inside WSL |
| macOS (Intel / Apple Silicon) | Documented, not executed here | `scripts/*.sh`, CPU build |

## Common requirements

- Python 3.11 (the project environment is 3.11.18).
- CPU-only PyTorch 2.7.1+cpu. CUDA is neither required nor used.
- `numpy`, `matplotlib`, `pillow`, `python-docx`, `pytest`.
- `tmux` for the detached run. `watch` is optional.
- At least 2 GB free RAM for the trainer (322.6 MiB peak observed on the
  500-episode reference run) and about 1 GB free disk for the full campaign.
- The machine must stay awake for the 6-8 hour window.

The scripts resolve everything from their own location, so the package can be
moved. The run directory is absolute in `configs/training-10000.json`; edit it
or pass `--directory` to the trainer if the project moves.

## Omarchy / Arch Linux (executed host)

Host measured for this package: AMD Ryzen 7 7735HS, 6 logical CPUs visible,
14 GiB RAM, Omarchy (Arch-based), Python 3.11.18, torch 2.7.1+cpu.

```bash
sudo pacman -S --needed python tmux git

cd /home/ideapad/Documents/CNNP/PROJECT
.venv/bin/python -V
.venv/bin/python -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```

If the environment must be rebuilt:

```bash
python3.11 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements.lock.txt
.venv/bin/pip install python-docx matplotlib pillow pytest
```

Keep the machine awake for the run. Either set the desktop power profile to
"performance" and disable automatic suspend, or wrap the launcher:

```bash
systemd-inhibit --what=idle:sleep --why="MAHDRL 10k training" \
  ./scripts/start-training-10000.sh
```

Do not run a screen locker that suspends the machine. Closing the terminal is
safe because the trainer lives in tmux.

Thread settings are pinned by the script: `OMP_NUM_THREADS=6`,
`OPENBLAS_NUM_THREADS=1`, `MKL_NUM_THREADS=1`, and the trainer sets torch to
6 threads and 1 inter-op thread. On a 6-core/12-thread laptop this leaves room
for the desktop.

## Ubuntu / Debian

```bash
sudo apt update
sudo apt install -y python3.11 python3.11-venv python3-pip tmux git

cd /path/to/PROJECT
python3.11 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements.lock.txt
.venv/bin/pip install python-docx matplotlib pillow pytest
```

If `python3.11` is not packaged (for example Ubuntu 24.04 without deadsnakes),
use the distribution's `python3` (3.12) to create the environment. The package
does not use 3.11-only syntax, but 3.11 is the pinned project environment.

Prevent suspend through logind for the run:

```bash
sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
# after the run
sudo systemctl unmask sleep.target suspend.target hibernate.target hybrid-sleep.target
```

On a headless server, `tmux` plus `loginctl enable-linger "$USER"` keeps the
session alive after logout. Verify with `loginctl show-user "$USER" -p Linger`.

## Windows 10/11 (WSL2 Ubuntu)

Native Windows can run the Python modules, but the `bash` scripts, `tmux` and
POSIX paths assume a Unix shell. The supported path is WSL2.

```powershell
# Elevated PowerShell
wsl --install -d Ubuntu
# reboot if prompted
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
```

Then inside Ubuntu:

```bash
sudo apt update
sudo apt install -y python3.11 python3.11-venv tmux git
cd ~
# Keep the project on the Linux filesystem, not /mnt/c.
python3.11 -m venv .venv
.venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -r requirements.lock.txt
.venv/bin/pip install python-docx matplotlib pillow pytest
```

Copy the project into the WSL filesystem if it currently lives on `C:`. A run
from `/mnt/c` works but is slower because of the 9p filesystem, especially the
per-episode checkpoint `fsync`. Restore the power settings afterwards with your
usual values.

Windows-specific notes:

- Use `wsl --shutdown` only after `scripts/status.sh` reports `complete`, `stopped_*`
  or `failed`.
- The ntfy notification needs outbound HTTPS; corporate proxies can block it.
  The trainer continues and retains the outbox if delivery fails.
- The DOCX reports open in Word; the figures are PNG at 300 DPI.

## macOS (Intel and Apple Silicon)

```bash
brew install python@3.11 tmux
cd /path/to/PROJECT
python3.11 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install torch
.venv/bin/pip install -r requirements.lock.txt
.venv/bin/pip install python-docx matplotlib pillow pytest

caffeinate -dimsu ./scripts/start-training-10000.sh
```

`caffeinate -dimsu` prevents idle, display, disk and system sleep for the
duration of the launcher. The trainer runs on the CPU; the MPS backend is not
enabled because the campaign's thread count and timing measurement are CPU
references. Apple Silicon is fast enough, but do not compare its wall time with
the Ryzen measurement.

## CPU tuning

The campaign profile is `balanced`: 6 torch threads. If the host has fewer
cores, the trainer still runs; oversubscription only slows it. To change it,
edit the `profile` mapping in `src/mahdrl_training/trainer.py` or override
`OMP_NUM_THREADS`. Do not change the thread count mid-campaign and compare wall
times across the change.

Memory is checked every episode against `max_rss_gib` (6 GiB). The observed
peak is 322.6 MiB, so the budget is a guard rail, not a target.

## Paths with spaces

The package directory contains a space (`MAHDRL Training`). All scripts quote
paths. In a shell, always quote the directory:

```bash
cd "/home/ideapad/Documents/CNNP/MAHDRL Training"
```

## Verification per platform

Run these before starting training:

```bash
./scripts/check-environment.sh
./scripts/run-tests.sh
./scripts/preflight.sh
```

`preflight.sh` refuses to continue if the output directory already holds a
checkpoint or metrics file. That is intentional: it protects the "exactly
10,000 episodes" contract from an accidental second run.
