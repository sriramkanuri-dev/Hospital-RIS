"""Record a phase status in MASTER_QUEUE.json and MASTER_EXECUTION.log (Asia/Kolkata time).

Usage: qstatus.py <phase> <PENDING|RUNNING|PASS|PARTIAL|FAIL|BLOCKED> "<note>" [evidence ...]
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
Q = HERE / "MASTER_QUEUE.json"
LOG = HERE / "MASTER_EXECUTION.log"
STATUSES = {"PENDING", "RUNNING", "PASS", "PARTIAL", "FAIL", "BLOCKED"}
PHASES = {
    "F01": "Persistent scheduling and dependency verification", "F02": "Complete project inventory and backup",
    "F03": "Professional folder organization", "F04": "Research evidence and graph collection",
    "F05": "Existing Word-document cleanup", "F06": "Professor 12-page visual report", "F07": "IEEE research paper",
    "F08": "Markdown documentation consolidation", "F09": "Document rendering and quality verification",
    "F10": "Final execution guides and reference updates", "F11": "Complete project packaging",
    "F12": "Clean installation and reproducibility verification", "F13": "Final master handover and project freeze"}


def now():
    return datetime.now(ZoneInfo("Asia/Kolkata")).isoformat(timespec="seconds")


def main():
    phase, status, note = sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else ""
    evidence = sys.argv[4:]
    assert phase in PHASES and status in STATUSES, (phase, status)
    q = json.loads(Q.read_text()) if Q.exists() else {
        "queue": "MAHDRL final organization, documentation and handover (F01-F13)", "timezone": "Asia/Kolkata",
        "created_at": now(), "executor": "interactive Claude Code session (see SCHEDULE.txt)",
        "phases": {k: {"title": v, "status": "PENDING", "attempts": 0} for k, v in PHASES.items()}}
    p = q["phases"][phase]
    if status == "RUNNING":
        if p["status"] == "RUNNING":
            sys.exit(f"{phase} is already RUNNING: refusing duplicate start")
        p["attempts"] += 1
        p["started_at"] = now()
    else:
        p["finished_at"] = now()
    p["status"] = status
    if note:
        p["note"] = note
    if evidence:
        p["evidence"] = evidence
    q["updated_at"] = now()
    Q.write_text(json.dumps(q, indent=2) + "\n")
    with LOG.open("a") as fh:
        fh.write(f"{now()}  {phase}  {status}  {note}" + (f"  evidence={','.join(evidence)}" if evidence else "") + "\n")


if __name__ == "__main__":
    main()
