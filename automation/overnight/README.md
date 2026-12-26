# Overnight execution manager

Run `./start.sh` to launch one independent runner in tmux (or detached with nohup when tmux is unavailable). Use `./status.sh`, `./stop.sh`, and `./resume.sh` to inspect, stop, and resume. The runner schedules dependency-ready bounded `codex exec` sessions, records JSONL output and exit codes, uses atomic state replacement, retries at most three times, and stops launching work at 2026-12-23 05:00 Asia/Kolkata.

The CLI invocation uses supported `codex exec` options and does not bypass approval or sandbox controls. A clean CLI exit is not treated as task success unless the task state is explicitly changed to PASSED with evidence. The lock file prevents duplicate runners. A reboot requires login and `automation/overnight/resume.sh`; no login or security settings are changed.

Run `python3 automation/overnight/selftest.py` for harmless continuation, failure/retry, state and duplicate-lock checks. This manager does not configure system sleep behavior; the user must verify KDE sleep blocking externally.
