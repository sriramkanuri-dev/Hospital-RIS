"""Independent held-out validation of a package checkpoint (inference only)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from . import bootstrap, project_root
from . import config as campaign_config
from .policy import load_policy
from .trainer import evaluate

bootstrap()


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--campaign", type=Path,
                        default=Path(__file__).resolve().parents[2] / "configs" / "training-10000.json")
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--seeds", type=int, nargs="+", default=None)
    parser.add_argument("--steps", type=int, default=96)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    campaign = campaign_config.load(args.campaign)
    seeds = args.seeds or [*campaign.validation_seeds, 9501, 9502]
    model, state = load_policy(args.checkpoint)
    hospital = campaign_config.load_hospital(campaign.deployment)
    rows = [evaluate(model, hospital, seed, args.steps, campaign["experiment"] in {"guided", "freshness", "curriculum"})
            for seed in seeds]
    document = {
        "checkpoint": str(args.checkpoint.expanduser().resolve()),
        "checkpoint_episode": int(state.get("episode", 0)),
        "steps": int(args.steps),
        "seeds": rows,
        "mean_weighted_aoi_s": sum(row["weighted_aoi_s"] for row in rows) / len(rows),
        "mean_pdr": sum(row["pdr"] for row in rows) / len(rows),
        "mean_deadline_violations": sum(row["deadline_violations"] for row in rows) / len(rows),
        "weights_changed": False,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, indent=2) + "\n")
    print(json.dumps({key: document[key] for key in
                      ("checkpoint_episode", "mean_weighted_aoi_s", "mean_pdr", "mean_deadline_violations")},
                     indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
