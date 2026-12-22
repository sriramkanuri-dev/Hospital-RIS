"""Combined ntfy progress for the dynamic training candidates (10% milestones and completion)."""
import json, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, "/home/ideapad/Documents/CNNP/PROJECT")
from wardrl.hospital.notify import enqueue, flush

D = Path(__file__).resolve().parents[1]
NAMES = ["warm-lr1e-4", "warm-lr3e-4", "warm-lr3e-4-ent02", "fresh-lr3e-4-ent01"]
TARGET = 300

def update(name):
    path = D / "training" / name / "metrics.jsonl"
    try:
        with path.open("rb") as stream:
            stream.seek(max(0, path.stat().st_size - 8192))
            return json.loads(stream.readlines()[-1])["update"]
    except (OSError, IndexError, ValueError):
        return 0

run = f"dynamic-20261214:{TARGET}"
enqueue(run + ":start", f"Dynamic MAHDRL training started: {len(NAMES)} candidates x {TARGET} PPO updates.")
while True:
    done = {name: update(name) for name in NAMES}
    total = sum(done.values()); goal = TARGET * len(NAMES)
    for pct in range(10, 101, 10):
        if total >= goal * pct / 100:
            enqueue(f"{run}:{pct}", f"Dynamic training {pct}% ({total}/{goal} updates across candidates).")
    for name, value in done.items():
        if value >= TARGET:
            enqueue(f"{run}:{name}:end", f"Candidate {name} completed {value} updates.")
    running = [n for n in NAMES if not subprocess.run(["tmux", "has-session", "-t", f"=dyn-{n}"],
                                                       capture_output=True).returncode]
    if total >= goal or not running:
        enqueue(f"{run}:end:{total}", f"Dynamic training finished or stopped: {total}/{goal} updates.")
        break
    flush(); time.sleep(5)
while not flush():
    time.sleep(60)
