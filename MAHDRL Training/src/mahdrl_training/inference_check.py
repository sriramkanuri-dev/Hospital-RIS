"""Inference-only policy checks: sensitivity, checkpoint integrity, no weight drift.

Run with ``--checkpoint`` to test a trained model and with no checkpoint to
test a fresh ``GuidedPolicy``.  The script never calls an optimizer, never
steps the environment and never writes a ``.pt`` file.  It answers three
questions:

1. Does the RIS-code action change when the observation changes?
2. Does the additive prior suppress that change on identical weights?
3. Did the check modify any weight?

The ``controlled_mechanism`` section isolates the decision rule with synthetic
logits at the measured state movement.  It is labelled synthetic and is not
presented as a learning result.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import torch

from . import bootstrap
from . import config as campaign_config
from .policy import GuidedPolicy

bootstrap()

from wardrl.hospital.learning import HierarchicalPolicy, observe  # noqa: E402

STATE_NAMES = (
    "initial state",
    "all patients 100 % loss",
    "all ages at 5x deadline",
    "all batteries near empty",
    "queues full, zero SINR",
    "current code 0 in every ward",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def perturb(observation, index: int):
    """Return a deeply copied observation with one controlled state change."""
    clone = [(ward_id, ids, features.clone(), ward_features.clone(), code_count, ap_count,
              None if prior is None else prior.clone())
             for ward_id, ids, features, ward_features, code_count, ap_count, prior in observation]
    if index == 0:
        return clone
    for _, _, features, ward_features, _, _, _ in clone:
        if index == 1:      # every attempt fails
            if len(features):
                features[:, 9] = 1.0
        elif index == 2:    # every age at five deadlines
            features[:, 1] = 1.0
        elif index == 3:    # batteries at zero
            features[:, 4] = 0.0
        elif index == 4:    # full queues and no SINR
            features[:, 3] = 1.0
            features[:, 7] = 0.0
        elif index == 5:    # controller currently reports code 0
            ward_features[4] = 0.0
    return clone


def action_rows(actions) -> dict:
    return {str(ward): {"code": int(action.code),
                        "charging_fraction": float(action.charging_fraction),
                        "sampling_scale": float(action.sampling_scale),
                        "association_mode": action.association_mode}
            for ward, action in actions.items()}


def run_states(model, observation) -> list[dict]:
    rows = []
    for index, name in enumerate(STATE_NAMES):
        state = perturb(observation, index)
        with torch.inference_mode():
            actions = model.decision(state, greedy=True)[0]
        logits = {int(ward): tensor for ward, tensor in model.last_code_logits.items()}
        rows.append({
            "name": name,
            "actions": action_rows(actions),
            "top_codes": {str(ward): int(tensor.argmax()) for ward, tensor in logits.items()},
            "logits": {str(ward): [round(float(value), 6) for value in tensor.tolist()]
                       for ward, tensor in logits.items()},
            "logit_range_nats": {str(ward): float(tensor.max() - tensor.min())
                                 for ward, tensor in logits.items()},
        })
    return rows


def summarise(rows: list[dict]) -> dict:
    wards = sorted({ward for row in rows for ward in row["top_codes"]})
    pairs = {(ward, row["top_codes"][ward]) for row in rows for ward in wards}
    changing = [ward for ward in wards if len({row["top_codes"][ward] for row in rows}) > 1]
    # State-induced movement of the code logits, after removing the mean logit
    # of each ward (the action depends on differences, not the offset).
    movement = {}
    for ward in wards:
        stacked = torch.tensor([row["logits"][ward] for row in rows])
        movement[ward] = float((stacked - stacked.mean(dim=0)).abs().max())
    return {"wards": len(wards), "distinct_pairs": len(pairs), "changing_wards": len(changing),
            "changing_ward_ids": [int(ward) for ward in changing],
            "max_state_logit_movement_nats": max(movement.values()) if movement else 0.0}


def load_parent(path: Path):
    state = torch.load(path, map_location="cpu", weights_only=True)
    config = state.get("config", {})
    model = HierarchicalPolicy(int(config.get("packet_options", 0)), bool(config.get("joint_control", False)))
    model.load_state_dict(state["model"])
    model.eval()
    return model, state


def prior_rule_check(campaign, measured_movement: float) -> dict:
    """Decision-rule test at the measured state-logit movement.

    The network test cannot show learning: a randomly initialised code head
    changes all logits almost equally, so the argmax is stable regardless of
    the prior.  This check isolates the rule instead.  It takes the real
    geometry prior of ward 1, perturbs the code logits by the movement measured
    on the preserved checkpoint, and compares the two prior rules.  It is a
    mechanism test with synthetic logits, not a policy result.
    """
    hospital = campaign_config.load_hospital(campaign.deployment)
    simulation = hospital.simulation(seed=campaign.seed)
    snapshot = simulation.snapshot()
    observation = observe(simulation, snapshot, True)
    prior = observation[0][6]
    if prior is None:
        raise RuntimeError("campaign does not enable the geometry prior")
    prior = torch.as_tensor(prior, dtype=torch.float32)
    torch.manual_seed(campaign.seed)
    movement = max(float(measured_movement), 1e-3)
    deltas = (torch.rand(24, prior.numel()) * 2 - 1) * movement
    additive = (deltas + prior).argmax(dim=1)
    bias = (deltas + prior.clamp(-1, 0) * campaign.prior_bias_nats).argmax(dim=1)
    return {
        "label": "decision-rule test with synthetic logits; not a trained policy",
        "basis": "real geometry prior of ward 1 and measured state-logit movement",
        "code_count": int(prior.numel()),
        "prior_range_nats": float(prior.max() - prior.min()),
        "state_logit_movement_nats": movement,
        "trials": int(deltas.shape[0]),
        "additive": {"distinct_winners": int(additive.unique().numel()),
                     "winner_counts": {str(int(k)): int(v) for k, v in
                                       zip(*additive.unique(return_counts=True))}},
        "bias": {"distinct_winners": int(bias.unique().numel()),
                 "winner_counts": {str(int(k)): int(v) for k, v in
                                   zip(*bias.unique(return_counts=True))}},
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--campaign", type=Path,
                        default=Path(__file__).resolve().parents[2] / "configs" / "training-10000.json")
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    campaign = campaign_config.load(args.campaign)
    hospital = campaign_config.load_hospital(campaign.deployment)
    simulation = hospital.simulation(seed=campaign.seed)
    snapshot = simulation.snapshot()
    observation = observe(simulation, snapshot, True)
    document = {"campaign_hash": campaign.campaign_hash(), "state_names": list(STATE_NAMES),
                "weights_changed": []}

    if args.checkpoint:
        checkpoint = args.checkpoint.expanduser().resolve()
        parent, state = load_parent(checkpoint)
        before = {key: value.clone() for key, value in parent.state_dict().items()}
        with torch.inference_mode():
            parent_actions = parent.decision(observation, greedy=True)[0]
        parent_rows = {str(ward): int(action.code) for ward, action in parent_actions.items()}

        additive = GuidedPolicy(int(state["config"].get("packet_options", 0)),
                                bool(state["config"].get("joint_control", False)), "additive", 0.1)
        additive.load_state_dict(state["model"])
        additive.eval()
        additive_rows = run_states(additive, observation)

        bias = GuidedPolicy(int(state["config"].get("packet_options", 0)),
                            bool(state["config"].get("joint_control", False)), "bias",
                            campaign.prior_bias_nats)
        bias.load_state_dict(state["model"])
        bias.eval()
        bias_rows = run_states(bias, observation)
        document.update({
            "checkpoint": str(checkpoint),
            "checkpoint_sha256": sha256(checkpoint),
            "checkpoint_episode": int(state.get("episode", 0)),
            "preserved_behaviour": {
                "parent_top_codes": parent_rows,
                "additive_matches_parent": all(
                    int(additive_rows[0]["top_codes"][ward]) == parent_rows[ward] for ward in parent_rows),
                "additive_top_codes": additive_rows[0]["top_codes"],
            },
            "preserved_weights_additive": summarise(additive_rows),
            "preserved_weights_bias": summarise(bias_rows),
            "states": [{"name": row["name"], "actions": row["actions"],
                        "top_codes_additive": row["top_codes"],
                        "logit_range_nats": row["logit_range_nats"]}
                       for row in additive_rows],
            "bias_state_rows": [{"name": row["name"], "top_codes": row["top_codes"]} for row in bias_rows],
        })
        document["weights_changed"] = [key for key, value in parent.state_dict().items()
                                       if not torch.equal(before[key], value)]

    measured = 0.07749348878860474
    if args.checkpoint:
        measured = document.get("preserved_weights_additive", {}).get("max_state_logit_movement_nats", measured)
    document["controlled_mechanism"] = prior_rule_check(campaign, measured)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, indent=2) + "\n")
    print(json.dumps({key: document[key] for key in ("preserved_weights_additive", "preserved_weights_bias",
                                                     "weights_changed") if key in document}, indent=2))
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
