"""Local, independent training notification worker. Private state lives in runs/."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import time
import urllib.request

PRIVATE = Path(__file__).resolve().parents[2] / "runs" / "notifications"


def subscription():
    PRIVATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = PRIVATE / "subscription.txt"
    if not path.exists():
        value = "https://ntfy.sh/hospital-" + secrets.token_urlsafe(32)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as handle:
            handle.write(value + "\n")
    return path.read_text().strip()


def enqueue(key, message):
    subscription()
    with sqlite3.connect(PRIVATE / "outbox.sqlite3") as db:
        db.execute("create table if not exists outbox(id text primary key, message text, sent integer default 0)")
        db.execute("insert or ignore into outbox(id,message) values (?,?)", (key, message))


def flush():
    with sqlite3.connect(PRIVATE / "outbox.sqlite3", timeout=15) as db:
        db.execute("begin immediate")
        for key, message in db.execute("select id,message from outbox where sent=0 order by rowid").fetchall():
            request = urllib.request.Request(subscription(), data=message.encode(),
                                             headers={"Title": "Hospital RIS research"})
            try:
                with urllib.request.urlopen(request, timeout=5) as response:
                    if not json.load(response).get("id"):
                        return False
            except (OSError, ValueError):
                return False
            db.execute("update outbox set sent=1 where id=?", (key,))
    return True


def watch(directory, target, start):
    run = f"{directory.resolve()}:{target}:{start}"
    enqueue(run + ":start", f"Training started at update {start}. Target {target}.")
    path = directory / "metrics.jsonl"
    while True:
        current = start
        if path.exists():
            try:
                with path.open("rb") as stream:
                    stream.seek(max(0, path.stat().st_size - 8192))
                    current = json.loads(stream.readlines()[-1])["update"]
            except (IndexError, ValueError):
                pass
        for pct in range(10, 101, 10):
            if start < target * pct / 100 <= current:
                enqueue(run + str(pct), f"Training reached {pct}% ({current}/{target} updates).")
        if current >= target:
            enqueue(run + ":end", f"Training completed at update {current}.")
            break
        if subprocess.run(["tmux", "has-session", "-t", "=hospital-training"],
                          capture_output=True).returncode:
            enqueue(run + ":stop", f"Training stopped before target at {current}/{target}. Check status and resume.")
            break
        flush()
        time.sleep(2)
    while not flush():
        time.sleep(60)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", type=Path)
    parser.add_argument("--target", type=int)
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--message")
    parser.add_argument("--key", help="Stable notification key for idempotent workflow events")
    args = parser.parse_args()
    if args.watch:
        watch(args.watch, args.target, args.start)
    elif args.message:
        key = args.key or f"message:{time.time_ns()}"
        enqueue(key, args.message)
        print("Publish accepted" if flush() else "Publish pending in local outbox")


if __name__ == "__main__":
    main()
