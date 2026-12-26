"""Hierarchical shared actors and a centralized, pooled value function."""
import math

import torch
from torch import nn
from torch.distributions import Categorical

from .radio import MAX_CODES
from .sim import PRIORITIES, WardAction


def _mlp(inputs, outputs):
    return nn.Sequential(nn.Linear(inputs, 32), nn.Tanh(), nn.Linear(32, outputs))


def encode_patient_features(*, priority_index, aoi_s, deadline_s, max_deadline_s,
                            queue_packets, queue_limit, battery_fraction, rf_w,
                            stored_j, sinr_linear, channel_gain, delivery_loss,
                            goodput_bps, ap_feature, ap_rate_bps):
    """Shared 12-feature transform for Python training and persistent inference.

    Inputs are semantic values, not backend counters. The adapters must map their
    observations to these units (seconds, watts, joules, linear ratios, bit/s).
    MAC retry attempts are not interchangeable with application packet attempts;
    the caller supplies its explicitly documented delivery-loss proxy.
    """
    denominator = max(float(deadline_s), 1e-12)
    return [
        float(priority_index) / 2.,
        min(float(aoi_s) / denominator, 5.) / 5.,
        float(deadline_s) / max(float(max_deadline_s), 1e-12),
        min(max(float(queue_packets), 0.), max(float(queue_limit), 1.)) / max(float(queue_limit), 1.),
        min(max(float(battery_fraction), 0.), 1.),
        math.log1p(max(float(rf_w), 0.) * 1e8) / 10.,
        math.log1p(max(float(stored_j), 0.) * 1e8) / 10.,
        math.log1p(max(float(sinr_linear), 0.)) / 20.,
        math.log1p(max(float(channel_gain), 0.) * 1e12) / 20.,
        min(max(float(delivery_loss), 0.), 1.),
        max(float(goodput_bps), 0.) / max(float(ap_rate_bps), 1.),
        max(float(ap_feature), 0.),
    ]


def observe(simulation, snapshot, geometry=False):
    patients = {}
    for row in snapshot["patients"]:
        patients.setdefault(row["ward"], []).append(row)
    observations = []
    for ward in simulation.topology.wards:
        rows = patients.get(ward.id, [])
        features = [encode_patient_features(
            priority_index=PRIORITIES.index(row["priority"]), aoi_s=row["aoi_s"],
            deadline_s=row["deadline_s"], max_deadline_s=max(simulation.config.deadlines_s),
            queue_packets=row["queue"], queue_limit=simulation.config.queue_limit,
            battery_fraction=row["battery_fraction"], rf_w=row.get("rf_w", 0),
            stored_j=row.get("stored_j", 0), sinr_linear=row.get("sinr", 0),
            channel_gain=row.get("channel_gain", 0),
            delivery_loss=(1 - row["received"] / row["attempted"] if row["attempted"] else 0.),
            goodput_bps=row.get("goodput_bps", 0),
            ap_feature=(row["ap"] or 0) / max(1, len(ward.access_points)),
            ap_rate_bps=simulation.config.ap_rate_bps)
            for row in rows]
        current = snapshot["ward_controls"].get(ward.id, {})
        ward_features = [math.log1p(len(rows)) / 5, math.log1p(len(ward.access_points)) / 5,
                         math.log1p(len(simulation.topology.wards)) / 5,
                         len(snapshot["active_aps"].get(ward.id, ())) / len(ward.access_points),
                         current.get("code", 0) / (MAX_CODES - 1),
                         current.get("charging_w", 0) / simulation.radio_config.max_charging_w]
        prior = None
        if geometry:
            channel = simulation.radios[ward.id]
            if not hasattr(channel, "geometry_prior"):
                import numpy as np
                gains = np.abs(channel.reflected + (channel.blocked_direct if channel.config.direct else 0)) ** 2
                scores = (np.log(np.maximum(gains.max(axis=2), 1e-30)).mean(axis=1)
                          if rows else np.zeros(len(gains)))
                channel.geometry_prior = torch.tensor((scores - scores.max()).clip(-6., 0.), dtype=torch.float32)
            prior = channel.geometry_prior
        observations.append((ward.id, tuple(row["id"] for row in rows),
                             torch.tensor(features, dtype=torch.float32).reshape(-1, 12),
                             torch.tensor(ward_features, dtype=torch.float32),
                             len(simulation.radios[ward.id].codebook), len(ward.access_points), prior))
    return sanitize_observation(observations)


def sanitize_observation(observations):
    """Apply one finite, bounded input contract for training and inference.

    Feature construction is hand-scaled, but simulation edge cases (empty
    queues, disabled radios, zero AP load) can still produce non-finite or
    extreme values. Keep the transform idempotent so trainers, evaluators and
    website inference consume identical tensors.
    """
    fixed = []
    for row in observations:
        features = torch.nan_to_num(row[2], nan=0., posinf=10., neginf=-10.).clamp(-10., 10.)
        ward = torch.nan_to_num(row[3], nan=0., posinf=10., neginf=-10.).clamp(-10., 10.)
        prior = row[6]
        if prior is not None:
            prior = torch.nan_to_num(prior, nan=0., posinf=0., neginf=-6.).clamp(-6., 0.)
        fixed.append((*row[:2], features, ward, *row[4:6], prior))
    return fixed


class HierarchicalPolicy(nn.Module):
    def __init__(self, packet_options=0, joint_control=False):
        super().__init__()
        self.packet_options = int(packet_options)
        self.packet_choices = (1., 2., 4.)
        self.joint_control = bool(joint_control)
        self.sampling_choices = (.75, 1., 1.6)
        self.association_choices = ("balanced", "sinr", "sticky")
        self.patient_encoder = _mlp(12, 16)
        self.ward_encoder = _mlp(22, 24)
        self.global_actor = _mlp(24, 3)
        self.ward_actor = _mlp(27, MAX_CODES + 6 + 3 * (self.packet_options > 0))
        self.patient_actor = _mlp(43, 3)
        self.critic = _mlp(24, 1)
        if self.joint_control:
            # Joint control: the same policy decides how often the sensors
            # sample and how patients attach to the ward access points, in
            # addition to RIS phase, charger duty, airtime and patient weights.
            self.sampling_actor = _mlp(27, 3)
            self.association_actor = _mlp(27, 3)

    def decision(self, observation, decisions=None, greedy=False, compatible=None):
        """Sample a hierarchical action.

        ``compatible`` restricts the sampled action to the subset that the packet
        simulator can execute (RIS phase, charger duty, sampling scale and AP
        association policy).  The remaining heads are pinned to neutral values:
        full ward airtime, unit patient weights, every installed AP and one
        attempt per patient.  This keeps fine-tuning and packet-level evaluation
        on the same action semantics; the default preserves historical training.
        """
        if compatible is None:
            compatible = bool(getattr(self, "compatible_actions", False))
        encoded = [self.patient_encoder(item[2]) for item in observation]
        wards = [self.ward_encoder(torch.cat((hidden.mean(0) if len(hidden) else hidden.new_zeros(16), item[3])))
                 for hidden, item in zip(encoded, observation)]
        global_encoding = torch.stack(wards).mean(0) if wards else next(self.parameters()).new_zeros(24)
        logs, entropies, choices = [], [], []

        def select(logits):
            distribution = Categorical(logits=logits)
            value = (decisions[len(choices)] if decisions is not None else
                     logits.argmax(dim=-1) if greedy else distribution.sample())
            choices.append(value)
            if value.numel():
                logs.append(distribution.log_prob(value).sum())
                entropies.append(distribution.entropy().sum())
            return value

        global_action = (global_encoding.new_full((), 2, dtype=torch.long)
                         if compatible else select(self.global_actor(global_encoding)))
        signal = nn.functional.one_hot(global_action, 3).to(global_encoding)
        actions = {}
        hospital_fraction = 1. if compatible else (.55, .8, 1.)[int(global_action)]
        urgency = torch.tensor([float(item[2][:, 1].mean()) if len(item[2]) else 0.
                                for item in observation]) + .25
        ward_fractions = (torch.ones(len(wards)) if compatible else
                          (hospital_fraction * len(wards) * urgency / urgency.sum()).clamp(max=1.))
        for item, local, hidden in zip(observation, wards, encoded):
            ward_id, patient_ids, _, _, code_count, ap_count, prior = item
            context = torch.cat((local, signal))
            logits = self.ward_actor(context)
            code_logits = logits[:code_count]
            code = select(code_logits if prior is None else code_logits + prior)
            power = select(logits[MAX_CODES:MAX_CODES + 3])
            if compatible:
                # Every installed AP remains selectable and the controller's
                # association mode alone decides the target, as in ns-3.
                active_limit = ap_count
            else:
                active_logits = logits[MAX_CODES + 3:MAX_CODES + 6]
                active_option = select(active_logits[:min(3, ap_count)])
                active_limit = (ap_count, 1, math.ceil(ap_count / 2))[int(active_option)]
            packet_limit = None
            if self.packet_options:
                if compatible:
                    # One generated packet per control tick, the packet-rate
                    # analogue of one ns-3 application sample per interval.
                    packet_limit = self.packet_choices[0]
                else:
                    # Airtime discipline is the decisive control in a co-channel
                    # deployment: one attempt per patient per interval protects SINR
                    # for every ward sharing the band. Logits start biased toward the
                    # single-attempt option; PPO may still choose 2 or 4.
                    cap_logits = logits[MAX_CODES + 6:MAX_CODES + 9].clone()
                    cap_logits[0] += 1.5
                    cap_logits[2] -= 1.5
                    packet_limit = self.packet_choices[int(select(cap_logits))]
            patient_choice = (None if compatible or not len(hidden) else
                              select(self.patient_actor(torch.cat((hidden, context.expand(len(hidden), -1)), dim=1))))
            weights = ({key: (.35, 1., 2.5)[value] for key, value in zip(patient_ids, patient_choice.tolist())}
                       if patient_choice is not None else {})
            sampling_scale, association_mode = 1., None
            if self.joint_control:
                # Start near the measured deployment and let PPO move away only
                # if the reward improves. The bias is part of the logits, not a
                # hard constraint, so the action space stays fully explorable.
                scale_logits = self.sampling_actor(context) + context.new_tensor((-.5, 1., -1.))
                association_logits = self.association_actor(context) + context.new_tensor((1., 0., -.5))
                sampling_scale = self.sampling_choices[int(select(scale_logits))]
                association_mode = self.association_choices[int(select(association_logits))]
            actions[ward_id] = WardAction(code=int(code), charging_fraction=(.25, .6, 1.)[int(power)],
                                          rate_fraction=(1. if compatible else
                                                         float(ward_fractions[len(actions)])),
                                          patient_weights=weights, ap_limit=active_limit,
                                          max_packets=packet_limit,
                                          sampling_scale=float(sampling_scale),
                                          association_mode=association_mode)
        return actions, choices, torch.stack(logs).sum(), torch.stack(entropies).mean(), self.critic(global_encoding).squeeze()


def reward(snapshot, previous, freshness=False, joint=False):
    rows = snapshot["patients"]
    if not rows:
        return 0.
    by_id = {row["id"]: row for row in previous["patients"]}
    total = len(rows)
    weights = [row["priority_weight"] for row in rows]
    age = sum(w * min(5., row["interval_mean_aoi_s"] / row["deadline_s"])
              for w, row in zip(weights, rows)) / sum(weights)
    overdue = sum(row["aoi_s"] > row["deadline_s"] for row in rows) / total
    outage = sum(row["outage"] for row in rows) / total
    misses = sum((row["attempted"] - row["received"])
                 - (by_id.get(row["id"], {}).get("attempted", 0)
                    - by_id.get(row["id"], {}).get("received", 0)) for row in rows)
    power = sum(item["charging_w"] for item in snapshot["ward_controls"].values()) / (
        max(len(snapshot["ward_controls"]), 1) * snapshot["max_charging_w"])
    interference = sum(r["interference_w"] / (1e-12 + r["interference_w"]) for r in rows) / total
    active = sum(map(len, snapshot["active_aps"].values())) / max(1, snapshot["installed_ap_count"])
    handovers = sum(r["handovers"] - by_id.get(r["id"], {}).get("handovers", 0) for r in rows) / total
    drift = sum(r["deadline_drift"] for r in rows) / total
    harvesting = sum(min(1., r["stored_j"] / 1e-4) for r in rows) / total
    fairness = max((min(5., row["aoi_s"] / row["deadline_s"]) for row in rows if row["priority"] == "normal"),
                   default=0.)
    adjustment = 0.
    if joint:
        # Sampling itself is a cost: every extra sample consumes sensing and
        # processing energy and adds airtime. The joint agent only pays it when
        # the freshness term below is worse, so it learns a Pareto point rather
        # than the fastest sampler.
        produced = sum((row["offered"] - by_id.get(row["id"], {}).get("offered", 0)) for row in rows) / total
        adjustment = -.02 * min(1., max(0., produced))
    if freshness:
        progress = sum(r["priority_weight"] * min(1., max(0., (
            by_id.get(r["id"], r)["aoi_s"] + snapshot["time_s"] - previous["time_s"] - r["aoi_s"]
        ) / r["deadline_s"])) for r in rows) / sum(weights)
        depletion = sum(min(1., max(0., -r["battery_net_j"]) / .001) for r in rows) / total
        adjustment += .25 * progress - .03 * depletion
    return (adjustment -age - .25 * overdue - .2 * outage - .05 * min(1., misses / total)
            - .02 * power - .05 * fairness - .02 * interference - .01 * active
            - .03 * handovers - .03 * drift + .02 * harvesting)
