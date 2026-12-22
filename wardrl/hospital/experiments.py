"""Sequential CPU ablations, resumable at trainer updates and evaluation boundaries."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time

from .notify import enqueue, flush

ARMS = ("control", "guided", "freshness", "curriculum")


def send(message):
    enqueue(f"experiments:{time.time_ns()}", message)
    flush()


def run_module(module, *args):
    subprocess.run([sys.executable, "-m", "wardrl.hospital." + module, *map(str, args)], check=True)


def evaluate(path, seeds, policies, checkpoint=None):
    if path.exists():
        return json.loads(path.read_text())
    temporary = path.with_suffix(".tmp")
    command = ["--scenarios", "C", "--steps", "96", "--seed", *seeds, "--policies", *policies,
               "--output", temporary]
    if checkpoint:
        command.extend(["--checkpoint", checkpoint])
    run_module("benchmark", *command)
    temporary.replace(path)
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, default=Path("outputs/guided-experiments-v1"))
    parser.add_argument("--updates", type=int, default=40)
    args = parser.parse_args()
    if args.updates < 1:
        parser.error("updates must be positive")
    root = args.directory
    root.mkdir(parents=True, exist_ok=True)
    lock = (root / "experiment.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    seeds = [911, 912, 913]
    manifest = {"updates": args.updates, "train_seed": 321, "evaluation_seeds": seeds, "arms": list(ARMS)}
    path = root / "protocol.json"
    if path.exists() and json.loads(path.read_text()) != manifest:
        parser.error("use the original protocol or a new directory")
    path.write_text(json.dumps(manifest, indent=2))
    log = root / "status.txt"

    def status(message):
        log.write_text(message + "\n")
        print(message, flush=True)

    try:
        send(f"Hospital experiments started or resumed: {args.updates} updates per arm.")
        status("Evaluating matched baselines")
        records = {"baselines": evaluate(root / "baselines.json", seeds, ["geometry", "aoi", "round_robin"])}
        for arm in ARMS:
            folder = root / arm
            status(f"Training {arm}")
            run_module("train", "--profile", "balanced", "--wards", 10, "--beds", 10,
                       "--seed", 321, "--updates", args.updates, "--retain", 3,
                       "--directory", folder, "--experiment", arm)
            with (folder / "metrics.jsonl").open() as stream:
                latest = json.loads(stream.readlines()[-1])
            if latest["update"] != args.updates:
                raise RuntimeError(f"{arm} stopped early at update {latest['update']}")
            status(f"Evaluating {arm}")
            records[arm] = evaluate(folder / "evaluation.json", seeds, ["mahdrl"], folder / "best.pt")
        summary = []
        for arm, rows in records.items():
            for policy in sorted({row["policy"] for row in rows}):
                subset = [r for r in rows if r["policy"] == policy]
                summary.append({"arm": arm, "policy": policy, **{
                    key: statistics.mean(row[key] for row in subset)
                    for key in ("weighted_time_average_aoi_s", "final_cohort_pdr",
                                "mean_net_battery_j", "mean_stored_j", "deadline_violation_fraction")}})
        temporary = root / "summary.tmp"
        temporary.write_text(json.dumps(summary, indent=2))
        temporary.replace(root / "summary.json")
        status("Complete")
        send("Hospital experiments finished. Matched comparison written to " + str(root / "summary.json"))
    except BaseException as error:
        status(f"Intervention required: {error}")
        send(f"Hospital experiments failed or interrupted: {type(error).__name__}. Check {log}.")
        raise


if __name__ == "__main__":
    main()
