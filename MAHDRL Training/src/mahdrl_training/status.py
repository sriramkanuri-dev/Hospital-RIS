"""Human-readable and JSON status for a package run."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def read(path: Path, default):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return default


def last_metrics(path: Path):
    if not path.is_file():
        return {}
    lines = [line for line in path.read_text().splitlines() if line.strip()]
    for line in reversed(lines[-5:]):
        try:
            return json.loads(line)
        except ValueError:
            continue
    return {}


def collect(directory: Path) -> dict:
    status = read(directory / "STATUS.json", {})
    protocol = read(directory / "protocol.json", {})
    monitor = read(directory / "monitor.json", {})
    metrics = last_metrics(directory / "metrics.jsonl")
    checkpoints = sorted((directory / "checkpoints").glob("episode-*.pt")) if (directory / "checkpoints").is_dir() else []
    return {
        "directory": str(directory),
        "state": status.get("state", "not started"),
        "episode": status.get("episode", metrics.get("episode", 0)),
        "episodes": status.get("episodes", protocol.get("campaign", {}).get("episodes")),
        "percent": (100 * metrics.get("episode", 0) / protocol.get("campaign", {}).get("episodes", 1)
                    if protocol.get("campaign", {}).get("episodes") else None),
        "latest": metrics,
        "monitor": monitor,
        "checkpoints": len(checkpoints),
        "latest_checkpoint": str(checkpoints[-1]) if checkpoints else None,
        "best_exists": (directory / "best.pt").is_file(),
        "stop_requested": (directory / "STOP").exists(),
        "resume_source": status.get("resume_source"),
        "exit_code": status.get("exit_code"),
    }


def format_seconds(value) -> str:
    try:
        value = float(value)
    except (TypeError, ValueError):
        return "-"
    if value <= 0 or value != value:
        return "-"
    hours, remainder = divmod(int(value), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}h {minutes:02d}m {seconds:02d}s"


def render(document: dict) -> str:
    metrics = document["latest"]
    monitor = document["monitor"]
    lines = [
        f"run        : {document['directory']}",
        f"state      : {document['state']}",
        f"episode    : {document['episode']} / {document['episodes']}"
        + (f"  ({document['percent']:.2f}%)" if document.get("percent") is not None else ""),
        f"latest AoI : {metrics.get('weighted_aoi_s', '-')}",
        f"latest PDR : {metrics.get('pdr', '-')}",
        f"validation : {metrics.get('validation_aoi_s', '-')} (rotating seed {metrics.get('validation_seed', '-')})",
        f"best sweep : {metrics.get('best_validation_aoi_s', '-')}",
        f"monitor    : {monitor.get('state', '-')} flags={monitor.get('flags', [])}",
        f"elapsed    : {format_seconds(metrics.get('elapsed_s'))}   ETA {format_seconds(metrics.get('eta_s'))}",
        f"checkpoints: {document['checkpoints']} archived; best.pt={'yes' if document['best_exists'] else 'no'}",
        f"STOP file  : {'present' if document['stop_requested'] else 'absent'}",
    ]
    if document.get("resume_source"):
        lines.append(f"resumed    : {document['resume_source']}")
    if document.get("exit_code") is not None:
        lines.append(f"exit code  : {document['exit_code']}")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    document = collect(args.directory.expanduser().resolve())
    print(json.dumps(document, indent=2) if args.json else render(document))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
