"""Policy with a bounded, state-independent geometry prior.

The preserved policy adds the geometry prior directly to the RIS-code logits.
The prior is scaled to ``[-6, 0]`` nats, so on the 17-code codebook it
overrides the learned code head for every state: the measured controller chose
code 7 in all twelve perturbed states, with and without the prior.  A prior
that large is a lookup table, not a hint.

This module keeps the network and the action space byte-compatible with
``wardrl.hospital.learning.HierarchicalPolicy`` but changes where the prior
acts:

``bias`` (default)
    The prior becomes a fixed, state-independent bias of at most 0.1 nats on
    the code head.  It nudges early exploration toward the geometry-selected
    code and leaves the state-dependent logits in control.  The bias is
    recomputed from geometry if the codebook changes; it is not a learned
    parameter and is not stored in the checkpoint.

``additive``
    The historical behaviour, reproduced exactly for comparison and for
    loading preserved checkpoints.  ``prior_scale`` multiplies the prior.

No observation feature is rescaled.  In particular, harvested energy stays in
its measured units even though it is about ten orders of magnitude below the
per-tick consumption; changing that scale would manufacture sensitivity the
physics does not support.
"""
from __future__ import annotations

import math

import torch
from torch import nn
from torch.distributions import Categorical

from . import bootstrap

bootstrap()

from wardrl.hospital.learning import HierarchicalPolicy  # noqa: E402
from wardrl.hospital.radio import MAX_CODES  # noqa: E402
from wardrl.hospital.sim import WardAction  # noqa: E402


class GuidedPolicy(HierarchicalPolicy):
    """Hierarchical policy with a bounded geometry prior."""

    def __init__(self, packet_options: int = 0, joint_control: bool = False,
                 prior_mode: str = "bias", prior_bias_nats: float = 0.1):
        super().__init__(packet_options=packet_options, joint_control=joint_control)
        if prior_mode not in ("bias", "additive"):
            raise ValueError("prior_mode must be 'bias' or 'additive'")
        if not 0.0 <= float(prior_bias_nats) <= 0.5:
            raise ValueError("prior_bias_nats must be in [0, 0.5]")
        self.prior_mode = prior_mode
        self.prior_bias_nats = float(prior_bias_nats)
        self.prior_scale = 1.0
        # Diagnostics: the RIS-code logits of the most recent decision, per ward.
        self.last_code_logits: dict[int, torch.Tensor] = {}
        self._code_bias: dict[tuple[int, int], torch.Tensor] = {}

    # ------------------------------------------------------------------ helpers
    def code_bias(self, ward_id: int, code_count: int, prior: torch.Tensor | None) -> torch.Tensor:
        """Return the fixed per-code bias for one ward.

        The result depends only on geometry and the codebook length, never on
        the current patient state.  The cache key includes both so a changed
        codebook cannot silently reuse an old bias.
        """
        key = (int(ward_id), int(code_count))
        if key not in self._code_bias:
            if prior is None:
                bias = torch.zeros(int(code_count), dtype=torch.float32)
            else:
                values = torch.as_tensor(prior, dtype=torch.float32).flatten()[: int(code_count)]
                if values.numel() < int(code_count):
                    values = torch.cat((values, values.new_zeros(int(code_count) - values.numel())))
                bias = values.clamp(-1.0, 0.0) * self.prior_bias_nats
            self._code_bias[key] = bias
        return self._code_bias[key]

    # ----------------------------------------------------------------- decision
    def decision(self, observation, decisions=None, greedy=False):
        """Joint hierarchical decision.

        This mirrors ``HierarchicalPolicy.decision`` line for line except for
        the RIS-code logits.  ``tests/test_training_package.py`` asserts that the
        ``additive`` mode reproduces the parent under a fixed seed.
        """
        encoded = [self.patient_encoder(item[2]) for item in observation]
        wards = [self.ward_encoder(torch.cat((hidden.mean(0) if len(hidden) else hidden.new_zeros(16), item[3])))
                 for hidden, item in zip(encoded, observation)]
        global_encoding = torch.stack(wards).mean(0) if wards else next(self.parameters()).new_zeros(24)
        logs, entropies, choices = [], [], []
        self.last_code_logits = {}

        def select(logits):
            distribution = Categorical(logits=logits)
            value = (decisions[len(choices)] if decisions is not None else
                     logits.argmax(dim=-1) if greedy else distribution.sample())
            choices.append(value)
            if value.numel():
                logs.append(distribution.log_prob(value).sum())
                entropies.append(distribution.entropy().sum())
            return value

        global_action = select(self.global_actor(global_encoding))
        signal = nn.functional.one_hot(global_action, 3).to(global_encoding)
        actions = {}
        hospital_fraction = (.55, .8, 1.)[int(global_action)]
        urgency = torch.tensor([float(item[2][:, 1].mean()) if len(item[2]) else 0.
                                for item in observation]) + .25
        ward_fractions = (hospital_fraction * len(wards) * urgency / urgency.sum()).clamp(max=1.)
        for item, local, hidden in zip(observation, wards, encoded):
            ward_id, patient_ids, _, _, code_count, ap_count, prior = item
            context = torch.cat((local, signal))
            logits = self.ward_actor(context)
            code_logits = logits[:code_count]
            self.last_code_logits[int(ward_id)] = code_logits.detach().clone()
            if self.prior_mode == "additive" and prior is not None:
                code_logits = code_logits + torch.as_tensor(prior, dtype=code_logits.dtype) * self.prior_scale
            else:
                # The bias depends on (ward, code_count) only.  Adding it here
                # keeps the state-dependent logits in control of the action.
                code_logits = code_logits + self.code_bias(ward_id, code_count, prior)
            code = select(code_logits)
            power = select(logits[MAX_CODES:MAX_CODES + 3])
            active_logits = logits[MAX_CODES + 3:MAX_CODES + 6]
            active_option = select(active_logits[:min(3, ap_count)])
            active_limit = (ap_count, 1, math.ceil(ap_count / 2))[int(active_option)]
            packet_limit = None
            if self.packet_options:
                cap_logits = logits[MAX_CODES + 6:MAX_CODES + 9].clone()
                cap_logits[0] += 1.5
                cap_logits[2] -= 1.5
                packet_limit = self.packet_choices[int(select(cap_logits))]
            patient_choice = (select(self.patient_actor(torch.cat((hidden, context.expand(len(hidden), -1)), dim=1)))
                              if len(hidden) else None)
            weights = ({key: (.35, 1., 2.5)[value] for key, value in zip(patient_ids, patient_choice.tolist())}
                       if patient_choice is not None else {})
            sampling_scale, association_mode = 1., None
            if self.joint_control:
                scale_logits = self.sampling_actor(context) + context.new_tensor((-.5, 1., -1.))
                association_logits = self.association_actor(context) + context.new_tensor((1., 0., -.5))
                sampling_scale = self.sampling_choices[int(select(scale_logits))]
                association_mode = self.association_choices[int(select(association_logits))]
            actions[ward_id] = WardAction(code=int(code), charging_fraction=(.25, .6, 1.)[int(power)],
                                          rate_fraction=float(ward_fractions[len(actions)]),
                                          patient_weights=weights, ap_limit=active_limit,
                                          max_packets=packet_limit,
                                          sampling_scale=float(sampling_scale),
                                          association_mode=association_mode)
        return actions, choices, torch.stack(logs).sum(), torch.stack(entropies).mean(), self.critic(global_encoding).squeeze()

    # ------------------------------------------------------------------ export
    def policy_metadata(self) -> dict:
        return {"policy_class": "GuidedPolicy", "prior_mode": self.prior_mode,
                "prior_bias_nats": self.prior_bias_nats, "packet_options": self.packet_options,
                "joint_control": self.joint_control}


def load_policy(checkpoint_path, *, map_location="cpu"):
    """Load a GuidedPolicy from a package checkpoint."""
    state = torch.load(checkpoint_path, map_location=map_location, weights_only=True)
    config = state.get("config", {})
    model = GuidedPolicy(int(config.get("packet_options", 0)), bool(config.get("joint_control", False)),
                         str(config.get("prior_mode", "additive")),
                         float(config.get("prior_bias_nats", 0.1)))
    model.load_state_dict(state["model"])
    model.eval()
    return model, state
