"""Exactly-N-episode CPU PPO trainer for the guided hospital campaign.

Differences from ``wardrl.hospital.train`` that matter for a 10,000-episode
run, all recorded in ``MAHDRL_TRAINING_READINESS_REPORT.docx``:

* episodes are the unit; one episode is one bounded rollout and one PPO update;
* validation uses three held-out seeds, rotating every episode and swept in
  full every ``validation_every`` episodes; ``best.pt`` is chosen on the
  three-seed mean, never on one noisy evaluation;
* the RIS geometry prior is a fixed bias of at most 0.1 nats;
* every episode writes a checkpoint, a CSV row, a JSONL row and a monitor
  document; completion, memory stop, signal stop and divergence are distinct,
  recorded statuses;
* resume is refused on a model/config mismatch and records which checkpoint it
  recovered from.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import pickle
import resource
import signal
import sys
import time
from pathlib import Path

import torch
from torch import nn

from . import PACKAGE_ROOT, bootstrap, output_directory, project_root
from . import config as campaign_config
from .monitor import analyse, threshold_crossed
from .policy import GuidedPolicy

bootstrap()

from wardrl.hospital.learning import observe, reward  # noqa: E402
from wardrl.hospital.sim import WardAction  # noqa: E402

PROFILES = {"eco": (4, 16), "balanced": (6, 32), "performance": (8, 64)}
CSV_FIELDS = (
    "episode", "ppo_updates", "environment_steps", "episode_reward", "weighted_aoi_s",
    "mean_aoi_s", "pdr", "deadline_violations", "mean_harvested_j", "battery_depletion_rate",
    "battery_percent", "energy_outage_fraction", "charging_w", "normal_aoi_s", "moderate_aoi_s",
    "critical_aoi_s", "evaluation_aoi_s", "validation_aoi_s", "best_validation_aoi_s",
    "steps_per_second", "elapsed_s", "eta_s", "cpu_percent", "peak_rss_mib",
    "policy_loss", "value_loss", "entropy", "grad_norm", "clip_fraction",
    "sampling_interval_factor", "mean_sampling_scale", "association_sinr_fraction",
    "association_sticky_fraction", "resume_source",
)


class TrainingError(RuntimeError):
    pass


def atomic_write_text(path: Path, text: str) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as stream:
        stream.write(text)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def atomic_json(path: Path, payload: dict) -> None:
    atomic_write_text(path, json.dumps(payload, indent=2, sort_keys=True) + "\n")


def atomic_save(state: dict, path: Path) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("wb") as stream:
        torch.save(state, stream)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows = []
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                # A torn final line after a power loss is not a reason to lose
                # the whole series.
                break
    return rows


def notify(key: str, message: str, enabled: bool) -> None:
    if not enabled:
        return
    try:
        from wardrl.hospital.notify import enqueue, flush
        enqueue(key, message)
        flush()
    except Exception as error:  # notification failure must not stop training
        print(f"notification skipped ({type(error).__name__}): {error}", flush=True)


def thread_setup(profile: str) -> int:
    threads = PROFILES[profile][0]
    torch.set_num_threads(threads)
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass
    os.environ.setdefault("OMP_NUM_THREADS", str(threads))
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("MKL_NUM_THREADS", "1")
    return threads


def evaluate(model: GuidedPolicy, hospital, seed: int, horizon: int, guided: bool) -> dict:
    """Greedy held-out episode.  No gradient, no weight update."""
    simulation = hospital.simulation(seed=int(seed))
    snapshot = simulation.snapshot()
    costs, rewards = [], []
    with torch.inference_mode():
        for _ in range(int(horizon)):
            actions = model.decision(observe(simulation, snapshot, guided), greedy=True)[0]
            previous = snapshot
            snapshot = simulation.step(actions=actions)
            costs.append(float(snapshot["metrics"]["weighted_interval_mean_aoi_s"]))
            rewards.append(float(reward(snapshot, previous, guided, joint=model.joint_control)))
    rows = snapshot["patients"]
    return {
        "seed": int(seed),
        "steps": int(horizon),
        "weighted_aoi_s": sum(costs) / max(1, len(costs)),
        "pdr": (sum(row["received"] for row in rows) / max(1, sum(row["offered"] for row in rows))),
        "deadline_violations": sum(row["aoi_s"] > row["deadline_s"] for row in rows) / max(1, len(rows)),
        "mean_reward": sum(rewards) / max(1, len(rewards)),
        "mean_battery_fraction": (sum(row["battery_fraction"] for row in rows) / max(1, len(rows))),
    }


def load_reference(campaign, model):
    """Load the campaign's reference checkpoint into ``model``, read-only.

    Returns provenance for the protocol, or ``None`` when the campaign has no
    reference.  A hash or action-space mismatch is refused.
    """
    configured = campaign.raw.get("reference_checkpoint")
    if not configured:
        return None
    path = Path(configured).expanduser()
    if not path.is_absolute():
        path = project_root() / path
    if not path.is_file():
        raise TrainingError(f"reference checkpoint not found: {path}")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    expected = campaign.raw.get("reference_checkpoint_sha256")
    if expected and digest != expected:
        raise TrainingError(
            f"reference checkpoint hash {digest} does not match the campaign ({expected})")
    state = torch.load(path, map_location="cpu", weights_only=True)
    config = state.get("config", {})
    if (int(config.get("packet_options", 0)) != int(campaign["packet_options"])
            or bool(config.get("joint_control", False)) != bool(campaign["joint_control"])):
        raise TrainingError("reference checkpoint action space does not match the campaign")
    try:
        model.load_state_dict(state["model"])
    except RuntimeError as error:
        raise TrainingError(
            f"reference checkpoint does not match the campaign network: {error}") from error
    return {
        "source": str(path), "sha256": digest,
        "episode": int(state.get("episode", state.get("update", 0))),
        "source_prior_mode": config.get("prior_mode", "additive"),
        "source_validation_aoi_s": state.get("best_evaluation_aoi_s"),
        "loaded_into": model.__class__.__name__,
    }


class Runner:
    def __init__(self, campaign, args):
        self.campaign = campaign
        self.args = args
        self.enabled = bool(campaign["notify"]) and not args.no_notify
        self.directory = campaign_config.resolve_output(campaign, args.directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        for name in ("logs", "validation", "checkpoints", "graphs"):
            (self.directory / name).mkdir(exist_ok=True)
        self.lock_path = self.directory / ".training.lock"
        self.lock_handle = None
        self.stopping = False
        self.stop_requests = 0

        self.hospital = campaign_config.load_hospital(campaign.deployment)
        self.model = GuidedPolicy(int(campaign["packet_options"]), bool(campaign["joint_control"]),
                                  campaign.prior_mode, campaign.prior_bias_nats)
        self.optimizer = torch.optim.Adam(self.model.parameters(), lr=float(campaign["learning_rate"]))
        self.guided = campaign["experiment"] in {"guided", "freshness", "curriculum"}
        self.freshness = campaign["experiment"] in {"freshness", "curriculum"}
        self.start_episode = 0
        self.last_episode = 0
        self.best_validation = float("inf")
        self.best_episode = 0
        self.previous_elapsed = 0.0
        self.resume_source = None
        self.config_hash = None
        self.initialization = None
        if not getattr(args, "resume", False) and not getattr(args, "fresh", False):
            self.initialize_from_reference()

    # ---------------------------------------------------------- warm start
    def initialize_from_reference(self) -> None:
        """Copy the preserved checkpoint's weights into the new policy."""
        self.initialization = load_reference(self.campaign, self.model)
        if self.initialization:
            print(f"initialised from {self.initialization['source']} "
                  f"(episode {self.initialization['episode']}, "
                  f"{self.initialization['sha256'][:12]}...)", flush=True)

    # ------------------------------------------------------------------ locking
    def acquire_lock(self) -> None:
        import fcntl
        self.lock_handle = self.lock_path.open("a")
        try:
            fcntl.flock(self.lock_handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise TrainingError(f"another trainer holds {self.lock_path}") from error

    # ------------------------------------------------------------------- resume
    def required_fields(self) -> set[str]:
        return {"model", "optimizer", "episode", "model_hash", "config", "torch_rng", "metrics"}

    def find_checkpoint(self):
        archives = sorted((self.directory / "checkpoints").glob("episode-*.pt"), reverse=True)
        candidates = [self.directory / "latest.pt", *archives]
        for candidate in candidates:
            if not candidate.is_file():
                continue
            try:
                state = torch.load(candidate, map_location="cpu", weights_only=True)
                if not isinstance(state, dict) or not self.required_fields().issubset(state):
                    raise ValueError("missing checkpoint fields")
                if state["model_hash"] != self.campaign.model_hash():
                    raise TrainingError(
                        f"checkpoint {candidate} was built with a different model or deployment; "
                        "start a new directory or restore the matching campaign file")
                return candidate, state
            except TrainingError:
                raise
            except (OSError, EOFError, RuntimeError, pickle.UnpicklingError, ValueError) as error:
                print(f"skipping unreadable checkpoint {candidate}: {error}", flush=True)
                continue
        return None, None

    def restore(self) -> None:
        if not self.args.resume:
            return
        source, state = self.find_checkpoint()
        if state is None:
            raise TrainingError(f"no readable checkpoint in {self.directory}")
        completed = int(state["episode"])
        target = self.campaign.episodes
        if completed > target and not self.args.allow_target_change:
            raise TrainingError(f"checkpoint has {completed} episodes, target is {target}")
        if completed == target and not self.args.allow_target_change:
            # Resuming a completed run would silently do nothing.
            raise TrainingError(
                f"checkpoint already has {completed} of {target} episodes; pass "
                "--allow-target-change only when deliberately extending the campaign")
        self.model.load_state_dict(state["model"])
        self.optimizer.load_state_dict(state["optimizer"])
        torch.set_rng_state(state["torch_rng"])
        self.start_episode = completed
        self.last_episode = completed
        self.best_validation = float(state.get("best_validation_aoi_s", state.get("best_evaluation_aoi_s", float("inf"))))
        self.best_episode = int(state.get("best_episode", 0))
        self.previous_elapsed = float(state["metrics"].get("elapsed_s", 0.0))
        self.resume_source = str(source)
        print(f"resumed from {source} at episode {completed}/{target}", flush=True)
        notify("mahdrl-10000:resume", f"Resumed at episode {completed}/{target} from {source.name}.",
               self.enabled)

    # --------------------------------------------------------------------- run
    def run(self) -> int:
        campaign = self.campaign
        args = self.args
        thread_setup(campaign["profile"])
        torch.manual_seed(campaign.seed)
        self.acquire_lock()
        if args.resume:
            self.restore()
        if not args.resume:
            torch.manual_seed(campaign.seed)
        self.config_hash = campaign.campaign_hash()
        self.write_protocol()
        atomic_json(self.directory / "STATUS.json", {
            "state": "running", "episode": self.start_episode, "episodes": campaign.episodes,
            "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "resume_source": self.resume_source,
        })
        notify("mahdrl-10000:start",
               f"10,000-episode training started at episode {self.start_episode} on "
               f"{campaign.deployment['wards'].__len__()} wards; seed {campaign.seed}.",
               self.enabled)
        self.session_started = time.monotonic()
        if not self.args.resume:
            (self.directory / "STOP").unlink(missing_ok=True)
        metrics_path = self.directory / "metrics.jsonl"
        csv_path = self.directory / "episodes.csv"
        new_csv = not csv_path.exists()
        previous_monitor = None
        exit_code = 0
        with csv_path.open("a", newline="", encoding="utf-8") as csv_stream:
            writer = csv.DictWriter(csv_stream, fieldnames=CSV_FIELDS, extrasaction="ignore")
            if new_csv:
                writer.writeheader()
            for episode in range(self.start_episode + 1, campaign.episodes + 1):
                if self.stopping or (self.directory / "STOP").exists():
                    exit_code = 0
                    self.finish_status("stopped_signal" if self.stopping else "stopped_request",
                                       episode - 1, exit_code)
                    notify("mahdrl-10000:stop",
                           f"Training stopped cleanly at episode {episode - 1}/{campaign.episodes}. "
                           "Resume with the same campaign file.", self.enabled)
                    break
                result = self.train_episode(episode)
                self.last_episode = episode
                with metrics_path.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(result) + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                writer.writerow({key: result.get(key) for key in CSV_FIELDS})
                csv_stream.flush()
                os.fsync(csv_stream.fileno())
                print(json.dumps(result), flush=True)

                rows = read_jsonl(metrics_path)
                monitor = analyse(rows)
                atomic_json(self.directory / "monitor.json", monitor)
                if threshold_crossed(previous_monitor, monitor):
                    notify("mahdrl-10000:divergence",
                           f"Divergence flag at episode {episode}: rolling AoI "
                           f"{monitor['rolling_weighted_aoi_s']:.3f}s vs best "
                           f"{monitor['best_weighted_aoi_s']:.3f}s.", self.enabled)
                previous_monitor = monitor
                self.progress_notifications(episode)

                if result.get("_best_improved"):
                    atomic_json(self.directory / "best.json", {
                        "episode": self.best_episode,
                        "validation_aoi_s": self.best_validation,
                        "selected_on": "three held-out seeds, full sweep",
                        "validation_seeds": list(campaign.validation_seeds),
                    })
                if result["peak_rss_mib"] > float(campaign["max_rss_gib"]) * 1024:
                    exit_code = 3
                    self.finish_status("stopped_memory", episode, exit_code)
                    notify("mahdrl-10000:memory",
                           f"Memory budget exceeded at episode {episode} "
                           f"({result['peak_rss_mib']:.0f} MiB). Checkpoint saved.", self.enabled)
                    break
                if args.stop_on_divergence and monitor["state"] == "diverged":
                    exit_code = 4
                    self.finish_status("stopped_divergence", episode, exit_code)
                    notify("mahdrl-10000:divergence-stop",
                           f"Stopped at episode {episode} because divergence was requested.", self.enabled)
                    break
            else:
                self.finish_status("complete", campaign.episodes, 0)
                self.write_manifest()
                notify("mahdrl-10000:done",
                       f"10,000-episode training completed on episode {campaign.episodes}. "
                       f"Best three-seed validation AoI {self.best_validation:.4f}s "
                       f"at episode {self.best_episode}.", self.enabled)
        return exit_code

    def write_protocol(self) -> None:
        atomic_json(self.directory / "protocol.json", {
            "campaign": self.campaign.values,
            "deployment": self.campaign.deployment,
            "campaign_hash": self.campaign.campaign_hash(),
            "model_hash": self.campaign.model_hash(),
            "campaign_file": str(self.campaign.path),
            "package_version": __import__("mahdrl_training").__version__,
            "project_root": str(bootstrap()),
            "reference_checkpoint": self.campaign.raw.get("reference_checkpoint"),
            "reference_checkpoint_sha256": self.campaign.raw.get("reference_checkpoint_sha256"),
            "initialization": self.initialization,
            "training_seeds": {"first": self.campaign.seed,
                               "last": self.campaign.seed + self.campaign.episodes - 1},
            "validation_seeds": list(self.campaign.validation_seeds),
            "episode_definition": "one bounded rollout of horizon environment steps = one PPO update",
        })

    def progress_notifications(self, episode: int) -> None:
        target = self.campaign.episodes
        for pct in (1, 5, 10, 25, 50, 75, 90):
            key = f"mahdrl-10000:p{pct}"
            threshold = max(1, math.ceil(target * pct / 100))
            if episode == threshold:
                notify(key, f"Training reached {pct}% (episode {episode}/{target}).", self.enabled)

    def finish_status(self, state: str, episode: int, code: int) -> None:
        atomic_json(self.directory / "STATUS.json", {
            "state": state, "episode": int(episode), "episodes": self.campaign.episodes,
            "exit_code": int(code),
            "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "resume_source": self.resume_source,
        })

    def write_manifest(self) -> None:
        import hashlib
        entries = {}
        for pattern in ("best.pt", "latest.pt", "metrics.jsonl", "episodes.csv", "monitor.json", "protocol.json"):
            path = self.directory / pattern
            if path.is_file():
                entries[pattern] = {"bytes": path.stat().st_size,
                                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        atomic_json(self.directory / "MANIFEST.json", {"files": entries,
                                                       "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})

    def train_episode(self, episode: int) -> dict:
        campaign = self.campaign
        args = self.args
        horizon = int(campaign["horizon"])
        index = episode - 1
        factor = 1.0
        if campaign["experiment"] == "curriculum":
            factor = 2.0 if index < 10 else 1.5 if index < 20 else 1.0
        environment = self.hospital
        if factor != 1.0:
            from dataclasses import replace
            environment = replace(self.hospital, network=replace(
                self.hospital.network,
                sampling_intervals_s=tuple(x * factor for x in self.hospital.network.sampling_intervals_s)))
        simulation = environment.simulation(seed=campaign.episode_seed(index))
        snapshot = simulation.snapshot()
        rollout, samples = [], []
        scale_total = sinr_total = sticky_total = ward_actions_total = 0
        update_started = time.monotonic()
        cpu_start = time.process_time()
        for _ in range(horizon):
            observation = observe(simulation, snapshot, self.guided)
            with torch.no_grad():
                actions, choices, old_log, _, value = self.model.decision(observation)
            result = simulation.step(actions=actions)
            for ward_action in actions.values():
                scale_total += float(getattr(ward_action, "sampling_scale", 1.))
                mode = getattr(ward_action, "association_mode", None)
                sinr_total += int(mode == "sinr")
                sticky_total += int(mode == "sticky")
                ward_actions_total += 1
            rollout.append((observation, choices, old_log, value, reward(
                result, snapshot, self.freshness, joint=self.model.joint_control)))
            samples.append(result)
            snapshot = result
        advantage, estimate, next_value = [], 0., 0.
        for _, _, _, value, score in reversed(rollout):
            estimate = score + .98 * next_value - float(value) + .98 * .95 * estimate
            advantage.append(estimate)
            next_value = float(value)
        advantages = torch.tensor(advantage[::-1])
        targets = advantages + torch.stack([item[3] for item in rollout])
        advantages = (advantages - advantages.mean()) / advantages.std().clamp_min(1e-5)
        if campaign["reward_norm"]:
            targets = targets / targets.std().clamp_min(1e-3)
        clipped = total = 0
        policy_loss = value_loss = entropy_term = torch.tensor(0.)
        for _ in range(3):
            self.optimizer.zero_grad()
            policy_loss = value_loss = entropy_term = 0.
            for position, (observation, choices, old_log, _, _) in enumerate(rollout):
                _, _, log_probability, entropy, value = self.model.decision(observation, choices)
                ratio = (log_probability - old_log).clamp(-10, 10).exp()
                objective = torch.minimum(ratio * advantages[position], ratio.clamp(.8, 1.2) * advantages[position])
                policy_loss = policy_loss + (-objective).mean() / horizon
                value_loss = value_loss + .5 * (value - targets[position]).square().mean() / horizon
                entropy_term = entropy_term + entropy.mean() / horizon
                loss = (-objective + .5 * (value - targets[position]).square()
                        - float(campaign["entropy_coef"]) * entropy) / horizon
                if not torch.isfinite(loss):
                    raise FloatingPointError(f"non-finite PPO loss at episode {episode}")
                loss.backward()
                clipped += int(((ratio - 1.).abs() > .2).sum())
                total += max(1, ratio.numel())
            grad_norm = nn.utils.clip_grad_norm_(self.model.parameters(), float(campaign["max_grad_norm"]),
                                                 error_if_nonfinite=True)
            self.optimizer.step()
        if campaign["lr_schedule"] == "cosine":
            progress = episode / max(1, campaign.episodes)
            for group in self.optimizer.param_groups:
                group["lr"] = float(campaign["learning_rate"]) * 0.5 * (1 + math.cos(math.pi * progress))
        elapsed = time.monotonic() - update_started
        rows = [row for sample in samples for row in sample["patients"]]

        def mean(entries):
            return sum(entries) / max(1, len(entries))

        metrics = {
            "episode": int(episode), "ppo_updates": 1, "environment_steps": horizon,
            "episode_reward": sum(item[4] for item in rollout),
            "weighted_aoi_s": mean([sample["metrics"]["weighted_interval_mean_aoi_s"] for sample in samples]),
            "mean_aoi_s": mean([row["aoi_s"] for row in rows]),
            "pdr": sum(row["received"] for row in snapshot["patients"]) /
                   max(1, sum(row["offered"] for row in snapshot["patients"])),
            "deadline_violations": mean([row["aoi_s"] > row["deadline_s"] for row in rows]),
            "mean_harvested_j": mean([row["stored_j"] for row in rows]),
            "battery_depletion_rate": mean([row["battery_net_j"] < 0 for row in rows]),
            "charging_w": mean([ward["charging_w"] for sample in samples
                                for ward in sample["ward_controls"].values()]),
            "steps_per_second": horizon / max(elapsed, 1e-9),
            "cpu_percent": 100 * (time.process_time() - cpu_start) / max(elapsed, 1e-9),
            "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
            "policy_loss": float(policy_loss), "value_loss": float(value_loss),
            "entropy": float(entropy_term), "grad_norm": float(grad_norm),
            "clip_fraction": clipped / max(1, total),
            "sampling_interval_factor": factor,
            "mean_sampling_scale": scale_total / max(1, ward_actions_total) if self.model.joint_control else None,
            "association_sinr_fraction": sinr_total / max(1, ward_actions_total) if self.model.joint_control else None,
            "association_sticky_fraction": sticky_total / max(1, ward_actions_total) if self.model.joint_control else None,
            "resume_source": self.resume_source,
        }
        for priority in ("normal", "moderate", "critical"):
            ages = [row["aoi_s"] for row in rows if row["priority"] == priority]
            metrics[priority + "_aoi_s"] = mean(ages) if ages else None
        metrics["battery_percent"] = 100 * mean([row["battery_fraction"] for row in rows])
        metrics["energy_outage_fraction"] = mean([row["outage"] for row in rows])

        probe = evaluate(self.model, self.hospital, campaign.validation_seed(index),
                         int(campaign["validation_horizon"]), self.guided)
        metrics["evaluation_aoi_s"] = probe["weighted_aoi_s"]
        metrics["validation_aoi_s"] = probe["weighted_aoi_s"]
        metrics["validation_pdr"] = probe["pdr"]
        metrics["validation_seed"] = probe["seed"]

        full = None
        if episode % int(campaign["validation_every"]) == 0 or episode == 1 or episode == campaign.episodes:
            full = self.full_validation(episode)
            metrics["full_validation_aoi_s"] = full["mean_weighted_aoi_s"]
            metrics["full_validation_pdr"] = full["mean_pdr"]
        metrics["best_validation_aoi_s"] = self.best_validation
        improved = bool(full and full["mean_weighted_aoi_s"] < self.best_validation)
        if improved:
            self.best_validation = full["mean_weighted_aoi_s"]
            self.best_episode = episode
            metrics["best_validation_aoi_s"] = self.best_validation
        metrics["_best_improved"] = improved

        session_elapsed = time.monotonic() - self.session_started
        metrics["elapsed_s"] = self.previous_elapsed + session_elapsed
        session_episodes = max(1, episode - self.start_episode)
        metrics["eta_s"] = (session_elapsed / session_episodes) * (campaign.episodes - episode)
        state = {
            "model": self.model.state_dict(), "optimizer": self.optimizer.state_dict(),
            "torch_rng": torch.get_rng_state(), "episode": int(episode),
            "model_hash": self.campaign.model_hash(), "campaign_hash": self.config_hash,
            "config": {**campaign.values, "deployment": campaign.deployment,
                       "policy_metadata": self.model.policy_metadata(),
                       "initialization": self.initialization},
            "best_validation_aoi_s": self.best_validation, "best_episode": self.best_episode,
            "metrics": {key: value for key, value in metrics.items() if not key.startswith("_")},
        }
        atomic_save(state, self.directory / "checkpoints" / f"episode-{episode:08d}.pt")
        atomic_save(state, self.directory / "latest.pt")
        if improved:
            atomic_save(state, self.directory / "best.pt")
        for path in sorted((self.directory / "checkpoints").glob("episode-*.pt"))[:-int(campaign["retain"])]:
            path.unlink()
        return metrics

    def full_validation(self, episode: int) -> dict:
        per_seed = [evaluate(self.model, self.hospital, seed, int(self.campaign["validation_horizon"]), self.guided)
                    for seed in self.campaign.validation_seeds]
        document = {"episode": int(episode), "seeds": per_seed,
                    "mean_weighted_aoi_s": sum(row["weighted_aoi_s"] for row in per_seed) / len(per_seed),
                    "mean_pdr": sum(row["pdr"] for row in per_seed) / len(per_seed),
                    "mean_deadline_violations": sum(row["deadline_violations"] for row in per_seed) / len(per_seed)}
        with (self.directory / "validation" / "validation.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(document) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        return document


def dry_run(campaign, args) -> int:
    """Build everything and take one greedy step-free decision; change no weights.

    The report proves the pipeline is wired without starting the 10,000-episode
    run: the model is constructed, a hospital is built and one forward pass is
    evaluated under ``no_grad``.  No environment step, no optimizer step and no
    ``.pt`` file are produced.
    """
    thread_setup(campaign["profile"])
    torch.manual_seed(campaign.seed)
    hospital = campaign_config.load_hospital(campaign.deployment)
    model = GuidedPolicy(int(campaign["packet_options"]), bool(campaign["joint_control"]),
                         campaign.prior_mode, campaign.prior_bias_nats)
    initialization = load_reference(campaign, model)
    simulation = hospital.simulation(seed=campaign.seed)
    snapshot = simulation.snapshot()
    guided = campaign["experiment"] in {"guided", "freshness", "curriculum"}
    before = {key: value.clone() for key, value in model.state_dict().items()}
    with torch.inference_mode():
        actions = model.decision(observe(simulation, snapshot, guided), greedy=True)[0]
    changed = [key for key, value in model.state_dict().items() if not torch.equal(before[key], value)]
    output = campaign_config.resolve_output(campaign, args.directory)
    report = {
        "mode": "dry-run", "campaign_file": str(campaign.path),
        "episodes": campaign.episodes, "episode_definition": "one bounded rollout = one PPO update",
        "horizon": int(campaign["horizon"]), "training_seeds": [campaign.seed,
                                                                 campaign.seed + campaign.episodes - 1],
        "validation_seeds": list(campaign.validation_seeds),
        "validation_every": int(campaign["validation_every"]),
        "wards": len(campaign.deployment["wards"]),
        "beds": sum(int(ward.get("beds", 1)) for ward in campaign.deployment["wards"]),
        "parameters": sum(parameter.numel() for parameter in model.parameters()),
        "prior_mode": model.prior_mode, "prior_bias_nats": model.prior_bias_nats,
        "initialization": initialization,
        "actions_at_initial_state": {str(key): {"code": value.code,
                                                "charging_fraction": value.charging_fraction}
                                     for key, value in actions.items()},
        "weights_changed": changed,
        "environment_steps_total": campaign.episodes * int(campaign["horizon"]),
        "estimated_hours_from_500_episode_campaign": campaign_config.expected_runtime_seconds(
            campaign.episodes) / 3600,
        "output_directory": str(output), "output_directory_exists": output.is_dir(),
        "checkpoint_files_written": 0,
    }
    if args.dry_run_report:
        target = Path(args.dry_run_report).expanduser().resolve()
        target.parent.mkdir(parents=True, exist_ok=True)
        atomic_json(target, report)
    print(json.dumps(report, indent=2), flush=True)
    return 0


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, default=PACKAGE_ROOT / "configs" / "training-10000.json")
    parser.add_argument("--episodes", type=int, default=None, help="override for short verification runs")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--directory", type=Path, default=None)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--fresh", action="store_true",
                        help="start from random weights instead of the campaign reference checkpoint")
    parser.add_argument("--allow-target-change", action="store_true")
    parser.add_argument("--no-notify", action="store_true")
    parser.add_argument("--stop-on-divergence", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--dry-run-report", type=Path, default=None)
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    campaign = campaign_config.load(args.campaign, episodes=args.episodes, seed=args.seed)
    if args.dry_run:
        return dry_run(campaign, args)
    runner = Runner(campaign, args)

    def stop(signum, _frame):
        runner.stopping = True
        runner.stop_requests += 1
        print(f"signal {signum} received; stopping after the current episode", flush=True)

    for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, stop)
    try:
        return runner.run()
    except Exception as error:
        runner.finish_status("failed", runner.last_episode, 1)
        notify("mahdrl-10000:fail", f"Training failed ({type(error).__name__}): {error}", runner.enabled)
        raise


if __name__ == "__main__":
    sys.exit(main())
