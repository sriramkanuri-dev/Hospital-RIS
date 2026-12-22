"""Campaign configuration, pinned deployment and seed bookkeeping."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from . import PACKAGE_ROOT, bootstrap, project_root

DEFAULTS = {
    "episodes": 10000,
    "profile": "balanced",
    "seed": 20261212,
    "experiment": "curriculum",
    "packet_options": 0,
    "joint_control": False,
    "horizon": 32,
    "learning_rate": 3e-4,
    "entropy_coef": 0.005,
    "max_grad_norm": 1.0,
    "reward_norm": False,
    "lr_schedule": "constant",
    "prior_mode": "bias",
    "prior_bias_nats": 0.1,
    "validation_seeds": (9401, 9402, 9403),
    "validation_every": 50,
    "validation_horizon": 32,
    "checkpoint_every": 1,
    "retain": 5,
    "max_rss_gib": 6.0,
    "notify": True,
    "deployment": "hospital-100-bed-reference.json",
}

EXPERIMENTS = ("control", "guided", "freshness", "curriculum")
PROFILES = ("eco", "balanced", "performance")
PRIOR_MODES = ("bias", "additive")


class CampaignError(ValueError):
    """Raised when a campaign file would produce an ambiguous or unsafe run."""


@dataclass(frozen=True)
class Campaign:
    path: Path
    values: dict
    deployment: dict
    raw: dict = field(default_factory=dict)

    # --- convenience accessors -------------------------------------------------
    def __getitem__(self, key):
        return self.values[key]

    @property
    def episodes(self) -> int:
        return int(self.values["episodes"])

    @property
    def seed(self) -> int:
        return int(self.values["seed"])

    @property
    def validation_seeds(self) -> tuple[int, ...]:
        return tuple(int(x) for x in self.values["validation_seeds"])

    @property
    def prior_mode(self) -> str:
        return str(self.values["prior_mode"])

    @property
    def prior_bias_nats(self) -> float:
        return float(self.values["prior_bias_nats"])

    def episode_seed(self, episode_index: int) -> int:
        """Training seed for a zero-based episode index.

        The simulator is rebuilt for every episode with ``seed + index``.  The
        rule is identical to the preserved 500-episode campaign, so an episode
        can be replayed exactly, but it is recorded here instead of hidden in
        the loop.
        """
        return self.seed + int(episode_index)

    def training_seeds(self) -> range:
        return range(self.seed, self.seed + self.episodes)

    def validation_seed(self, episode_index: int) -> int:
        """Rotating held-out seed used for the per-episode monitoring probe."""
        seeds = self.validation_seeds
        return seeds[int(episode_index) % len(seeds)]

    def campaign_hash(self) -> str:
        return hashlib.sha256(json.dumps(self.values, sort_keys=True).encode()).hexdigest()

    def model_hash(self) -> str:
        """Hash of everything that changes the learned function or environment."""
        keys = (
            "episodes", "profile", "seed", "experiment", "packet_options", "joint_control",
            "horizon", "learning_rate", "entropy_coef", "max_grad_norm", "reward_norm",
            "lr_schedule", "prior_mode", "prior_bias_nats", "validation_seeds",
            "validation_every", "validation_horizon",
        )
        payload = {key: self.values[key] for key in keys}
        payload["deployment"] = self.deployment
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise CampaignError(message)


def validate(values: dict, deployment: dict) -> None:
    episodes = values["episodes"]
    _require(isinstance(episodes, int) and not isinstance(episodes, bool) and episodes >= 1,
             "episodes must be a positive integer")
    _require(episodes <= 200_000, "refusing more than 200000 episodes in one campaign file")
    _require(values["profile"] in PROFILES, f"profile must be one of {PROFILES}")
    _require(values["experiment"] in EXPERIMENTS, f"experiment must be one of {EXPERIMENTS}")
    _require(values["packet_options"] in (0, 3), "packet_options must be 0 or 3")
    _require(values["prior_mode"] in PRIOR_MODES, f"prior_mode must be one of {PRIOR_MODES}")
    _require(0.0 <= float(values["prior_bias_nats"]) <= 0.5,
             "prior_bias_nats must be in [0, 0.5]; a larger value re-creates the saturating prior")
    _require(isinstance(values["horizon"], int) and values["horizon"] >= 1, "horizon must be positive")
    _require(isinstance(values["validation_every"], int) and values["validation_every"] >= 1,
             "validation_every must be positive")
    _require(isinstance(values["checkpoint_every"], int) and values["checkpoint_every"] >= 1,
             "checkpoint_every must be positive")
    _require(isinstance(values["retain"], int) and values["retain"] >= 1, "retain must be positive")
    _require(float(values["max_rss_gib"]) > 0, "max_rss_gib must be positive")
    _require(float(values["learning_rate"]) > 0, "learning_rate must be positive")
    _require(0.0 <= float(values["entropy_coef"]) < 1.0, "entropy_coef must be in [0, 1)")
    _require(values["lr_schedule"] in ("constant", "cosine"), "lr_schedule must be constant or cosine")

    seeds = values["validation_seeds"]
    _require(isinstance(seeds, (list, tuple)) and len(seeds) >= 1,
             "validation_seeds must be a non-empty list")
    _require(len({int(s) for s in seeds}) == len(seeds), "validation_seeds must be unique")
    _require(all(int(s) >= 0 for s in seeds), "validation_seeds must be non-negative")
    training = set(range(int(values["seed"]), int(values["seed"]) + int(episodes)))
    overlap = training.intersection(int(s) for s in seeds)
    _require(not overlap, f"validation seeds overlap training seeds: {sorted(overlap)[:5]}")

    _require(isinstance(deployment, dict) and deployment.get("wards"),
             "deployment must contain a non-empty wards list")
    _require(isinstance(deployment.get("network"), dict), "deployment must contain network settings")
    _require(isinstance(deployment.get("radio"), dict), "deployment must contain radio settings")
    _require(len(deployment["wards"]) >= 1, "deployment needs at least one ward")


def load(path: str | Path, *, episodes: int | None = None, seed: int | None = None) -> Campaign:
    """Load and validate a campaign file and its pinned deployment."""
    path = Path(path).expanduser().resolve()
    raw = json.loads(path.read_text())
    values = {**DEFAULTS, **{key: value for key, value in raw.items()
                             if key not in ("deployment", "output_directory", "description",
                                            "campaign", "reference_checkpoint",
                                            "reference_checkpoint_sha256")}}
    if episodes is not None:
        values["episodes"] = int(episodes)
    if seed is not None:
        values["seed"] = int(seed)
    deployment_name = raw.get("deployment", DEFAULTS["deployment"])
    deployment_path = Path(deployment_name)
    if not deployment_path.is_absolute():
        deployment_path = path.parent / deployment_path
    if not deployment_path.is_file():
        raise CampaignError(f"deployment file not found: {deployment_path}")
    deployment = json.loads(deployment_path.read_text())
    validate(values, deployment)
    bootstrap()
    return Campaign(path=path, values=values, deployment=deployment, raw=raw)


def load_hospital(deployment: dict):
    """Build ``HospitalSettings`` from the pinned deployment mapping."""
    bootstrap()
    from wardrl.hospital.settings import HospitalSettings
    return HospitalSettings.from_mapping(deployment)


def resolve_output(campaign: Campaign, override: str | Path | None = None) -> Path:
    if override is not None:
        return Path(override).expanduser().resolve()
    configured = campaign.raw.get("output_directory")
    if configured:
        return Path(configured).expanduser().resolve()
    return project_root() / "outputs" / "guided-experiments-10000"


def package_path(*parts: str) -> Path:
    return PACKAGE_ROOT.joinpath(*parts)


def expected_runtime_seconds(episodes: int, seconds_per_episode: float = 2.164) -> float:
    """Measured extrapolation from the preserved 500-episode campaign.

    ``outputs/guided-experiments-500/curriculum/metrics.jsonl`` reports
    1081.94 s for 500 episodes (2.164 s/episode, balanced profile, 6 threads).
    It is an extrapolation, not a promise for another machine.
    """
    value = float(episodes) * float(seconds_per_episode)
    if not math.isfinite(value):
        raise ValueError("runtime estimate is not finite")
    return value
