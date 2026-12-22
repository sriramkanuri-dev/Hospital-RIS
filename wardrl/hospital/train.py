"""Bounded CPU PPO updates with atomic episode-boundary checkpoints."""
import argparse
from dataclasses import replace
import fcntl
import hashlib
import json
import os
import pickle
from pathlib import Path
import resource
import signal
import time

import numpy as np
import torch
from torch import nn

from .learning import HierarchicalPolicy, observe, reward
from .settings import HospitalSettings
from .topology import HospitalConfig, WardConfig

PROFILES = {"eco": (4, 16), "balanced": (6, 32), "performance": (8, 64)}


def load_local_checkpoint(path):
    """Load a locally generated checkpoint with a narrow NumPy metadata allowlist."""
    allowed = [np.core.multiarray.scalar, np.dtype]
    for name in ("Int64DType", "Float64DType"):
        cls = getattr(getattr(np, "dtypes", None), name, None)
        if cls is not None:
            allowed.append(cls)
    with torch.serialization.safe_globals(allowed):
        return torch.load(path, map_location="cpu", weights_only=True)


def normalize_critic_targets(targets):
    """Scale value targets by true rollout RMS (no mean-centering)."""
    rms = targets.square().mean().sqrt().clamp_min(1e-3)
    return targets / rms


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--updates", type=int)
    parser.add_argument("--wards", type=int)
    parser.add_argument("--beds", type=int)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--config", type=Path, help="Optional heterogeneous hospital JSON")
    parser.add_argument("--directory", type=Path, default=Path("runs/hospital"))
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--warm-start-checkpoint", type=Path,
                        help="Initialize policy weights from a trusted local checkpoint, reset optimizer and start a separate candidate run")
    parser.add_argument("--retain", type=int, default=4)
    parser.add_argument("--max-rss-gib", type=float, default=6.)
    parser.add_argument("--experiment", choices=("control", "guided", "freshness", "curriculum"))
    parser.add_argument("--reuse-channels", type=int, default=None,
                        help="Inter-ward co-channel reuse factor (1 = historical single channel)")
    parser.add_argument("--min-patient-rate", type=float, default=None,
                        help="Per-patient minimum allocated rate in bit/s")
    parser.add_argument("--packet-options", type=int, default=None,
                        help="0 disables the learned airtime-cap action; 3 enables {1,2,4} packets/interval")
    parser.add_argument("--joint-control", action="store_true",
                        help="Let the policy choose the sampling rate and AP association rule as well")
    parser.add_argument("--ns3-compatible-actions", action="store_true",
                        help="Pin rate, weight, AP-limit and packet-cap heads to the neutral values the "
                             "persistent ns-3 evaluator can execute")
    parser.add_argument("--adaptive-workload", action="store_true",
                        help="Train under the closed-loop sampling workload (presets.adaptive-closed-loop)")
    parser.add_argument("--learning-rate", type=float, default=3e-4,
                        help="Adam learning rate (stability experiment)")
    parser.add_argument("--entropy-coef", type=float, default=.005,
                        help="PPO entropy bonus (stability experiment)")
    parser.add_argument("--reward-norm", action="store_true",
                        help="Scale critic value targets by rollout RMS (legacy CLI name)")
    parser.add_argument("--max-grad-norm", type=float, default=1.,
                        help="Gradient-norm clip (stability experiment)")
    parser.add_argument("--dynamic-phase-max-s", type=float, default=0.,
                        help="Dynamic scenarios only: start each training episode at a uniformly random "
                             "scenario time in [0, value] s so short episodes sample AP faults, "
                             "deterioration and steady-state shadowing (0 keeps historical behaviour)")
    parser.add_argument("--horizon", type=int, default=None,
                        help="Override the profile's steps per update (episode length = horizon x interval)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Resolve and validate the warm start/configuration, then exit before "
                             "any optimizer step or checkpoint write")
    args = parser.parse_args()
    dry_run = bool(args.dry_run)
    if not dry_run:
        args.directory.mkdir(parents=True, exist_ok=True)
        training_lock = (args.directory / ".training.lock").open("a")
        try:
            fcntl.flock(training_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("another trainer is using this directory")
    latest = args.directory / "latest.pt"
    archives = sorted(args.directory.glob("update-*.pt"), reverse=True)
    state = None
    warm_start = args.warm_start_checkpoint is not None
    if warm_start and args.resume:
        parser.error("--warm-start-checkpoint and --resume are mutually exclusive")
    candidates = ([args.warm_start_checkpoint] if warm_start else
                  list(dict.fromkeys([*archives[:1], latest, *archives[1:]])))
    for candidate in candidates:
        if not candidate.is_file():
            continue
        try:
            recovered = load_local_checkpoint(candidate)
            required = {"model", "optimizer", "update", "config", "torch_rng", "config_hash", "metrics"}
            if not isinstance(recovered, dict) or not required.issubset(recovered):
                raise ValueError("missing checkpoint fields")
        except (OSError, EOFError, RuntimeError, pickle.UnpicklingError, ValueError, IndexError) as error:
            print(f"Skipping unreadable checkpoint {candidate}: {error}", flush=True)
            continue
        state = recovered
        break
    if state is None and (warm_start or args.resume or archives or latest.exists()):
        parser.error("no readable recovery checkpoint")
    # Resume keeps the action semantics recorded in the checkpoint; a warm
    # start must opt in explicitly so its provenance is unambiguous.
    if state and not warm_start:
        args.ns3_compatible_actions = bool(args.ns3_compatible_actions or
                                           state["config"].get("ns3_compatible_actions", False))
    if args.updates is None:
        args.updates = state["metrics"].get("total_updates", 100) if state else 100
    defaults = {"profile": "balanced", "wards": 10, "beds": 10, "seed": 123}
    for key, fallback in defaults.items():
        if getattr(args, key) is None:
            setattr(args, key, state["config"][key] if state else fallback)
    if min(args.wards, args.beds, args.updates, args.retain) < 1 or args.max_rss_gib <= 0:
        parser.error("wards, beds, updates and retention must be positive")
    threads, horizon = PROFILES[args.profile]
    if args.horizon is not None:
        if args.horizon < 2:
            parser.error("--horizon must be at least 2")
        horizon = args.horizon
    torch.set_num_threads(threads)
    if torch.get_num_interop_threads() != 1:
        torch.set_num_interop_threads(1)
    torch.manual_seed(args.seed)
    packet_options = (args.packet_options if args.packet_options is not None
                      else (state["config"].get("packet_options", 0) if state else 0))
    if packet_options not in (0, 3):
        parser.error("packet options must be 0 or 3")
    joint_control = bool(args.joint_control or (state and state["config"].get("joint_control", False)))
    model = HierarchicalPolicy(packet_options, joint_control)
    model.compatible_actions = bool(args.ns3_compatible_actions)
    optimizer = torch.optim.Adam(model.parameters(), lr=args.learning_rate)
    provenance = {key: getattr(args, key) for key in ("seed", "profile", "wards", "beds")}
    if joint_control:
        provenance["joint_control"] = True
    if model.compatible_actions:
        provenance["ns3_compatible_actions"] = True
    provenance["stability"] = {"learning_rate": args.learning_rate,
                               "entropy_coef": args.entropy_coef,
                               "reward_norm": args.reward_norm,
                               "max_grad_norm": args.max_grad_norm}
    experiment = args.experiment or (state["config"].get("experiment") if state else None)
    guided = experiment in {"guided", "freshness", "curriculum"}
    if experiment:
        provenance["experiment"] = experiment
    if packet_options:
        provenance["packet_options"] = packet_options
    provenance["architecture_version"] = (4 if joint_control else 3 if packet_options else 2)
    hospital = (HospitalSettings.load(args.config) if args.config else HospitalSettings(
        topology=HospitalConfig(wards=(WardConfig(beds=args.beds),) * args.wards)))
    network_overrides = {}
    if args.reuse_channels is not None:
        network_overrides["reuse_channels"] = args.reuse_channels
    if args.min_patient_rate is not None:
        network_overrides["min_patient_rate_bps"] = args.min_patient_rate
    adaptive_workload = bool(args.adaptive_workload or (state and state["config"].get("adaptive_workload", False)))
    if adaptive_workload:
        from .presets import ADAPTIVE_CLOSED_LOOP
        network_overrides.update(ADAPTIVE_CLOSED_LOOP)
        provenance["adaptive_workload"] = True
    if network_overrides:
        hospital = replace(hospital, network=replace(hospital.network, **network_overrides))
        provenance["network_overrides"] = network_overrides
    if args.dynamic_phase_max_s < 0:
        parser.error("--dynamic-phase-max-s must be nonnegative")
    if args.dynamic_phase_max_s > 0:
        provenance["dynamic_phase_max_s"] = args.dynamic_phase_max_s
    if args.horizon is not None:
        provenance["horizon"] = horizon
    provenance["hospital"] = hospital.export()
    config_hash = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
    if state and args.config is None:
        hospital = HospitalSettings.from_mapping(state["config"]["hospital"])
        provenance["hospital"] = hospital.export()
        config_hash = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
    start_update = 0
    best = float("inf")
    previous_elapsed = 0.
    if state:
        saved = dict(state["config"])
        original_hash = hashlib.sha256(json.dumps(saved, sort_keys=True).encode()).hexdigest()
        saved["hospital"] = HospitalSettings.from_mapping(saved["hospital"]).export()
        if not warm_start and saved.get("warm_start"):
            # A resumed candidate keeps the provenance of the checkpoint it was
            # initialized from; recomputing the hash without it made every
            # warm-started candidate unresumable.
            provenance["warm_start"] = saved["warm_start"]
            config_hash = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
        if original_hash != state["config_hash"] or json.dumps(saved, sort_keys=True) != json.dumps(provenance, sort_keys=True):
            if not warm_start:
                parser.error("checkpoint configuration differs from requested configuration")
        model.load_state_dict(state["model"])
        if warm_start:
            # A warm start deliberately transfers only compatible policy weights.
            # New workload/hyperparameters get a fresh Adam state and validation history.
            provenance["warm_start"] = {
                "checkpoint": str(args.warm_start_checkpoint.resolve()),
                "sha256": hashlib.sha256(args.warm_start_checkpoint.read_bytes()).hexdigest(),
                "source_update": int(state["update"]),
                "optimizer_reset": True,
            }
            config_hash = hashlib.sha256(json.dumps(provenance, sort_keys=True).encode()).hexdigest()
            start_update = 0
        else:
            optimizer.load_state_dict(state["optimizer"])
            torch.set_rng_state(state["torch_rng"])
            start_update = state["update"]
            best = state.get("best_evaluation_aoi_s", float("inf"))
            previous_elapsed = state["metrics"]["elapsed_s"]
    if dry_run:
        print(json.dumps({
            "dry_run": True,
            "warm_start": warm_start,
            "source_checkpoint": (str(args.warm_start_checkpoint.resolve())
                                  if warm_start else None),
            "source_sha256": provenance.get("warm_start", {}).get("sha256"),
            "source_update": provenance.get("warm_start", {}).get("source_update"),
            "start_update": start_update,
            "target_updates": args.updates,
            "output_directory": str(args.directory.resolve()),
            "architecture_version": provenance.get("architecture_version"),
            "joint_control": joint_control,
            "packet_options": packet_options,
            "experiment": experiment,
            "adaptive_workload": adaptive_workload,
            "ns3_compatible_actions": bool(model.compatible_actions),
            "learning_rate": args.learning_rate,
            "config_hash": config_hash,
            "wards": len(hospital.topology.wards),
            "patients": sum(int(ward.beds) for ward in hospital.topology.wards),
            "parameters": sum(parameter.numel() for parameter in model.parameters()),
        }, indent=2), flush=True)
        return
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    started = time.monotonic()
    for update in range(start_update, args.updates):
        if stopping:
            break
        interval_factor = (2. if update < 10 else 1.5 if update < 20 else 1.) if experiment == "curriculum" else 1.
        environment = hospital
        if interval_factor != 1.:
            environment = replace(hospital, network=replace(hospital.network, sampling_intervals_s=tuple(
                x * interval_factor for x in hospital.network.sampling_intervals_s)))
        simulation = environment.simulation(seed=args.seed + update)
        if args.dynamic_phase_max_s > 0 and getattr(simulation, "dynamics", None) is not None:
            phase = np.random.default_rng([args.seed, update, 0x504841]).uniform(0., args.dynamic_phase_max_s)
            simulation.dynamics_offset_s = float(phase)
        snapshot = simulation.snapshot()
        rollout = []
        samples = []
        scale_total = sinr_total = sticky_total = ward_actions_total = 0
        update_started = time.monotonic()
        cpu_start = time.process_time()
        for _ in range(horizon):
            observation = observe(simulation, snapshot, guided)
            with torch.no_grad():
                actions, choices, old_log, _, value = model.decision(observation)
            result = simulation.step(actions=actions)
            for ward_action in actions.values():
                scale_total += float(getattr(ward_action, "sampling_scale", 1.))
                mode = getattr(ward_action, "association_mode", None)
                sinr_total += int(mode == "sinr")
                sticky_total += int(mode == "sticky")
                ward_actions_total += 1
            rollout.append((observation, choices, old_log, value, reward(
                result, snapshot, experiment in {"freshness", "curriculum"}, joint=joint_control)))
            samples.append(result)
            snapshot = result
        advantage = []
        estimate = 0.
        next_value = 0.
        for _, _, _, value, score in reversed(rollout):
            estimate = score + .98 * next_value - float(value) + .98 * .95 * estimate
            advantage.append(estimate)
            next_value = float(value)
        advantages = torch.tensor(advantage[::-1])
        targets = advantages + torch.stack([item[3] for item in rollout])
        advantages = (advantages - advantages.mean()) / advantages.std().clamp_min(1e-5)
        if args.reward_norm:
            # The critic target moves with reward scale; true RMS scaling keeps
            # the value loss comparable across joint reward terms.
            targets = normalize_critic_targets(targets)
        clipped = total = 0
        for _ in range(3):
            optimizer.zero_grad()
            policy_loss = value_loss = entropy_term = 0.
            for index, (observation, choices, old_log, _, _) in enumerate(rollout):
                _, _, log_probability, entropy, value = model.decision(observation, choices)
                ratio = (log_probability - old_log).clamp(-10, 10).exp()
                objective = torch.minimum(ratio * advantages[index], ratio.clamp(.8, 1.2) * advantages[index])
                policy_loss = policy_loss + (-objective).mean() / horizon
                value_loss = value_loss + .5 * (value - targets[index]).square().mean() / horizon
                entropy_term = entropy_term + entropy.mean() / horizon
                loss = (-objective + .5 * (value - targets[index]).square()
                        - args.entropy_coef * entropy) / horizon
                if not torch.isfinite(loss):
                    raise FloatingPointError("Nonfinite PPO loss")
                loss.backward()
                clipped += int(((ratio - 1.).abs() > .2).sum())
                total += max(1, ratio.numel())
            grad_norm = nn.utils.clip_grad_norm_(model.parameters(), args.max_grad_norm,
                                                 error_if_nonfinite=True)
            optimizer.step()
        clip_fraction = clipped / max(1, total)
        elapsed = time.monotonic() - update_started
        rows = [row for sample in samples for row in sample["patients"]]
        mean = lambda entries: sum(entries) / max(1, len(entries))
        metrics = {"update": update + 1, "episode_reward": sum(item[4] for item in rollout),
                   "weighted_aoi_s": mean([sample["metrics"]["weighted_interval_mean_aoi_s"] for sample in samples]),
                   "mean_aoi_s": mean([row["aoi_s"] for row in rows]),
                   "pdr": sum(row["received"] for row in snapshot["patients"]) /
                   max(1, sum(row["offered"] for row in snapshot["patients"])),
                   "deadline_violations": mean([row["aoi_s"] > row["deadline_s"] for row in rows]),
                   "mean_harvested_j": mean([row["stored_j"] for row in rows]),
                   "battery_depletion_rate": mean([row["battery_net_j"] < 0 for row in rows]),
                   "charging_w": mean([ward["charging_w"] for sample in samples for ward in sample["ward_controls"].values()]),
                   "steps_per_second": horizon / elapsed, "elapsed_s": time.monotonic() - started,
                   "cpu_percent": 100 * (time.process_time() - cpu_start) / elapsed,
                   "peak_rss_mib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
                   "policy_loss": float(policy_loss), "value_loss": float(value_loss),
                   "entropy": float(entropy_term), "grad_norm": float(grad_norm),
                   "clip_fraction": clip_fraction,
                   "mean_sampling_scale": scale_total / max(1, ward_actions_total) if joint_control else None,
                   "association_sinr_fraction": sinr_total / max(1, ward_actions_total) if joint_control else None,
                   "association_sticky_fraction": sticky_total / max(1, ward_actions_total) if joint_control else None,
                   "checkpoint": str(latest)}
        for priority in ("normal", "moderate", "critical"):
            ages = [row["aoi_s"] for row in rows if row["priority"] == priority]
            metrics[priority + "_aoi_s"] = mean(ages) if ages else None
        evaluation = hospital.simulation(seed=args.seed + 1_000_000)
        observed = evaluation.snapshot()
        evaluation_cost = []
        with torch.inference_mode():
            for _ in range(horizon):
                control = model.decision(observe(evaluation, observed, guided), greedy=True)[0]
                observed = evaluation.step(actions=control)
                evaluation_cost.append(observed["metrics"]["weighted_interval_mean_aoi_s"])
        evaluated_age = mean(evaluation_cost)
        is_best = evaluated_age < best
        best = min(best, evaluated_age)
        runtime = time.monotonic() - started
        metrics.update(sampling_interval_factor=interval_factor, episode=update + 1, total_updates=args.updates,
                       evaluation_aoi_s=evaluated_age, elapsed_s=previous_elapsed + runtime,
                       eta_s=runtime / (update + 1 - start_update) * (args.updates - update - 1),
                       battery_percent=100 * mean([row["battery_fraction"] for row in rows]),
                       energy_outage_fraction=mean([row["outage"] for row in rows]))
        state = {"model": model.state_dict(), "optimizer": optimizer.state_dict(), "torch_rng": torch.get_rng_state(),
                 "update": update + 1, "config_hash": config_hash, "config": provenance,
                 "best_evaluation_aoi_s": best, "metrics": metrics}
        archive = args.directory / f"update-{update + 1:08}.pt"
        for path in (archive, latest, *((args.directory / "best.pt",) if is_best else ())):
            temporary = path.with_suffix(".tmp")
            with temporary.open("wb") as stream:
                torch.save(state, stream)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(path)
        for path in sorted(args.directory.glob("update-*.pt"))[:-args.retain]:
            path.unlink()
        with (args.directory / "metrics.jsonl").open("a") as stream:
            print(json.dumps(metrics), file=stream)
        print(json.dumps(metrics), flush=True)
        if metrics["peak_rss_mib"] > args.max_rss_gib * 1024:
            print("Memory budget exceeded. Checkpoint saved at the completed update.", flush=True)
            break


if __name__ == "__main__":
    try:
        main()
    except (Exception, SystemExit) as error:
        from .notify import PRIVATE, enqueue
        if (PRIVATE / "subscription.txt").exists() and getattr(error, "code", 1) != 0:
            try:
                enqueue(f"failure:{time.time_ns()}", f"Training failed ({type(error).__name__}). Check the trainer log before recovery.")
            except OSError:
                pass
        raise
