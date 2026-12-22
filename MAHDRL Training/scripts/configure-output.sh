#!/usr/bin/env bash
# Create and configure the empty 10,000-episode output directory.
# Idempotent: it refuses to touch a directory that already holds training output.
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/lib.sh"
require_python

export RUN_DIR CAMPAIGN PACKAGE
"$PYTHON" - <<'PY'
import json
import os
import shutil
from pathlib import Path

run = Path(os.environ["RUN_DIR"])
campaign = Path(os.environ["CAMPAIGN"])
package = Path(os.environ["PACKAGE"])

weights = list(run.rglob("*.pt")) if run.exists() else []
if weights:
    raise SystemExit(f"refusing: {run} already contains {len(weights)} checkpoint(s)")

for name in ("checkpoints", "validation", "logs", "graphs"):
    directory = run / name
    directory.mkdir(parents=True, exist_ok=True)
    (directory / ".gitkeep").touch()

shutil.copyfile(campaign, run / "campaign.json")
(run / "configs").mkdir(exist_ok=True)
shutil.copyfile(package / "configs" / "hospital-100-bed-reference.json",
                run / "configs" / "hospital-100-bed-reference.json")

data = json.loads(campaign.read_text())
readme = f"""# Guided experiments: 10,000 episodes

This directory is configured and empty. **No training has been started and no
weights exist here.**

- Campaign file: `campaign.json` (copy of `{campaign}`)
- Deployment: `configs/hospital-100-bed-reference.json` (pinned 100-bed network)
- Episodes: exactly {data['episodes']:,} bounded rollouts of {data['horizon']} steps
- Training seed: {data['seed']}; held-out validation seeds: {', '.join(map(str, data['validation_seeds']))}
- Best model rule: minimum three-seed mean full validation, every {data['validation_every']} episodes

Start it from the package:

    cd "{package}"
    ./scripts/preflight.sh
    ./scripts/start-training-10000.sh

See `MAHDRL_COMPLETE_TRAINING_GUIDE.docx` and `docs/RUNBOOK.md` in the package.
Do not copy historical checkpoints into this directory.
"""
(run / "README.md").write_text(readme)
(run / "STATUS.md").write_text(
    "# Status\n\n"
    "State: **not started**\n\n"
    "No checkpoints, metrics or validation files exist. The trainer writes\n"
    "`STATUS.json`, `metrics.jsonl`, `latest.pt` and `best.pt` once it starts.\n")
print(f"configured {run}")
PY
