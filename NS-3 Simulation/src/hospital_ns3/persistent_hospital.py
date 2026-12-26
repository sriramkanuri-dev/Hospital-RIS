"""Hospital-wide persistent ns-3 controller-in-the-loop runner.

All reused-channel groups run as concurrent, long-lived ns-3 processes that stop
at the same simulated controller ticks (a barrier). Wi-Fi MAC queues, backoff
state and associations are never rebuilt during a run. At every tick the
controller sees the whole hospital at one instant and the runner:

* advances a per-patient battery ledger with the same cost terms and order as
  ``wardrl.hospital.sim`` (sleep floor, sampling, per-attempt radio energy scaled
  by the transmit power ns-3 actually used, retransmission overhead, RF harvest
  through the calibrated rectenna, leakage, capacity clipping);
* gates a sensor off for the next tick when its battery could not pay that tick's
  worst-case cost above the cold-start threshold (energy causality);
* applies per-sensor transmit power control (TPC) with the simulator rule
  ``scale = clip(target_sinr / sinr_nominal, 0.05, 1)``, where ``sinr_nominal`` is
  the patient's measured ns-3 data-frame SINR at its associated AP divided by the
  power scale that was in use;
* runs the fixed, heuristic or MAHDRL controller.

Evidence boundary: packet, MAC, association and SINR values come from ns-3; RF
harvest, rectenna and battery values are the Python model; nothing is hardware.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
PROJECT = ROOT.parent
sys.path.insert(0, str(PROJECT))
from wardrl.hospital.settings import HospitalSettings  # noqa: E402
from hospital_ns3.redundant_uplink import repair_cooldown_s  # noqa: E402
from wardrl.hospital.sim import PRIORITIES  # noqa: E402
from wardrl.hospital.radio import WardRadio  # noqa: E402
from wardrl.hospital.radio import receiver_aware_power_scale  # noqa: E402
from wardrl.channel import noise_power_w  # noqa: E402
from wardrl.hospital.learning import reward as shared_training_reward  # noqa: E402
from .ns3_adapter import run_channel_plan  # noqa: E402
from .runner import atomic_json  # noqa: E402
from .deadline_metrics import analyze_packet_events  # noqa: E402

WEIGHTS = {'normal': 1., 'moderate': 5., 'critical': 10.}
COUNTERS = ('generated', 'received', 'aoi_integral_s2', 'delay_sum_s', 'data_mpdu_tx', 'data_mpdu_retries',
            'other_frames_tx', 'tx_power_ratio_sum', 'sinr_samples', 'sinr_sum_linear', 'rx_signal_dbm_sum', 'mac_failed',
            'mac_final_failed', 'queue_expired', 'queue_dropped', 'duplicate_packets_suppressed',
            'redundant_copies_submitted', 'failover_packets_submitted', 'failover_switches')


def nominal_dbm(settings):
    return 10 * math.log10(settings.radio.sensor_power_w / 1e-3)


def policy_observed_ris_code(requested_codes, applied_codes, ward_id):
    """The observation describes physical state, including deferred RIS commands."""
    return int(applied_codes.get(ward_id, requested_codes[ward_id]))


def policy_ap_feature(ap_id, ap_ids):
    """Encode AP identity like the training observation (ID, not list index)."""
    return float(ap_id or 0) / max(1, len(ap_ids)) if ap_id in ap_ids else 0.


def policy_delivery_loss_feature(cumulative_station_row):
    """Cumulative delivery-loss feature from episode counters.

    A window-local ratio produced one-epoch spikes when a packet crossed a
    controller boundary. Keep the feature on the same run-history basis used
    during training. MAC retries remain visible in this ns-3 attempt counter,
    so it is a radio-level proxy rather than an identical physical-layer event.
    """
    attempts = max(0., float(cumulative_station_row.get('data_mpdu_tx', 0.)))
    received = max(0., float(cumulative_station_row.get('received', 0.)))
    if attempts <= 0.:
        return 0.
    return 1. - min(received, attempts) / attempts


def policy_queue_feature(station_row):
    """Prefer the server-unacknowledged application queue over MAC backlog.

    Training observes ``len(patient.queue)``. Persistent ns-3 now exports an
    application pending count with the same meaning; MAC queue occupancy remains
    separately available for PHY/MAC diagnostics and is a fallback for old builds.
    """
    return max(0., float(station_row.get('application_pending_packets',
                                        station_row.get('mac_queue_packets', 0.))))


def should_request_ap(old_ap, target_ap):
    """Request the target if association is absent or differs from the target."""
    return old_ap is None or old_ap != target_ap


def ns3_reward_snapshot(settings, sim, rows, deltas, energy_rows, ap_available, duty,
                        enabled, debt, now_s, dt, applied_codes=None):
    """Map persistent ns-3 observations to the shared training reward schema.

    Application deliveries and unique first MAC transmissions define the packet
    miss term; retries remain a separate ns-3 diagnostic and energy cost. AoI is
    integrated from server-side generation/receive events. The interference term
    is inferred from decoded data-frame signal/SINR and thermal noise, so its
    estimate is PHY-specific (unlike the deterministic reward function itself).
    """
    noise = noise_power_w(settings.radio.bandwidth_hz, 7.)
    ward_of = {bed.id: ward.id for ward in sim.topology.wards for bed in ward.beds}
    patients = []
    debt_next = dict(debt)
    for pid, row in rows.items():
        priority = int(sim.patients[pid].priority)
        age = max(0., float(row.get('age_s', 0.)))
        deadline = float(settings.network.deadlines_s[priority])
        violation = age > deadline
        prior_debt = float(debt.get(pid, 0.))
        drift = prior_debt * (int(violation) - settings.network.lyapunov_violation_target) / 10.
        debt_next[pid] = min(10., max(0., prior_debt + int(violation)
                                     - settings.network.lyapunov_violation_target))
        delta = deltas.get(pid, {})
        samples = int(delta.get('sinr_samples', 0))
        interference = 0.
        if samples:
            signal_dbm = float(delta.get('rx_signal_dbm_sum', 0.)) / samples
            signal_w = 10 ** ((signal_dbm - 30.) / 10.)
            sinr = max(1e-30, float(delta.get('sinr_sum_linear', 0.)) / samples)
            interference = max(0., signal_w / sinr - noise)
        tx = max(0., float(row.get('data_mpdu_tx', 0.)))
        retries = max(0., float(row.get('data_mpdu_retries', 0.)))
        energy = energy_rows.get(pid, {})
        patients.append({
            'id': pid, 'ward': ward_of[pid],
            'priority': ('normal', 'moderate', 'critical')[priority],
            'priority_weight': WEIGHTS[('normal', 'moderate', 'critical')[priority]],
            'aoi_s': age,
            'interval_mean_aoi_s': float(delta.get('aoi_integral_s2', 0.)) / max(dt, 1e-12),
            'deadline_s': deadline,
            'outage': not bool(enabled.get(pid, True)),
            'attempted': max(0., tx - retries),
            'received': float(row.get('received', 0.)),
            'offered': float(row.get('generated', 0.)),
            'handovers': float(row.get('handover_confirmations', 0.)),
            'deadline_drift': drift,
            'stored_j': float(energy.get('energy_stored_j', 0.)),
            'battery_net_j': float(energy.get('battery_after_j', 0.))
                - float(energy.get('battery_before_j', 0.)),
            'queue': float(row.get('application_pending_packets', 0.)),
            'interference_w': interference,
        })
    ward_controls = {ward.id: {'code': int((applied_codes or {}).get(ward.id, sim.ward_controls.get(ward.id, {}).get('code', 0))),
                               'charging_w': settings.radio.max_charging_w * float(duty[ward.id])}
                     for ward in sim.topology.wards}
    active = {ward.id: [ap for ap in ward.access_points if ap_available.get((ward.id, ap), True)]
              for ward in sim.topology.wards}
    return ({'time_s': float(now_s), 'patients': patients, 'ward_controls': ward_controls,
             'active_aps': active,
             'installed_ap_count': sum(len(w.access_points) for w in sim.topology.wards),
             'max_charging_w': settings.radio.max_charging_w}, debt_next)


def persistent_packet_caps(choices, wards, *, control_interval_s, python_step_s):
    """Map WardAction.max_packets to ns-3 per-controller-interval patient caps.

    Python (wardrl.hospital.sim) limits a patient to ``max(0.05, max_packets)``
    packets per step of ``network.interval_s``. ns-3 admits packets per
    controller interval, so the cap is rescaled and rounded up (never
    under-admitting), with a floor of one packet per interval. Wards without a
    cap are omitted, which ns-3 treats as uncapped.
    """
    if not control_interval_s > 0 or not python_step_s > 0:
        raise ValueError('control_interval_s and python_step_s must be positive')
    caps = {}
    for ward in wards:
        action = choices.get(ward.id)
        max_packets = getattr(action, 'max_packets', None) if action is not None else None
        if max_packets is None:
            continue
        cap = max(1, math.ceil(max(.05, float(max_packets)) * control_interval_s / python_step_s - 1e-9))
        for bed in ward.beds:
            caps[int(bed.id)] = int(cap)
    return caps


def persistent_rate_allocation_caps(choices, wards, ap_of, *, network, control_interval_s,
                                    python_step_s, communication_fraction=1., return_rates=False,
                                    queued_patients=None, patient_scores=None):
    """Map rate_fraction, patient_weights and max_packets to ns-3 admission caps.

    Uses the Python simulator's own allocator (``HospitalSimulation._allocate``)
    with the same budgets: each AP's ``ap_rate_bps`` is shared first among its
    associated patients, then the ward budget ``ward_rate_bps * rate_fraction``.
    Historical admission mode uses clipped patient weights as scores.
    Queued service accepts the complete Python score (including class/age,
    learned weight, service fairness and violation debt) in patient_scores.
    MAC contention does not replace this application scheduling score.
    The allocated rate becomes a packet budget per controller interval, rounded
    up, at least one packet (ns-3 treats 0 as uncapped; the floor prevents
    starvation). This is application admission shaping, not MAC airtime control.
    ``return_rates=True`` instead returns exact bit/s, including zero, for the
    opt-in queued service protocol. ``queued_patients`` excludes idle demand in
    that mode; it does not change historical admission-cap calculations.
    """
    from wardrl.hospital.sim import HospitalSimulation
    if not control_interval_s > 0 or not python_step_s > 0:
        raise ValueError('control_interval_s and python_step_s must be positive')
    if patient_scores is not None and not return_rates:
        raise ValueError('patient_scores is only supported for queued service')
    caps = {}
    for ward in wards:
        action = choices.get(ward.id)
        if action is None:
            continue
        pids = [int(bed.id) for bed in ward.beds]
        rate_caps = np.full(len(pids), float(network.max_patient_rate_bps))
        max_packets = getattr(action, 'max_packets', None)
        if max_packets is not None and math.isfinite(max_packets):
            rate_caps = np.minimum(rate_caps, max(.05, float(max_packets)) * network.packet_bits / python_step_s)
        weights = getattr(action, 'patient_weights', None) or {}
        scores = np.array([float(np.clip(weights.get(pid, 1.), .1, 10.))
                           if math.isfinite(weights.get(pid, 1.)) else 1. for pid in pids])
        if patient_scores is not None:
            scores = np.array([float(patient_scores[pid]) for pid in pids])
            if not np.all(np.isfinite(scores)) or np.any(scores <= 0):
                raise ValueError('queued service requires finite positive patient scores')
        fraction = getattr(action, 'rate_fraction', 1.)
        portion = float(np.clip(fraction, 0., 1.)) if math.isfinite(fraction) else 0.
        budget = network.ward_rate_bps * portion * communication_fraction
        aps = [ap_of.get(pid) for pid in pids]
        if return_rates:
            # Queued service reserves capacity only for associated demand.
            # Legacy admission shaping remains unchanged for reproduction.
            rate_caps = np.where([ap is not None and (queued_patients is None or pid in queued_patients)
                                  for pid, ap in zip(pids, aps)], rate_caps, 0.)
        for ap in sorted({ap for ap in aps if ap is not None}):
            mask = np.array([value == ap for value in aps], dtype=bool)
            rate_caps[mask] = HospitalSimulation._allocate(
                scores[mask], rate_caps[mask], network.ap_rate_bps * communication_fraction,
                network.min_patient_rate_bps)
        rates = HospitalSimulation._allocate(scores, rate_caps, budget, network.min_patient_rate_bps)
        for pid, rate in zip(pids, rates):
            caps[pid] = (float(rate) if return_rates else
                         max(1, math.ceil(float(rate) * control_interval_s / network.packet_bits - 1e-9)))
    return caps


def persistent_service_scores(sim, rows, sinr_of, choices, now_s, debt=None):
    """Use training's aoi score on supplied application state, without mutating it.

    ns-3 supplies its measured SINR and exact last application service timestamp.
    Thus the score formula is shared, while PHY state and controller sampling
    cadence remain backend-specific. A snapshot does not predict future events.
    """
    import copy
    debt = debt or {}
    scores = {}
    for ward in sim.topology.wards:
        weights = (getattr(choices.get(ward.id), 'patient_weights', None) or {})
        for bed in ward.beds:
            pid = bed.id
            row = rows.get(pid, {})
            patient = copy.copy(sim.patients[pid])
            patient.latest_generation_s = now_s - max(0., float(row.get('age_s', 0.)))
            patient.queue = range(int(policy_queue_feature(row)))
            patient.last_service_s = float(row.get('last_application_send_s', 1.))
            weight = float(weights.get(pid, 1.))
            weight = float(np.clip(weight, .1, 10.)) if math.isfinite(weight) else 1.
            base = sim._score('aoi', patient, max(0., float(sinr_of.get(pid, 0.))), 0., now_s)
            fairness = (now_s - patient.last_service_s) / max(sim.config.deadlines_s)
            scores[pid] = base * weight + fairness + float(debt.get(pid, 0.)) / 10.
    return scores


def persistent_active_aps(sim, ward, action):
    """Active AP set for a ward using the Python simulator's own rule (``_controls``):
    ICU primaries 1-2 with AP 3 as redundant standby, then ``ap_limit`` keeps the
    APs with the highest priority-weighted RIS coverage."""
    from wardrl.hospital.sim import WardAction
    control = WardAction(code=getattr(action, 'code', None), active_aps=getattr(action, 'active_aps', None),
                         ap_limit=getattr(action, 'ap_limit', None))
    return tuple(int(ap) for ap in sim._controls(ward, control)[1])


def selected_ris_code(policy, learned_code, radio, propagation):
    """Return learned phase or an explicitly labelled geometry-minimax ablation."""
    if policy == 'controller':
        return int(learned_code)
    if policy in {'geometry-minimax', 'geometry-live-minimax'}:
        return int(radio.coverage_code(propagation, objective='minimax'))
    if policy == 'fixed-code':
        # Controlled ablation: the caller substitutes the requested code afterwards.
        return int(learned_code)
    raise ValueError(f'unknown RIS policy {policy!r}')


def live_minimax_ris_code(gains, active_aps, fallback_code, allowed=None, *,
                          current_code=None, current_ap_mask=None, min_gain=None,
                          min_margin_db=0.0, excluded_codes=()):
    """Protect the weakest patient using currently observed large-scale CSI.

    gains is codes x patients x APs. A single passive phase is selected per
    ward; disabled APs cannot contribute. This is an explicit model-based hybrid,
    not a modification to any learned weights or a prediction of future fades.

    Optional association-aware stability parameters (all default off so
    historical callers are unchanged):
      - ``current_code``: currently applied ward RIS code.
      - ``current_ap_mask``: (patients x APs) bool mask of each patient's
        current active AP association.
      - ``min_gain``: minimum uplink-feasible linear channel gain threshold.
      - ``min_margin_db``: hysteresis margin (dB) required to switch away from
        ``current_code`` when ``current_code`` keeps every patient feasible.
    """
    active = np.asarray(active_aps, dtype=bool)
    if not active.any() or gains.shape[1] == 0:
        return int(fallback_code)
    gains = np.asarray(gains)
    if allowed is not None:
        # Association-aware option (Task 9): a patient that the association rule
        # will keep on its current AP (beds x APs mask) is scored on that AP only.
        gains_scored = np.where(np.asarray(allowed, dtype=bool)[None], gains, 0.)
    else:
        gains_scored = gains
    best_ap = gains_scored[:, :, active].max(axis=2)
    worst = best_ap.min(axis=1)
    excluded = {int(code) for code in excluded_codes if 0 <= int(code) < len(worst)}
    if len(excluded) < len(worst):
        worst[list(excluded)] = -np.inf
    best_code = int(np.argmax(worst))
    if current_code is not None and 0 <= int(current_code) < gains.shape[0] and int(current_code) not in excluded:
        cur = int(current_code)
        if cur != best_code:
            # Count how many currently-associated stations stay feasible on their
            # CURRENT AP (no forced handover) under each code.
            if min_gain is not None and min_gain > 0:
                best_all_ok = bool((gains[best_code][:, active].max(axis=1) >= min_gain).all())
                cur_all_ok = bool((gains[cur][:, active].max(axis=1) >= min_gain).all())
                if cur_all_ok and not best_all_ok:
                    return cur
                if best_all_ok and not cur_all_ok:
                    return best_code
                if current_ap_mask is not None and cur_all_ok:
                    mask = np.asarray(current_ap_mask, dtype=bool) & active[None]
                    has_cur = mask.any(axis=1)
                    if has_cur.any():
                        cur_stay = int((gains[cur][has_cur][mask[has_cur]] >= min_gain).sum())
                        best_stay = int((gains[best_code][has_cur][mask[has_cur]] >= min_gain).sum())
                        if cur_stay > best_stay:
                            return cur
            if min_margin_db > 0 and worst[cur] > 0:
                gain_db = 10.0 * np.log10(max(float(worst[best_code]), 1e-30) / max(float(worst[cur]), 1e-30))
                if gain_db <= min_margin_db:
                    return cur
    return best_code


def stay_maximizing_ris_code(feasible, active_aps, current_ap_mask, worst_gain, applied_code):
    """Issue 09 opt-in (``--issue09-icu-stay-phase on``): among the shared phases that keep every patient
    predicted-feasible on some active AP, pick the one under which the most patients stay feasible on their
    CURRENT AP (fewest forced handovers). Ties keep the applied phase, then maximise the worst-patient gain.
    Returns ``None`` when no phase keeps every patient feasible (the caller keeps its own choice).
    """
    feasible = np.asarray(feasible, dtype=bool)
    active = np.asarray(active_aps, dtype=bool)
    mask = np.asarray(current_ap_mask, dtype=bool) & active[None]
    candidates = [c for c in range(feasible.shape[0]) if feasible[c][:, active].any(axis=1).all()]
    if not candidates:
        return None
    stays = {c: int((feasible[c] & mask).any(axis=1).sum()) for c in candidates}
    best = max(stays.values())
    top = [c for c in candidates if stays[c] == best]
    if applied_code is not None and int(applied_code) in top:
        return int(applied_code)
    return int(max(top, key=lambda c: float(worst_gain[c])))


def guarded_learned_ris_code(requested, feasible, active_aps, safe_code, stalled):
    """Opt-in feasibility guard for a learned shared-RIS phase (``--learned-ris-guard on``).

    ``feasible`` is codes x patients x APs (predicted uplink at nominal power reaches the receiver floor plus
    margin). A requested phase is applied only if every patient of the ward keeps at least one feasible active
    AP under it; otherwise the ward's safe live-minimax phase is used. Recovery comes first: when any patient
    has stalled (no decode) the safe phase is applied immediately. Returns ``(code, decision)``.
    """
    active = np.asarray(active_aps, dtype=bool)
    if np.asarray(stalled, dtype=bool).any():
        return int(safe_code), 'recovery'
    requested = int(requested)
    feasible = np.asarray(feasible, dtype=bool)
    if not active.any() or not 0 <= requested < feasible.shape[0]:
        return int(safe_code), 'rejected'
    if feasible[requested][:, active].any(axis=1).all():
        return requested, 'accepted'
    return int(safe_code), 'rejected'


def icu_ris_hold_due(ages_s, since_decode_s, sampling_s, dt, applied_gains, active_aps,
                     min_gain=None, healthy_age_s=0.2):
    """Issue 09 opt-in: keep the applied ICU shared RIS phase.

    True only when every station decoded within one sampling period plus one
    tick, has server AoI below ``healthy_age_s``, and (when ``min_gain`` is
    given) keeps at least one active AP predicted-feasible under the applied
    phase. Any measured stall or predicted infeasibility releases the hold.
    """
    if not len(ages_s):
        return False
    for age, since, period in zip(ages_s, since_decode_s, sampling_s):
        if age >= healthy_age_s or since > period + dt:
            return False
    if min_gain is not None and min_gain > 0:
        active = np.asarray(active_aps, dtype=bool)
        if not active.any():
            return False
        if not bool((np.asarray(applied_gains)[:, active].max(axis=1) >= min_gain).all()):
            return False
    return True


def patient_sampling_interval(network, priority_index, ward_scale, profile, fixed_interval,
                              age_s=None, queue_packets=0):
    """Resolve a per-patient generation period without conflating tick and traffic rate.

    ``fixed`` preserves historical ns-3 experiments. ``priority-config`` and
    ``priority-adaptive`` use this configured periodic floor; adaptive mode's
    AoI trigger and backpressure are scheduled as packet-time events in C++.
    """
    if profile == 'fixed':
        return float(np.clip(fixed_interval * ward_scale, .05, fixed_interval * 1.6))
    if profile not in {'priority-config', 'priority-adaptive'}:
        raise ValueError(f'unknown sampling profile {profile!r}')
    return float(patient_sampling_controls(network, priority_index, ward_scale)['interval_s'])


def patient_sampling_controls(network, priority_index, ward_scale):
    """Return the selected workload's periodic floor, age trigger, and cooldown.

    Delegates to the shared Python-training formula so the trainer and the
    persistent packet evaluator cannot drift apart.
    """
    from wardrl.hospital.sim import sampling_controls
    return sampling_controls(network, priority_index, ward_scale)


def icu_rf_recovery_due(row, delta, enabled, age_s, mac_fail_threshold=8, age_threshold_s=0.20):
    """Trigger proactive ICU shared-RIS recovery before the 500 ms AoI limit.

    Fires only for an enabled, AP-associated station that has zero server
    deliveries, zero decoded uplink frames, and a sharp MAC-failure burst
    in the current control interval.
    """
    return (enabled and row.get('ap_id') is not None
            and row.get('ap_has_station') == 1
            and delta.get('received', 0) == 0
            and float(row.get('sinr_samples_delta', 0)) == 0.0
            and float(delta.get('mac_failed', 0)) >= mac_fail_threshold
            and float(age_s) >= age_threshold_s)


def association_inconsistent(row, delta, enabled):
    """Direct AP/STA disagreement with undelivered traffic, not a silence timeout.

    A lost association-response ACK can leave the STA associated after the AP
    discarded its AID. Adaptive backpressure then retries an existing sample
    without generating a new one. Do not require a new-generation delta here.
    Exclude the intentional AP release phase of a requested handover.
    """
    pending = (row.get('application_pending_packets', 0) > 0
               or row.get('generated', 0) > row.get('received', 0))
    return (enabled and row.get('ap_id') is not None
            and row.get('ap_has_station') == 0 and not row.get('roam_pending', False)
            and pending and delta.get('received', 0) == 0)


def silent_watchdog_due(row, delta, enabled, threshold, now_s, last_action_s, cooldown_s):
    """Recover only a live association with no decoded uplink data.

    Server non-delivery alone is not evidence of RF association failure: the
    station may be resolving ARP or frames may already decode at the AP. The
    former implementation repeatedly disassociated such stations and flushed
    their stable same-subnet ARP entry, preventing IP delivery.
    """
    # A second, directly observed failure mode: the station believes it is associated
    # but the AP's association table does not contain it (lost association handshake
    # under fading). Its data frames then decode at the AP PHY (sinr_samples > 0) and
    # are discarded by the AP MAC, so the SINR-based test alone never fires.
    unknown_to_ap = row.get('ap_has_station') == 0
    return (threshold > 0 and enabled and row.get('ap_id') is not None
            and delta.get('generated', 0) > 0 and delta.get('received', 0) == 0
            and (delta.get('sinr_samples', 0) == 0 or unknown_to_ap)
            and now_s - last_action_s >= cooldown_s)


class Ledger:
    """Per-patient battery ledger mirroring ``wardrl.hospital.sim`` (one patient, one tick)."""

    def __init__(self, settings, sim, initial_j=None):
        self.net, self.radio_cfg, self.sim = settings.network, settings.radio, sim
        cap = self.net.battery_capacity_j
        start = self.net.initial_battery_j if initial_j is None else initial_j
        self.battery = {pid: min(cap, float(start)) for pid in sim.patients}
        self.ward_of = {bed.id: ward for ward in sim.topology.wards for bed in ward.beds}
        self.index_of = {bed.id: i for ward in sim.topology.wards for i, bed in enumerate(ward.beds)}
        self.totals = dict.fromkeys(('spent_j', 'stored_j', 'leakage_j', 'overflow_j', 'unserved_j',
                                     'radio_data_j', 'radio_overhead_j', 'sampling_j', 'floor_j'), 0.)
        self.patient_totals = {pid: dict.fromkeys(self.totals, 0.) for pid in sim.patients}
        self.initial_total = sum(self.battery.values())
        self.first_below_cold = {}
        self.min_battery = dict(self.battery)
        net = self.net
        self.sampling_energy = net.sample_j + net.processing_j + (
            net.active_w * net.sample_active_s if net.duty_cycling else 0.)
        self.active_extra = net.active_w * net.tx_active_extra_s if net.duty_cycling else 0.
        self.floor_w = net.sleep_w if net.duty_cycling else net.idle_w

    def per_packet_nominal_j(self):
        net = self.net
        return self.sampling_energy + net.transmit_j + net.reception_j + self.active_extra

    def rf_w(self, pid, code, duty):
        ward = self.ward_of[pid]; radio = self.sim.radios[ward.id]
        if duty <= 0 or code >= radio.energy_gain.shape[0]:
            return 0.
        return (self.radio_cfg.max_charging_w * 10 ** (self.radio_cfg.charger_gain_db / 10)
                * float(radio.energy_gain[code, self.index_of[pid]]))

    def step(self, pid, dt, delta, code, duty, now_s):
        """Advance one patient by one tick. ``delta`` holds this tick's ns-3 counter increments."""
        net = self.net
        avg_ratio = delta['tx_power_ratio_sum'] / delta['data_mpdu_tx'] if delta['data_mpdu_tx'] else 0.
        radio_data = (net.transmit_j * delta['tx_power_ratio_sum']
                      + (net.reception_j + self.active_extra) * delta['data_mpdu_tx']
                      + net.retransmission_j * delta['data_mpdu_retries'])
        # Management/control frames (association, block-ack set-up, ARP is data) are
        # real radio activity the Python simulator does not model. They are charged
        # conservatively at the data per-attempt cost and reported separately.
        radio_overhead = delta['other_frames_tx'] * (net.transmit_j * (avg_ratio or 1.) + net.reception_j)
        sampling = delta['generated'] * self.sampling_energy
        floor = self.floor_w * dt
        spend = floor + sampling + radio_data + radio_overhead
        rf_w = self.rf_w(pid, code, duty)
        dc_w = float(self.sim.rectenna.dc_power_w(rf_w)) if rf_w > 0 else 0.
        stored = dc_w * dt * duty * net.pmu_efficiency * net.charge_efficiency
        start = self.battery[pid]
        battery_spend = min(start, spend)
        balance = start + stored - battery_spend
        leakage = min(balance, net.leakage_w * dt)
        overflow = max(0., balance - leakage - net.battery_capacity_j)
        after = balance - leakage - overflow
        self.battery[pid] = after
        self.min_battery[pid] = min(self.min_battery[pid], after)
        if after < net.cold_start_j and pid not in self.first_below_cold:
            self.first_below_cold[pid] = now_s
        t = self.totals
        t['spent_j'] += battery_spend; t['stored_j'] += stored; t['leakage_j'] += leakage
        t['overflow_j'] += overflow; t['unserved_j'] += spend - battery_spend
        t['radio_data_j'] += radio_data; t['radio_overhead_j'] += radio_overhead
        t['sampling_j'] += sampling; t['floor_j'] += floor
        pt = self.patient_totals[pid]
        pt['spent_j'] += battery_spend; pt['stored_j'] += stored
        pt['leakage_j'] += leakage; pt['overflow_j'] += overflow
        pt['unserved_j'] += spend - battery_spend; pt['radio_data_j'] += radio_data
        pt['radio_overhead_j'] += radio_overhead; pt['sampling_j'] += sampling
        pt['floor_j'] += floor
        return {'patient_id': pid, 'battery_before_j': start, 'battery_after_j': after, 'energy_spent_j': spend,
                'energy_stored_j': stored, 'rf_received_w': rf_w, 'dc_power_w': dc_w,
                'radio_data_j': radio_data, 'radio_overhead_j': radio_overhead}

    def residual_j(self):
        t = self.totals
        return (sum(self.battery.values()) - self.initial_total
                - (t['stored_j'] - t['spent_j'] - t['leakage_j'] - t['overflow_j']))


class HospitalController:
    def __init__(self, args, settings, sim, model=None):
        self.args, self.settings, self.sim, self.model = args, settings, sim, model
        self.sampling_profile = getattr(args, 'sampling_profile', 'fixed')
        self.net = settings.network
        self.base_interval = args.interval
        self.codes = {w.id: WardRadio(w, settings.radio).coverage_code(args.propagation, objective='minimax')
                      for w in sim.topology.wards}
        self.force_codes()
        # Initial phase is the geometry plan passed to ns-3; later endpoint
        # observations update this independently of requested commands.
        self.applied_codes = dict(self.codes)
        self.intervals = {w.id: args.interval for w in sim.topology.wards}
        self.sampling_scales = {w.id: 1. for w in sim.topology.wards}
        self.patient_sampling_intervals = {pid: patient_sampling_interval(
            self.net, sim.patients[pid].priority, 1., self.sampling_profile, args.interval)
            for pid in sim.patients}
        self.duty = {w.id: (0. if args.charger == 'off' else .6) for w in sim.topology.wards}
        self.nominal = nominal_dbm(settings)
        self.power = {pid: self.nominal for pid in sim.patients}
        self.ledger = Ledger(settings, sim, args.initial_battery_j)
        self.ward_of = self.ledger.ward_of
        self.enabled = {pid: self.ledger.battery[pid] >= self.net.cold_start_j
                        + self.worst_case_tick_j(pid, 1. + args.control_interval) for pid in sim.patients}
        self.rssi_nominal = {}
        self.silent_ticks = {pid: 0 for pid in sim.patients}
        self.link_failure_ticks = {pid: 0 for pid in sim.patients}
        self.last_icu_escape = {}
        self.last_decode_time = {pid: -float('inf') for pid in sim.patients}
        self.channel_groups = max(1, int(getattr(args, 'channels', 1)))
        self.icu_channel_groups = {(ward.id - 1) % self.channel_groups for ward in sim.topology.wards
                                   if ward.config.kind == 'icu'}
        self.inconsistent_ticks = {pid: 0 for pid in sim.patients}
        self.rf_recovery_until = {}
        self.rf_recovery_code = {}
        self.association_repairs = 0
        self.repair_failures = {pid: 0 for pid in sim.patients}   # Task 10: repairs that left the AP/STA state broken
        self.last_reassociate_time = {pid: -float('inf') for pid in sim.patients}
        self.reassociate = set()
        self.association_targets = {}
        self.packet_caps = {}
        # APs switched off by the learned AP-activation action (not faults).
        self.ap_limited = set()
        self.ap_activation_overrides = 0
        self.ap_available = { (w.id, ap_id): True for w in sim.topology.wards
                              for ap_id in w.access_points }
        self.previous_ap = {pid: None for pid in sim.patients}
        self.last_ap_change = {pid: 0. for pid in sim.patients}
        self.watchdog_actions = 0
        self.previous = {}
        self.reward_previous = None
        self.reward_debt = {pid: 0. for pid in sim.patients}
        self.shared_reward = 0.
        self.last_time = 1.
        self.cumulative = {}
        self.tick_rows = 0
        self.last_energy_rows = {}
        self.objective = 'minimax'
        # Shared dynamic scenario (wardrl.hospital.dynamics), None for static configurations.
        self.dynamics = getattr(sim, 'dynamics', None)
        self.base_priority = {pid: int(p.priority) for pid, p in sim.patients.items()}
        self.ap_changes = {'startup': 0, 'forced': 0, 'discretionary': 0}
        # Task 9 diagnostics (observation only unless the opt-in guards are on).
        self.association_diagnostics = {'residence_holds_on_infeasible_ap': 0,
                                        'residence_guard_overrides': 0,
                                        'ris_association_aware_changes': 0}
        self.ap_change_log = []

    def uplink_feasible(self, gains):
        """Boolean (beds x APs): predicted uplink RSSI at nominal power reaches the
        receiver floor plus margin, i.e. the AP can decode the station's frames."""
        floor = self.args.rssi_floor_dbm + self.args.rssi_margin_db
        return self.nominal + 10. * np.log10(np.maximum(gains, 1e-30)) >= floor

    def failure_aware_code(self, ward):
        """RIS code maximising the worst patient's best *available* AP gain (CSI included)."""
        radio = self.sim.radios[ward.id]
        available = [i for i, ap in enumerate(radio.ap_ids) if self.ap_available.get((ward.id, ap), True)]
        if not available:
            return self.codes[ward.id]
        scores = [float(np.min(np.max(self.csi_gains(ward, code)[:, available], axis=1)))
                  for code in range(len(radio.codebook))]
        return int(np.argmax(scores))

    def apply_ap_activation(self, ward, action):
        """Learned AP activation for one ward (``--mahdrl-ap-activation on``).

        The active set is the Python ``_controls`` rule. Safety guard (not in
        Python): an AP the action would switch off stays on when a patient has no
        active AP with a feasible predicted uplink but this AP is feasible; each
        such override is counted. Newly deactivated APs are excluded from
        association at once; re-activated APs become eligible when ns-3 reports
        them enabled.
        """
        wid = ward.id
        radio = self.sim.radios[wid]
        active = set(persistent_active_aps(self.sim, ward, action))
        candidates = [ap for ap in radio.ap_ids
                      if self.ap_available.get((wid, ap), True) or (wid, ap) in self.ap_limited]
        feasible = self.uplink_feasible(self.csi_gains(ward, self.codes[wid]))
        gains = self.csi_gains(ward, self.codes[wid])
        for local in range(len(ward.beds)):
            if any(feasible[local, radio.ap_ids.index(ap)] for ap in active):
                continue
            options = [ap for ap in candidates if ap not in active and feasible[local, radio.ap_ids.index(ap)]]
            if options:
                active.add(max(options, key=lambda ap: gains[local, radio.ap_ids.index(ap)]))
                self.ap_activation_overrides += 1
        limited = {(wid, ap) for ap in radio.ap_ids if ap not in active}
        for key in limited:
            self.ap_available[key] = False
        self.ap_limited = {key for key in self.ap_limited if key[0] != wid} | limited

    def csi_gains(self, ward, code):
        """Channel power gains (beds x APs) the controllers may use for this code.

        Static configurations: the geometry/RIS model only (historical behaviour).
        Dynamic scenario: the same model times the scenario's current large-scale
        shadowing, i.e. identical channel-state information for every controller.
        """
        radio = self.sim.radios[ward.id]
        gains = np.abs(radio.communication(code)) ** 2
        if self.dynamics is not None:
            gains = gains * self.dynamics.ward_shadow_linear(ward.id, [bed.id for bed in ward.beds], radio.ap_ids)
        return gains

    # ----- helpers -----
    def force_codes(self):
        """Apply ``--ris-policy fixed-code``: every ward uses ``--ris-code`` (controlled ablation)."""
        if getattr(self.args, 'ris_policy', 'controller') != 'fixed-code':
            return
        code = int(self.args.ris_code)
        for ward in self.sim.topology.wards:
            if not 0 <= code < len(self.sim.radios[ward.id].codebook):
                raise ValueError(f'--ris-code {code} outside the ward {ward.id} codebook')
            self.codes[ward.id] = code

    def merge(self, states):
        rows = {}
        for state in states.values():
            for item in state['per_patient']:
                rows[int(item['patient_id'])] = item
        return rows

    def deltas(self, rows):
        out = {}
        for pid, item in rows.items():
            prev = self.previous.get(pid, {})
            out[pid] = {k: float(item.get(k, 0.)) - float(prev.get(k, 0.)) for k in COUNTERS}
        self.previous = {pid: {k: item.get(k, 0.) for k in COUNTERS} for pid, item in rows.items()}
        return out

    def tpc(self, pid, delta):
        if not self.args.tpc:
            return self.power[pid]
        if delta['sinr_samples'] <= 0:
            # No data frame decoded at the associated AP this tick. Under the
            # receiver-aware rule, attempts without any decode restore nominal power.
            if self.args.tpc_rule == 'receiver-aware' and delta['data_mpdu_tx'] > 0:
                return self.nominal
            return self.power[pid]
        measured = delta['sinr_sum_linear'] / delta['sinr_samples']
        ratio_now = 10 ** ((self.power[pid] - self.nominal) / 10)
        self.rssi_nominal[pid] = delta['rx_signal_dbm_sum'] / delta['sinr_samples'] - (self.power[pid] - self.nominal)
        nominal_sinr = measured / max(ratio_now, 1e-12)
        sensitivity = (self.args.rssi_floor_dbm if self.args.tpc_rule == 'receiver-aware' else None)
        margin = self.args.rssi_margin_db if sensitivity is not None else 0.
        scale = receiver_aware_power_scale(nominal_sinr, self.rssi_nominal[pid],
                                           self.net.tx_target_sinr, sensitivity, margin, .05)
        return self.nominal + 10 * math.log10(scale)

    def worst_case_tick_j(self, pid, dt, queued=0):
        """Upper bound of one tick's spend: new and queued packets, each at nominal power with the
        ns-3 default data retry limit (7 attempts), plus floor and leakage."""
        interval = self.intervals[self.ward_of[pid].id]
        packets = math.ceil(dt / interval) + 1 + int(queued)
        net = self.net
        attempt = net.transmit_j + net.reception_j + self.ledger.active_extra
        per_packet = self.ledger.sampling_energy + 7 * attempt + 6 * net.retransmission_j
        return self.ledger.floor_w * dt + packets * per_packet + net.leakage_w * dt

    # ----- controllers -----
    def hospital_metrics(self, rows, deltas, dt, now):
        gen = sum(d['generated'] for d in deltas.values()); rx = sum(d['received'] for d in deltas.values())
        weights = {pid: WEIGHTS[PRIORITIES[self.sim.patients[pid].priority]] for pid in rows}
        tick_aoi = {pid: deltas[pid]['aoi_integral_s2'] / dt for pid in rows}
        weighted = sum(tick_aoi[p] * weights[p] for p in rows) / max(1e-30, sum(weights.values()))
        return {'generated': gen, 'received': rx, 'pdr': rx / gen if gen else 1.,
                'priority_weighted_aoi_s': weighted, 'mean_aoi_s': float(np.mean(list(tick_aoi.values())))}

    def heuristic(self, window, rows, now):
        # The project's ns-3 telemetry heuristic (closed_loop.heuristic_action), per tick window.
        pdr, age = window['pdr'], window['priority_weighted_aoi_s']
        current = next(iter(self.intervals.values()))
        if pdr < .99:
            interval = min(self.base_interval * 2., current * 1.25)
        elif age > .4:
            interval = max(.05, current * .8)
        elif pdr > .999 and age < .25:
            interval = max(.05, current * .95) if current < self.base_interval else self.base_interval
        else:
            interval = current
        self.intervals = {w: interval for w in self.intervals}
        objective = 'meanlog' if pdr < .99 else 'minimax'
        if age > .4 or objective != self.objective:
            self.objective = objective
            self.codes = {w.id: WardRadio(w, self.settings.radio).coverage_code(self.args.propagation,
                                                                                 objective=objective)
                          for w in self.sim.topology.wards}
            self.force_codes()
        if self.dynamics is not None and getattr(self.args, 'ris_policy', 'controller') == 'controller':
            # Failover support: while an AP of a ward is down, re-aim the ward's RIS at the
            # remaining APs (worst-patient best-available-AP gain). Static runs never reach this.
            for ward in self.sim.topology.wards:
                if any(not self.ap_available.get((ward.id, ap), True) for ap in ward.access_points):
                    self.codes[ward.id] = self.failure_aware_code(ward)
        # Association uses modeled channel gain, offered patient load, live AP
        # availability, and the configured hysteresis/residence constraints.
        # The resulting target remains a request until ns-3 confirms it by an
        # actual Assoc trace and returns the new AP index on the next tick.
        targets = {}
        for ward in self.sim.topology.wards:
            ap_ids = list(ward.access_points)
            if len(ap_ids) < 2:
                continue
            gains = self.csi_gains(ward, self.codes[ward.id])
            load = np.zeros(len(ap_ids), dtype=float)
            bed_ids = [bed.id for bed in ward.beds]
            for pid in bed_ids:
                row = rows.get(pid, {})
                old = row.get('ap_id')
                if old in ap_ids:
                    q = max(0., float(row.get('mac_queue_packets', 0)))
                    demand = self.net.packet_bits / max(self.intervals[ward.id], .05)
                    load[ap_ids.index(old)] += demand + q * self.net.packet_bits / max(self.args.control_interval, .05)
            scores = np.full_like(gains, -np.inf, dtype=float)
            for local_ap, ap_id in enumerate(ap_ids):
                if not self.ap_available.get((ward.id, ap_id), True):
                    continue
                congestion_db = 10. * np.log10(1. + load[local_ap] / max(self.net.ap_rate_bps, 1.))
                scores[:, local_ap] = 10. * np.log10(np.maximum(gains[:, local_ap], 1e-30)) - congestion_db
            if self.dynamics is not None:
                # Never steer a station to an AP it cannot reach on the uplink (unless none can).
                feasible = self.uplink_feasible(gains)
                for local in range(len(bed_ids)):
                    if (np.isfinite(scores[local]) & feasible[local]).any():
                        scores[local, ~feasible[local]] = -np.inf
            for local, pid in enumerate(bed_ids):
                old = rows.get(pid, {}).get('ap_id')
                if not np.isfinite(scores[local]).any():
                    continue
                best = int(np.argmax(scores[local]))
                if old in ap_ids:
                    old_index = ap_ids.index(old)
                    last_change = self.last_ap_change.get(pid, 0.)
                    if (now - last_change < self.net.min_residence_s or
                            scores[local, old_index] >= scores[local, best] - self.net.handover_hysteresis_db):
                        best = old_index
                target = ap_ids[best]
                if should_request_ap(old, target):
                    targets[pid] = target
        self.association_targets = targets

    def mahdrl(self, rows, deltas, dt):
        import torch
        from wardrl.hospital.learning import (MAX_CODES, encode_patient_features,
                                              observe as training_observe)
        net = self.net; sim = self.sim
        now = self.last_time
        step_scale = net.interval_s / dt
        observations = []
        priors = {}
        if getattr(self.model, 'geometry_prior_enabled', False):
            priors = {item[0]: item[6] for item in training_observe(sim, sim.snapshot(), True)}
        for ward in sim.topology.wards:
            features = []; ids = []
            radio = sim.radios[ward.id]
            code = policy_observed_ris_code(self.codes, self.applied_codes, ward.id)
            gains = self.csi_gains(ward, code)
            ap_ids = list(ward.access_points)
            for local, bed in enumerate(ward.beds):
                pid = bed.id; item = rows.get(pid, {}); d = deltas.get(pid, {k: 0. for k in COUNTERS})
                priority = int(sim.patients[pid].priority); deadline = net.deadlines_s[priority]
                energy = self.last_energy_rows.get(pid, {})
                sinr = d['sinr_sum_linear'] / d['sinr_samples'] if d['sinr_samples'] else 0.
                attempted = d['data_mpdu_tx']
                ap = item.get('ap_id')
                ap_index = ap_ids.index(ap) if ap in ap_ids else None
                # Training encodes the gain to the associated AP, not the best
                # alternative. Using max(gains) here changed the observation and
                # made the frozen policy see a different channel feature.
                gain = float(gains[local, ap_index]) if ap_index is not None else 0.
                features.append(encode_patient_features(
                    priority_index=priority, aoi_s=float(item.get('age_s', 0.)),
                    deadline_s=deadline, max_deadline_s=max(net.deadlines_s),
                    queue_packets=policy_queue_feature(item),
                    queue_limit=net.queue_limit,
                    battery_fraction=self.ledger.battery[pid] / net.battery_capacity_j,
                    rf_w=float(energy.get('rf_received_w', 0.)),
                    stored_j=float(energy.get('energy_stored_j', 0.)) * step_scale,
                    sinr_linear=max(0., sinr), channel_gain=max(0., gain),
                    delivery_loss=policy_delivery_loss_feature(item),
                    goodput_bps=d['received'] * net.packet_bits / dt,
                    ap_feature=policy_ap_feature(ap, ap_ids), ap_rate_bps=net.ap_rate_bps))
                ids.append(pid)
            available_aps = sum(1 for ap_id in ap_ids
                                if self.ap_available.get((ward.id, ap_id), True))
            wf = torch.tensor([math.log1p(len(ward.beds)) / 5, math.log1p(len(ward.access_points)) / 5,
                               math.log1p(len(sim.topology.wards)) / 5,
                               available_aps / max(1, len(ward.access_points)),
                               code / max(1, MAX_CODES - 1),
                               self.duty[ward.id]], dtype=torch.float32)
            observations.append((ward.id, tuple(ids), torch.tensor(features, dtype=torch.float32).reshape(-1, 12),
                                 wf, len(radio.codebook), len(ward.access_points), priors.get(ward.id)))
        with torch.no_grad():
            actions = self.model.decision(observations, greedy=True)[0]
        if getattr(self.args, 'mahdrl_service_allocation', 'off') == 'on':
            self.service_rates = persistent_rate_allocation_caps(
                actions, sim.topology.wards, {pid: rows.get(pid, {}).get('ap_id') for pid in sim.patients},
                network=self.net, control_interval_s=self.args.control_interval,
                python_step_s=self.net.interval_s, return_rates=True,
                queued_patients={pid for pid, row in rows.items()
                                 if row.get('application_pending_packets', 0) > 0},
                patient_scores=persistent_service_scores(sim, rows,
                    {pid: d['sinr_sum_linear'] / d['sinr_samples'] if d['sinr_samples'] else 0.
                     for pid, d in deltas.items()}, actions, now, self.reward_debt))
        elif getattr(self.args, 'mahdrl_rate_allocation', 'off') == 'on':
            self.packet_caps = persistent_rate_allocation_caps(
                actions, sim.topology.wards, {pid: rows.get(pid, {}).get('ap_id') for pid in sim.patients},
                network=self.net, control_interval_s=self.args.control_interval,
                python_step_s=self.net.interval_s)
        elif getattr(self.args, 'mahdrl_packet_caps', 'off') == 'on':
            self.packet_caps = persistent_packet_caps(
                actions, sim.topology.wards, control_interval_s=self.args.control_interval,
                python_step_s=self.net.interval_s)
        forced = getattr(self.args, 'ris_policy', 'controller') == 'fixed-code'
        association_targets = {}
        for wid, action in actions.items():
            wid = int(wid)
            ward = next(w for w in sim.topology.wards if w.id == wid)
            radio = sim.radios[wid]
            self.codes[wid] = selected_ris_code(self.args.ris_policy, action.code, radio,
                                                self.args.propagation)
            if self.args.ris_policy == 'controller' and getattr(self.args, 'learned_ris_guard', 'off') == 'on':
                gains = np.stack([self.csi_gains(ward, code) for code in range(len(radio.codebook))])
                active = [self.ap_available.get((wid, ap), True) for ap in radio.ap_ids]
                safe = live_minimax_ris_code(gains, active, self.applied_codes.get(wid, self.codes[wid]))
                stalled = [self.enabled.get(bed.id, True)
                           and float(rows.get(bed.id, {}).get('age_s', 0.)) >= .25
                           and now - self.last_decode_time[bed.id] > self.patient_sampling_intervals[bed.id] + dt
                           for bed in ward.beds]
                feasible = np.stack([self.uplink_feasible(g) for g in gains])
                self.codes[wid], decision = guarded_learned_ris_code(self.codes[wid], feasible, active, safe, stalled)
                key = f'learned_ris_guard_{decision}'
                self.association_diagnostics[key] = self.association_diagnostics.get(key, 0) + 1
            if (self.args.ris_policy == 'controller'
                    and ward.config.kind == 'icu'
                    and getattr(self.args, 'icu_rf_recovery', 'off') == 'on'):
                # Stay-maximizing feasible shared-RIS escape (3 s hold): avoids disrupting
                # healthy ICU neighbors while moving the failing station off a bad phase.
                triggered = any(
                    icu_rf_recovery_due(rows.get(bed.id, {}), deltas.get(bed.id, {}),
                                        self.enabled.get(bed.id, True),
                                        float(rows.get(bed.id, {}).get('age_s', 0.)))
                    for bed in ward.beds)
                if triggered and now >= self.rf_recovery_until.get(wid, -float('inf')):
                    gains = np.stack([self.csi_gains(ward, code) for code in range(len(radio.codebook))])
                    active = [self.ap_available.get((wid, ap), True) for ap in radio.ap_ids]
                    bad_code = int(self.applied_codes.get(wid, self.codes[wid]))
                    current_ap_mask = np.zeros(gains.shape[1:], dtype=bool)
                    for local, bed in enumerate(ward.beds):
                        cur_ap = rows.get(bed.id, {}).get('ap_id')
                        if cur_ap in radio.ap_ids and self.ap_available.get((wid, cur_ap), True):
                            current_ap_mask[local] = [ap == cur_ap for ap in radio.ap_ids]
                    feasible = np.stack([self.uplink_feasible(g) for g in gains])
                    worst = np.where(np.asarray(active)[None, None], gains, 0.).max(axis=2).min(axis=1)
                    # Mask out the failing code so an alternative feasible phase is chosen.
                    feasible[bad_code] = False
                    chosen = stay_maximizing_ris_code(feasible, active, current_ap_mask, worst, bad_code)
                    if chosen is None:
                        chosen = live_minimax_ris_code(gains, active, self.codes[wid],
                                                       excluded_codes=(bad_code,))
                    self.rf_recovery_code[wid] = int(chosen)
                    self.rf_recovery_until[wid] = now + 3.0
                    self.association_diagnostics['icu_rf_recovery_triggers'] = (
                        self.association_diagnostics.get('icu_rf_recovery_triggers', 0) + 1)
                if wid in self.rf_recovery_until and now < self.rf_recovery_until[wid]:
                    self.codes[wid] = int(self.rf_recovery_code[wid])
                elif wid in self.rf_recovery_until:
                    self.rf_recovery_until.pop(wid, None)
                    self.rf_recovery_code.pop(wid, None)
            if self.args.ris_policy == 'geometry-live-minimax':
                gains = np.stack([self.csi_gains(ward, code) for code in range(len(radio.codebook))])
                active = [self.ap_available.get((wid, ap), True) for ap in radio.ap_ids]
                excluded = ()
                if (getattr(self.args, 'issue09_measured_guard', 'off') == 'on'
                        and ward.config.kind != 'icu'):
                    # Only escape the applied phase when an actual transmitting station
                    # has failed to decode across two control windows and no other AP
                    # has a feasible predicted uplink under that phase.
                    current = self.applied_codes.get(wid, self.codes[wid])
                    for bed in ward.beds:
                        pid = bed.id
                        if self.link_failure_ticks[pid] < 2 or float(rows[pid].get('age_s', 0.)) < .4:
                            continue
                        ap = rows[pid].get('ap_id')
                        candidates = self.uplink_feasible(gains[current][[list(ward.beds).index(bed)]])[0]
                        if not any(ok and active[i] and radio.ap_ids[i] != ap for i, ok in enumerate(candidates)):
                            excluded = (current,)
                            break
                allowed = None
                if getattr(self.args, 'ris_association_aware', 'off') == 'on':
                    allowed = np.ones(gains.shape[1:], dtype=bool)
                    current_ap_mask = np.zeros(gains.shape[1:], dtype=bool)
                    guard_on = getattr(self.args, 'issue09_measured_guard', 'off') == 'on'
                    for local, bed in enumerate(ward.beds):
                        current = rows.get(bed.id, {}).get('ap_id')
                        if current in radio.ap_ids and self.ap_available.get((wid, current), True):
                            current_ap_mask[local] = [ap == current for ap in radio.ap_ids]
                            in_res = now - self.last_ap_change.get(bed.id, 0.) < self.net.min_residence_s
                            healthy_guard = (guard_on
                                             and (ward.config.kind != 'icu'
                                                  or getattr(self.args, 'issue09_icu_mask', 'on') == 'on')
                                             and float(rows.get(bed.id, {}).get('age_s', 0.)) < (0.2 if ward.config.kind == 'icu' else 0.4)
                                             and now - self.last_decode_time[bed.id] <= self.patient_sampling_intervals[bed.id] + dt)
                            if in_res or healthy_guard:
                                allowed[local] = current_ap_mask[local]
                    unaware = live_minimax_ris_code(gains, active, self.codes[wid])
                    min_gain = None
                    if self.dynamics is not None:
                        # Linear gain threshold matching uplink_feasible() at nominal power.
                        floor = self.args.rssi_floor_dbm + self.args.rssi_margin_db
                        min_gain = 10.0 ** ((floor - self.nominal) / 10.0)
                    self.codes[wid] = live_minimax_ris_code(
                        gains, active, self.codes[wid], allowed,
                        current_code=self.applied_codes.get(wid),
                        current_ap_mask=current_ap_mask,
                        min_gain=min_gain,
                        min_margin_db=(1.5 if (ward.config.kind == 'icu' or guard_on) else 0.0),
                        excluded_codes=excluded)
                    applied = self.applied_codes.get(wid)
                    if ward.config.kind == 'icu' and getattr(self.args, 'issue09_icu_stay_phase', 'off') == 'on':
                        stalled = any(float(rows.get(bed.id, {}).get('age_s', 0.)) >= .25
                                      and now - self.last_decode_time[bed.id] > self.patient_sampling_intervals[bed.id] + dt
                                      for bed in ward.beds)
                        if not stalled:          # recovery exception: a stalled station keeps the minimax choice
                            feasible = np.stack([self.uplink_feasible(g) for g in gains])
                            worst = np.where(np.asarray(active)[None, None], gains, 0.).max(axis=2).min(axis=1)
                            chosen = stay_maximizing_ris_code(feasible, active, current_ap_mask, worst, applied)
                            if chosen is not None and chosen != self.codes[wid]:
                                self.association_diagnostics['issue09_icu_stay_phase_changes'] = (
                                    self.association_diagnostics.get('issue09_icu_stay_phase_changes', 0) + 1)
                                self.codes[wid] = chosen
                    if (guard_on and ward.config.kind == 'icu'
                            and getattr(self.args, 'issue09_icu_ris_hold', 'off') == 'on'
                            and applied is not None and self.codes[wid] != applied
                            and icu_ris_hold_due(
                                [float(rows.get(bed.id, {}).get('age_s', 0.)) for bed in ward.beds],
                                [now - self.last_decode_time[bed.id] for bed in ward.beds],
                                [self.patient_sampling_intervals[bed.id] for bed in ward.beds],
                                dt, gains[int(applied)], active, min_gain)):
                        # Every ICU station is decoding under the applied shared phase and
                        # the applied phase keeps each one predicted-feasible: a phase change
                        # would only move healthy links (and force handovers).
                        self.association_diagnostics['issue09_icu_ris_holds'] = (
                            self.association_diagnostics.get('issue09_icu_ris_holds', 0) + 1)
                        self.codes[wid] = int(applied)
                    self.association_diagnostics['ris_association_aware_changes'] += int(self.codes[wid] != unaware)
                else:
                    unaware = live_minimax_ris_code(gains, active, self.codes[wid])
                    self.codes[wid] = unaware
            if forced:
                self.codes[wid] = int(self.args.ris_code)
            if getattr(self.args, 'mahdrl_ap_activation', 'off') == 'on':
                self.apply_ap_activation(ward, action)
            if self.sampling_profile in {'priority-config', 'priority-adaptive'}:
                self.sampling_scales[wid] = float(np.clip(action.sampling_scale, .25, 3.))
                self.intervals[wid] = self.base_interval * self.sampling_scales[wid]
            else:
                self.intervals[wid] = float(np.clip(self.base_interval * action.sampling_scale, .05,
                                                    self.base_interval * 1.6))
            if self.args.charger != 'off':
                self.duty[wid] = float(action.charging_fraction)
            mode = getattr(action, 'association_mode', None)
            # If the learned association head is unavailable/disabled, use the
            # infrastructure recovery rule only for stations that have no L2
            # association. This is a safety fallback, not a learned action.
            recovery_only = mode not in {'balanced', 'sinr', 'sticky'}
            ap_ids = list(ward.access_points)
            if not ap_ids:
                continue
            bed_ids = [bed.id for bed in ward.beds]
            gains = self.csi_gains(ward, self.codes[wid])
            usage = np.zeros(len(ap_ids), dtype=float)
            current = {}
            for local, pid in enumerate(bed_ids):
                ap_id = rows.get(pid, {}).get('ap_id')
                current[pid] = ap_id
                if ap_id in ap_ids:
                    usage[ap_ids.index(ap_id)] += max(1, int(rows.get(pid, {}).get('mac_queue_packets', 0)))
            parity = getattr(self.args, 'mahdrl_association', 'legacy') == 'parity'
            if parity:
                from wardrl.channel import noise_power_w
                snr_scale = self.settings.radio.sensor_power_w / noise_power_w(self.settings.radio.bandwidth_hz, 7.)
            for local, pid in enumerate(bed_ids):
                old = current[pid]
                effective_mode = 'balanced' if recovery_only else mode
                if parity:
                    # Same quality as wardrl.hospital.sim (training): log1p(SNR) with the learned
                    # mode's stickiness, additive hysteresis and switching penalty. SNR is
                    # predicted from CSI gain at nominal power (interference is not observable
                    # per candidate AP in ns-3).
                    q = np.log1p(snr_scale * gains[local])
                    prev = np.array([ap_id == old for ap_id in ap_ids])
                    if effective_mode == 'sinr':
                        score = q * np.where(prev, 1.15, 1.)
                    elif effective_mode == 'sticky':
                        score = q / (1. + usage) * np.where(prev, 2.5, 1.)
                    else:
                        score = q / (1. + usage) * np.where(prev, 1.15, 1.)
                    score = score + np.where(prev, self.net.handover_hysteresis_db * 0.2302585093,
                                             -self.net.handover_penalty)
                elif effective_mode == 'sinr':
                    score = gains[local] / (1. + .25 * usage)
                else:
                    score = gains[local] / (1. + usage)
                for ap_index, ap_id in enumerate(ap_ids):
                    if not self.ap_available.get((wid, ap_id), True):
                        score[ap_index] = -np.inf
                feasible = None
                if self.dynamics is not None:
                    feasible = self.uplink_feasible(gains[local:local + 1])[0]
                    if (np.isfinite(score) & feasible).any():
                        score[~feasible] = -np.inf
                if not np.isfinite(score).any():
                    continue
                best = int(np.argmax(score))
                if old in ap_ids:
                    old_index = ap_ids.index(old)
                    min_residence = now - self.last_ap_change.get(pid, 0.) < self.net.min_residence_s
                    # Residence and hysteresis are safety constraints for every
                    # learned association mode, not only the "sticky" mode.
                    gain_hold = (gains[local, old_index] >= gains[local, best] *
                                 10 ** (-self.net.handover_hysteresis_db / 10))
                    age = float(rows[pid].get('age_s', 0.))
                    sampling = self.patient_sampling_intervals[pid]
                    measured_healthy = (now - self.last_decode_time[pid] <= sampling + dt and
                                        age < sampling + dt)
                    normal_guard = (getattr(self.args, 'issue09_measured_guard', 'off') == 'on'
                                    and ward.config.kind != 'icu' and measured_healthy)
                    if (getattr(self.args, 'issue09_measured_guard', 'off') == 'on'
                            and ward.config.kind == 'icu'
                            and getattr(self.args, 'issue09_icu_assoc_hold', 'off') in {'on', 'measured'}
                            and measured_healthy and age < 0.2):
                        # Measured-healthy ICU station: keep its AP (the infeasible-AP
                        # override below still releases a predicted-failing link).
                        normal_guard = True
                    measured_icu_hold = (
                        normal_guard and ward.config.kind == 'icu'
                        and getattr(self.args, 'issue09_icu_assoc_hold', 'off') == 'measured'
                        and self.rssi_nominal.get(pid) is not None
                        and self.rssi_nominal[pid] >= self.args.rssi_floor_dbm + self.args.rssi_margin_db)
                    hold = self.ap_available.get((wid, old), True) and (
                        min_residence or (gain_hold and not parity) or normal_guard)
                    if (hold and feasible is not None and not feasible[old_index] and feasible[best]
                            and best != old_index and not measured_icu_hold):
                        # The controller's own CSI predicts the current uplink cannot be
                        # decoded while a feasible AP exists: residence/hysteresis would
                        # hold a genuinely failing link.
                        self.association_diagnostics['residence_holds_on_infeasible_ap'] += 1
                        if getattr(self.args, 'residence_guard', 'off') == 'on':
                            self.association_diagnostics['residence_guard_overrides'] += 1
                            hold = False
                    if (ward.config.kind == 'icu' and best != old_index
                            and getattr(self.args, 'issue09_measured_guard', 'off') == 'on'
                            and measured_healthy and age < 0.2):
                        # Observation only: why a measured-healthy ICU station is moved.
                        reason = ('old_ap_unavailable' if not self.ap_available.get((wid, old), True)
                                  else 'held' if hold
                                  else 'predicted_infeasible_override'
                                  if (feasible is not None and not feasible[old_index]) else 'not_held')
                        key = f'issue09_icu_healthy_move_{reason}'
                        self.association_diagnostics[key] = self.association_diagnostics.get(key, 0) + 1
                    if hold:
                        best = old_index
                if os.environ.get('HOSPITAL_ASSOC_DIAG_LOG') and ward.config.kind == 'icu':
                    # Observation-only Task 9 diagnostic (no effect on decisions).
                    rssi = self.nominal + 10. * np.log10(np.maximum(gains[local], 1e-30))
                    with open(os.environ['HOSPITAL_ASSOC_DIAG_LOG'], 'a') as diag:
                        diag.write(json.dumps({'time_s': now, 'patient_id': pid, 'code': int(self.codes[wid]),
                            'current_ap': old, 'target_ap': ap_ids[best], 'ap_ids': ap_ids,
                            'predicted_rssi_dbm': [round(float(x), 2) for x in rssi],
                            'feasible': None if feasible is None else [bool(x) for x in feasible],
                            'in_residence': bool(old in ap_ids and now - self.last_ap_change.get(pid, 0.) < self.net.min_residence_s)}) + '\n')
                target = ap_ids[best]
                if old is None and not recovery_only:
                    # For a learned association action, use the model's selected
                    # mode. For recovery_only, target the best available AP.
                    association_targets[pid] = target
                elif old is None or target != old:
                    association_targets[pid] = target
                usage[best] += max(1, int(rows.get(pid, {}).get('mac_queue_packets', 0)))
        self.association_targets = association_targets

    # ----- one barrier tick for the whole hospital -----
    def tick(self, states):
        for state in states.values():
            self.applied_codes.update({int(w): int(c) for w, c in state.get('applied_ris_codes', {}).items()})
        now = float(next(iter(states.values()))['time_s'])
        dt = now - self.last_time
        self.last_time = now
        for state in states.values():
            for ap in state.get('ap_status', []):
                self.ap_available[(int(ap['ward']), int(ap['ap_id']))] = bool(ap['enabled'])
        rows = self.merge(states)
        for pid, item in rows.items():
            actual = item.get('ap_id')
            if actual is not None and actual != self.previous_ap.get(pid):
                old = self.previous_ap.get(pid)
                if old is not None:
                    self.last_ap_change[pid] = now
                    ward_id = self.ward_of[pid].id
                    # Classify every confirmed change: startup association correction (t < 2 s),
                    # forced failover (the old AP was failed during the last interval), or a
                    # discretionary handover the controller chose.
                    kind = ('startup' if now - 1. < 2. else
                            'forced' if (ward_id, old) in getattr(self, '_unavailable_last', set()) else
                            'discretionary')
                    self.ap_changes[kind] += 1
                    self.ap_change_log.append({'time_s': now - 1., 'patient_id': pid, 'from': old,
                                               'to': actual, 'kind': kind})
                self.previous_ap[pid] = actual
        if self.dynamics is not None:
            # Scenario state for the coming control interval: AP faults and deterioration
            # are applied to the shared HospitalSimulation object exactly as in Python.
            self.sim._apply_dynamics(now - 1.)
            for key in self.ap_available:
                if key in self.sim.failed_aps:
                    self.ap_available[key] = False
                elif key in getattr(self, '_unavailable_last', set()):
                    self.ap_available[key] = True
        for key in self.ap_limited:
            self.ap_available[key] = False
        self._unavailable_last = {key for key, value in self.ap_available.items() if not value}
        deltas = self.deltas(rows)
        if getattr(self.args, 'issue09_measured_guard', 'off') == 'on':
            for pid, row in rows.items():
                if deltas[pid]['sinr_samples'] > 0:
                    self.last_decode_time[pid] = now
                failing = (float(row.get('age_s', 0.)) >= .4 and
                           deltas[pid]['data_mpdu_tx'] > 0 and deltas[pid]['sinr_samples'] <= 0)
                self.link_failure_ticks[pid] = self.link_failure_ticks[pid] + 1 if failing else 0
        energy_rows = {}
        for pid in rows:
            ward = self.ward_of[pid]
            energy_rows[pid] = self.ledger.step(pid, dt, deltas[pid], self.codes[ward.id], self.duty[ward.id], now - 1.)
        self.last_energy_rows = energy_rows
        reward_snapshot, self.reward_debt = ns3_reward_snapshot(
            self.settings, self.sim, rows, deltas, energy_rows, self.ap_available,
            self.duty, self.enabled, self.reward_debt, now - 1., dt,
            applied_codes=self.applied_codes)
        if self.reward_previous is None:
            reward_previous = {'time_s': max(0., now - 1. - dt), 'patients': [
                {'id': pid, 'attempted': 0., 'received': 0., 'handovers': 0.,
                 'aoi_s': max(0., float(row.get('age_s', 0.)) - dt)} for pid, row in rows.items()]}
        else:
            reward_previous = self.reward_previous
        reward_profile = getattr(self.args, 'reward_profile', 'primary')
        shared_reward = float(shared_training_reward(
            reward_snapshot, reward_previous,
            freshness=reward_profile in {'freshness', 'curriculum-joint'},
            joint=reward_profile in {'joint', 'curriculum-joint'}))
        self.reward_previous = reward_snapshot
        self.shared_reward = shared_reward
        window = self.hospital_metrics(rows, deltas, dt, now)
        self.reassociate = set()
        self.association_targets = {}
        if self.args.controller == 'heuristic':
            self.heuristic(window, rows, now)
        elif self.args.controller == 'mahdrl':
            self.mahdrl(rows, deltas, dt)
        if getattr(self.args, 'issue09_measured_guard', 'off') == 'on':
            for pid, row in rows.items():
                if (self.link_failure_ticks[pid] < 2 or self.ward_of[pid].config.kind == 'icu' or
                        (self.ward_of[pid].id - 1) % self.channel_groups in self.icu_channel_groups):
                    continue
                ward = self.ward_of[pid]
                radio = self.sim.radios[ward.id]
                old = row.get('ap_id')
                gains = self.csi_gains(ward, self.codes[ward.id])
                local = next(i for i, bed in enumerate(ward.beds) if bed.id == pid)
                feasible = self.uplink_feasible(gains[local:local + 1])[0]
                alternatives = [i for i, ap in enumerate(radio.ap_ids)
                                if ap != old and self.ap_available.get((ward.id, ap), True) and feasible[i]]
                if alternatives:
                    target = radio.ap_ids[max(alternatives, key=lambda i: gains[local, i])]
                    self.association_targets[pid] = target
                    self.reassociate.add(pid)
                    self.link_failure_ticks[pid] = 0
        if getattr(self.args, 'icu_stall_escape', 'off') == 'on':
            self.apply_icu_stall_escape(rows, deltas, now)
        for pid in rows:
            d = deltas[pid]
            # Two successive observations exclude a transient association handshake.
            # This repairs directly observed inconsistent state independently of
            # the optional no-SINR watchdog and without changing sampling/caps.
            inconsistent = association_inconsistent(rows[pid], d, self.enabled[pid])
            self.inconsistent_ticks[pid] = self.inconsistent_ticks[pid] + 1 if inconsistent else 0
            backoff = getattr(self.args, 'association_repair_backoff', 'legacy')
            if rows[pid].get('ap_has_station') == 1 or rows[pid].get('ap_id') is None:
                self.repair_failures[pid] = 0       # healthy or intentionally scanning: repair succeeded
            is_icu = self.ward_of[pid].config.kind == 'icu'
            icu_fast_repair = (getattr(self.args, 'icu_fast_repair', 'off') == 'on' and is_icu)
            if icu_fast_repair:
                req_ticks = 1
                if self.repair_failures[pid] <= 0:
                    repair_cooldown = self.args.control_interval
                else:
                    repair_cooldown = min(5.0, max(self.args.control_interval,
                                                   self.args.control_interval * 2 ** (self.repair_failures[pid] - 1)))
            else:
                req_ticks = 2
                repair_cooldown = repair_cooldown_s(self.args.control_interval, self.repair_failures[pid], backoff)
            if (self.inconsistent_ticks[pid] >= req_ticks
                    and now - self.last_reassociate_time[pid] >= repair_cooldown):
                self.repair_failures[pid] += 1      # cleared above once the AP knows the station again
                self.reassociate.add(pid)
                self.inconsistent_ticks[pid] = 0
                self.last_reassociate_time[pid] = now
                self.association_repairs += 1
            # Watchdog (optional): a sensor that keeps generating but delivers nothing to the
            # server for N consecutive ticks is told to re-associate (association/ARP recovery).
            silent = silent_watchdog_due(rows[pid], d, self.enabled[pid], self.args.watchdog_ticks,
                                         now, self.last_reassociate_time[pid],
                                         max(5.0, 4 * self.args.control_interval))
            self.silent_ticks[pid] = self.silent_ticks[pid] + 1 if silent else 0
            if self.args.watchdog_ticks and self.silent_ticks[pid] >= self.args.watchdog_ticks:
                self.reassociate.add(pid); self.silent_ticks[pid] = 0; self.watchdog_actions += 1
                self.last_reassociate_time[pid] = now
        for pid in rows:
            ward_id = self.ward_of[pid].id
            icu_phase_change = (getattr(self.args, 'issue09_measured_guard', 'off') == 'on'
                                and getattr(self.args, 'issue09_icu_assoc_hold', 'off') == 'measured'
                                and self.ward_of[pid].config.kind == 'icu'
                                and self.applied_codes.get(ward_id) is not None
                                and int(self.codes[ward_id]) != int(self.applied_codes[ward_id]))
            if (rows[pid].get('ap_id') is None or pid in self.association_targets or pid in self.reassociate
                    or icu_phase_change):
                # Searching/handover: the reduced power tuned for the previous AP may not
                # reach the new one (association requests are lost). Use nominal power;
                # TPC re-converges from the new AP's measured RSSI afterwards.
                self.power[pid] = self.nominal
            else:
                self.power[pid] = self.tpc(pid, deltas[pid])
            need = self.net.cold_start_j + self.worst_case_tick_j(pid, self.args.control_interval,
                                                                   rows[pid].get('mac_queue_packets', 0))
            self.enabled[pid] = self.ledger.battery[pid] >= need
            self.patient_sampling_intervals[pid] = patient_sampling_interval(
                self.net, self.sim.patients[pid].priority,
                self.sampling_scales[self.ward_of[pid].id], self.sampling_profile,
                self.base_interval, age_s=float(rows[pid].get('age_s', 0.)),
                queue_packets=int(rows[pid].get('mac_queue_packets', 0)))
        self.cumulative = rows
        return now, dt, rows, deltas, window, energy_rows

    def apply_icu_stall_escape(self, rows, deltas, now, age_threshold_s=0.25, cooldown_s=1.0):
        """Issue 12 opt-in: immediate AP escape for a measured ICU uplink stall.

        An associated ICU station that transmitted data MPDUs in the last control
        window with zero AP decodes and server AoI at or above the failover
        no-delivery timeout is moved to the best other available AP whose uplink
        is predicted feasible under the selected ward RIS phase. No power, RIS or
        workload change; at most one escape per station per ``cooldown_s``.
        """
        for pid, row in rows.items():
            ward = self.ward_of[pid]
            if ward.config.kind != 'icu' or pid in self.association_targets:
                continue
            old = row.get('ap_id')
            d = deltas[pid]
            if (old is None or d['data_mpdu_tx'] <= 0 or d['sinr_samples'] > 0
                    or float(row.get('age_s', 0.)) < age_threshold_s
                    or now - self.last_icu_escape.get(pid, -float('inf')) < cooldown_s):
                continue
            radio = self.sim.radios[ward.id]
            gains = self.csi_gains(ward, self.codes[ward.id])
            local = next(i for i, bed in enumerate(ward.beds) if bed.id == pid)
            feasible = (self.uplink_feasible(gains[local:local + 1])[0] if self.dynamics is not None
                        else np.ones(len(radio.ap_ids), dtype=bool))
            alternatives = [i for i, ap in enumerate(radio.ap_ids)
                            if ap != old and self.ap_available.get((ward.id, ap), True) and feasible[i]]
            if not alternatives:
                continue
            self.association_targets[pid] = radio.ap_ids[max(alternatives, key=lambda i: gains[local, i])]
            self.reassociate.add(pid)
            self.last_icu_escape[pid] = now
            self.association_diagnostics['icu_stall_escapes'] = (
                self.association_diagnostics.get('icu_stall_escapes', 0) + 1)

    def action(self):
        action = {'sampling_intervals_s': {str(k): v for k, v in self.intervals.items()},
                'ris_codes': {str(k): int(v) for k, v in self.codes.items()},
                'patient_tx_power_dbm': {str(k): round(v, 6) for k, v in self.power.items()},
                'patient_enabled': {str(k): int(v) for k, v in self.enabled.items()},
                **({'patient_ap_association': {str(k): int(v) for k, v in self.association_targets.items()}}
                   if self.association_targets else {}),
                **({'patient_reassociate': {str(k): 1 for k in self.reassociate}} if self.reassociate else {}),
                **({'patient_packet_caps': {str(pid): int(cap) for pid, cap in self.packet_caps.items()}}
                   if self.packet_caps else {})}
        if getattr(self, 'service_rates', None):
            action['patient_service_bps'] = {str(pid): rate for pid, rate in self.service_rates.items()}
            action['patient_service_queue_limits'] = {str(pid): self.net.queue_limit for pid in self.service_rates}
        if self.dynamics is not None:
            action['patient_link_shadowing_db'] = self.dynamics.link_shadowing_map()
        if self.dynamics is not None or getattr(self.args, 'mahdrl_ap_activation', 'off') == 'on':
            failed = self.sim.failed_aps if self.dynamics is not None else set()
            action['hospital_ap_enabled'] = {f'{ward}:{ap}': int((ward, ap) not in failed
                                                                 and (ward, ap) not in self.ap_limited)
                                             for ward, ap in self.ap_available}
        if self.sampling_profile in {'priority-config', 'priority-adaptive'}:
            action['patient_sampling_intervals_s'] = {
                str(pid): value for pid, value in self.patient_sampling_intervals.items()}
        if self.sampling_profile == 'priority-adaptive' and self.net.adaptive_sampling:
            action['patient_pending_lifetimes_s'] = {str(pid): (self.net.deadlines_s[self.sim.patients[pid].priority]
                if self.net.adaptive_pending_expiry else 0.) for pid in self.sim.patients}
            action['patient_sampling_thresholds_s'] = {}
            action['patient_sampling_cooldowns_s'] = {}
            for pid in self.sim.patients:
                priority = self.sim.patients[pid].priority
                scale = self.sampling_scales[self.ward_of[pid].id]
                controls = patient_sampling_controls(self.net, priority, scale)
                action['patient_sampling_thresholds_s'][str(pid)] = controls['threshold_s']
                action['patient_sampling_cooldowns_s'][str(pid)] = controls['cooldown_s']
        return action

    def patient_sampling_interval(self, pid):
        return self.patient_sampling_intervals[pid]


def rss_mib():
    try:
        for line in Path('/proc/self/status').read_text().splitlines():
            if line.startswith('VmRSS:'):
                return int(line.split()[1]) / 1024
    except OSError:
        pass
    return None


def child_rss_mib():
    """Summed resident memory of this process's live child processes (the ns-3 groups)."""
    total = 0.
    try:
        for task in os.listdir('/proc/self/task'):
            for pid in Path(f'/proc/self/task/{task}/children').read_text().split():
                for line in Path(f'/proc/{pid}/status').read_text().splitlines():
                    if line.startswith('VmRSS:'):
                        total += int(line.split()[1]) / 1024
    except OSError:
        return None
    return total


def main(argv=None, model=None):
    """``model`` (optional, Python callers only): an object with the
    ``HierarchicalPolicy.decision`` interface used in place of ``--checkpoint``
    for ``--controller mahdrl`` (for example the live ns-3 Gymnasium bridge). If it
    has ``attach(controller)``, that is called once the controller exists."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--config', type=Path, default=ROOT / 'config/hospital_v2_selected.json')
    ap.add_argument('--output', type=Path, required=True)
    ap.add_argument('--binary', type=Path, default=ROOT / 'build/hospital-ns3')
    ap.add_argument('--ns3-attribute', action='append', default=[], metavar='ns3::Class::Attr=VALUE',
                    help='optional ns-3 global attribute override, repeatable (e.g. '
                         'ns3::WifiRemoteStationManager::RtsCtsThreshold=0, ns3::WifiMac::FrameRetryLimit=10); '
                         'none by default')
    ap.add_argument('--seed', type=int, default=9001)
    ap.add_argument('--duration', type=float, default=60.)
    ap.add_argument('--interval', type=float, default=.25)
    ap.add_argument('--sampling-profile', choices=('fixed', 'priority-config', 'priority-adaptive'), default='fixed',
                    help='fixed preserves historical per-station interval; priority-config uses selected '
                         'normal/moderate/critical sampling_intervals_s and the controller multiplier; '
                         'priority-adaptive also applies configured AoI trigger and backpressure cooldown')
    ap.add_argument('--control-interval', type=float, default=1.)
    ap.add_argument('--stagger-fraction', type=float, default=.9,
                    help='first-packet phase spread; set 0 for deterministic Python schedule parity checks')
    ap.add_argument('--server-arp-prefill', action='store_true',
                    help='pre-provision each sensor ARP entry for the central server (removes startup '
                         'ARP-resolution loss without changing packet timing or radio settings)')
    ap.add_argument('--channels', type=int, default=3)
    ap.add_argument('--propagation', choices=('direct', 'blocked', 'reflected', 'combined'), default='reflected')
    ap.add_argument('--controller', choices=('fixed', 'heuristic', 'mahdrl'), default='fixed')
    ap.add_argument('--reward-profile', choices=('primary', 'freshness', 'joint', 'curriculum-joint'),
                    default='curriculum-joint',
                    help='diagnostic uses the exact shared PPO reward variant; selected 10k model used curriculum-joint')
    ap.add_argument('--ris-policy', choices=('controller', 'geometry-minimax', 'geometry-live-minimax', 'fixed-code'), default='controller',
                    help='controller-selected phase, an explicitly labelled geometry-minimax ablation, or '
                         'fixed-code (every ward uses --ris-code; controlled RIS ablation)')
    ap.add_argument('--ris-code', type=int, default=None, help='RIS code for --ris-policy fixed-code')
    ap.add_argument('--checkpoint', type=Path)
    ap.add_argument('--tpc', choices=('config', 'on', 'off'), default='config',
                    help='per-sensor transmit power control; config follows network.tx_power_control')
    ap.add_argument('--tpc-rule', choices=('receiver-aware', 'python-sinr-only'), default='receiver-aware',
                    help='python-sinr-only is the simulator rule alone; receiver-aware adds the ns-3 '
                         'minimum-RSSI preamble-detection floor and recovery to nominal power')
    ap.add_argument('--rssi-floor-dbm', type=float, default=-82.)
    ap.add_argument('--rssi-margin-db', type=float, default=3.)
    ap.add_argument('--charger', choices=('on', 'off'), default='on',
                    help='off models a mains outage: RF chargers unpowered, batteries only')
    ap.add_argument('--initial-battery-j', type=float, default=None)
    ap.add_argument('--mahdrl-association', choices=('legacy', 'parity'), default='legacy',
                    help='legacy: historical ns-3 scoring (sticky == balanced). parity: the '
                         'Python training simulator\'s association quality for the learned '
                         'mode (balanced/sinr/sticky stickiness, additive hysteresis, penalty)')
    ap.add_argument('--residence-guard', choices=('off', 'on'), default='off',
                    help='Task 9 opt-in: let a patient leave its AP within the minimum residence '
                         'time (or hysteresis) when the controller CSI predicts that AP infeasible '
                         'and a feasible AP exists. off keeps the historical rule.')
    ap.add_argument('--ris-association-aware', choices=('off', 'on'), default='off',
                    help='Task 9 opt-in (geometry-live-minimax only): score each RIS code on the '
                         'current AP for patients held there by the minimum residence time.')
    ap.add_argument('--issue09-measured-guard', choices=('off', 'on'), default='off',
                    help='opt-in measured decode stall escape and parity channel-gain handover guard')
    ap.add_argument('--issue09-icu-stay-phase', choices=('off', 'on'), default='off',
                    help='Issue 09 opt-in (needs --ris-association-aware on): ICU shared phase = the feasible phase '
                         'that keeps the most stations feasible on their current AP; stalled stations disable it')
    ap.add_argument('--learned-ris-guard', choices=('off', 'on'), default='off',
                    help='with --ris-policy controller: apply a learned RIS phase only if every patient of the '
                         'ward keeps a predicted-feasible active AP; otherwise, or when a patient has stalled, '
                         'use the live-minimax phase (default off keeps historical behaviour)')
    ap.add_argument('--icu-fast-repair', choices=('off', 'on'), default='off',
                    help='Opt-in: trigger immediate (1-tick) association repair with bounded '
                         'exponential retry backoff for critical ICU patients showing AP/STA desync')
    ap.add_argument('--icu-rf-recovery', choices=('off', 'on'), default='off',
                    help='Opt-in: proactive per-ICU-ward shared-RIS escape when an associated ICU '
                         'station suffers a sharp MAC-failure burst with zero decodes and AoI >= 0.20 s')
    ap.add_argument('--icu-stall-escape', choices=('off', 'on'), default='off',
                    help='Issue 12 opt-in: move an associated ICU station that transmits without any '
                         'AP decode and has AoI >= 0.25 s to the best other predicted-feasible AP')
    ap.add_argument('--issue09-icu-mask', choices=('on', 'off'), default='on',
                    help='with --issue09-measured-guard=on: include healthy ICU stations (age<0.2 s) '
                         'in the RIS association mask (on reproduces issue09-final-pass)')
    ap.add_argument('--issue09-icu-assoc-hold', choices=('off', 'on', 'measured'), default='off',
                    help='with --issue09-measured-guard=on: hold a measured-healthy ICU station '
                         '(recent decode, age<0.2 s) on its current AP. measured: the hold also '
                         'survives a predicted-infeasible CSI when the measured RSSI at nominal '
                         'power reaches the floor plus margin, and ICU stations use nominal power '
                         'for the tick in which their ward RIS phase changes')
    ap.add_argument('--issue09-icu-ris-hold', choices=('off', 'on'), default='off',
                    help='with --issue09-measured-guard=on: keep the applied ICU shared RIS phase '
                         'while every ICU station is measured healthy and predicted feasible')
    ap.add_argument('--mahdrl-packet-caps', choices=('off', 'on'), default='off',
                    help='on: apply the learned WardAction.max_packets as per-patient ns-3 admission '
                         'caps, rescaled from the Python step to the controller interval. off keeps '
                         'historical runs unchanged')
    ap.add_argument('--mahdrl-service-allocation', choices=('off', 'on'), default='off',
                    help='queued fractional application service; legacy admission shaping remains separate')
    ap.add_argument('--mahdrl-rate-allocation', choices=('off', 'on'), default='off',
                    help='on: apply learned rate_fraction, patient_weights and max_packets through the '
                         'Python allocator as per-patient ns-3 admission budgets (supersedes '
                         '--mahdrl-packet-caps). Application shaping, not MAC airtime')
    ap.add_argument('--mahdrl-ap-activation', choices=('off', 'on'), default='off',
                    help='on: power learned-inactive APs off/on with the Python _controls rule '
                         '(ICU standby AP, ap_limit ranking); stations move via the AID-releasing '
                         'disassociation path')
    ap.add_argument('--beacon-loss-trigger', type=int, default=0, metavar='BEACONS',
                    help='opt-in link-failure trigger: a station declares its AP link lost after this many '
                         'missed beacons (ns3::StaWifiMac::MaxMissedBeacons). 0 (default) keeps the ns-3 '
                         'default of 10; acknowledged-disassociation and RIS-retune gates are unchanged')
    ap.add_argument('--association-repair-backoff', choices=('legacy', 'escalating'), default='legacy',
                    help='Task 10 opt-in: retry a failed AP/STA association repair after 1, 2, 4, 5 s instead of a '
                         'fixed 5 s guard (patient-41 stall). legacy (default) is the historical behaviour')
    ap.add_argument('--watchdog-ticks', type=int, default=0,
                    help='re-associate a sensor after this many consecutive ticks with packets generated '
                         'but none delivered (0 disables; default 0 = no recovery beyond ns-3 itself)')
    ap.add_argument('--event-trace', action='store_true', help='also write full packet-event CSV files')
    ap.add_argument('--icu-redundancy', choices=('off', 'duplicate', 'failover'), default='off',
                    help='Task 10 opt-in two-radio ICU mode: hot duplication or failover after primary outage')
    ap.add_argument('--failover-no-delivery-timeout', type=float, default=0.25,
                    help='Task 10 failover trigger: seconds without a primary server delivery (minimum 0.1)')
    ap.add_argument('--patient-trace', type=Path,
                    help='optional per-controller-tick patient state/action JSONL diagnostic trace')
    ap.add_argument('--live-telemetry', type=Path)
    ap.add_argument('--live-telemetry-every-ticks', type=int, default=1,
                    help='publish live telemetry every N controller ticks (default 1); '
                         'final telemetry is always published')
    args = ap.parse_args(argv)
    if args.mahdrl_service_allocation == 'on' and (args.mahdrl_rate_allocation == 'on' or args.mahdrl_packet_caps == 'on'):
        ap.error('queued service and legacy admission caps are alternative mechanisms')
    if (args.duration <= 0 or args.interval <= 0 or args.control_interval <= 0
            or not math.isfinite(args.failover_no_delivery_timeout)
            or args.failover_no_delivery_timeout < 0.1):
        ap.error('duration, interval and control interval must be positive; failover no-delivery timeout must be finite and >= 0.1 s')
    if args.control_interval > args.duration:
        ap.error('control interval must not exceed duration')
    if args.live_telemetry_every_ticks < 1:
        ap.error('--live-telemetry-every-ticks must be >= 1')
    if (args.ris_policy == 'fixed-code') != (args.ris_code is not None):
        ap.error('--ris-code is required with, and only with, --ris-policy fixed-code')
    if args.controller == 'mahdrl' and model is None and (args.checkpoint is None or not args.checkpoint.is_file()):
        ap.error('--controller mahdrl needs an existing --checkpoint')
    if not args.binary.is_file():
        ap.error('Build ns-3 first with scripts/build_ns3.sh')
    settings = HospitalSettings.load(args.config)
    if args.beacon_loss_trigger:
        if args.beacon_loss_trigger < 1:
            ap.error('--beacon-loss-trigger must be >= 1 (0 disables)')
        if any(a.startswith('ns3::StaWifiMac::MaxMissedBeacons=') for a in args.ns3_attribute):
            ap.error('--beacon-loss-trigger conflicts with an explicit MaxMissedBeacons --ns3-attribute')
        args.ns3_attribute = [*args.ns3_attribute, f'ns3::StaWifiMac::MaxMissedBeacons={args.beacon_loss_trigger}']
    if args.ns3_attribute:
        os.environ['HOSPITAL_NS3_ATTRIBUTES'] = ' '.join(args.ns3_attribute)
    args.tpc = settings.network.tx_power_control if args.tpc == 'config' else args.tpc == 'on'
    sim = settings.simulation(args.seed)
    if args.controller != 'mahdrl':
        model = None
    elif model is None:
        from .closed_loop import load_checkpoint
        model = load_checkpoint(args.checkpoint)
    controller = HospitalController(args, settings, sim, model)
    if hasattr(model, 'attach'):
        model.attach(controller)
    out = args.output.resolve(); out.parent.mkdir(parents=True, exist_ok=True)
    trace_path = out.with_suffix('.ticks.jsonl'); trace_path.write_text('')
    patient_trace_path = args.patient_trace or out.with_suffix('.patients.jsonl')
    patient_trace_path.parent.mkdir(parents=True, exist_ok=True)
    patient_trace_path.write_text('')
    live_path = args.live_telemetry or out.with_name(out.stem + '-live.json')
    event_dir = out.parent / (out.stem + '-packet-events') if args.event_trace else None
    started = time.monotonic(); cpu0 = time.process_time()
    cache = {}

    def callback(state, channel):
        hospital = state['hospital_states']
        key = round(float(state['time_s']), 9)
        if cache.get('time') != key:
            now, dt, rows, deltas, window, energy_rows = controller.tick(hospital)
            cache.update(time=key, action=controller.action())
            ap_targets = cache['action'].get('patient_ap_association', {})
            with patient_trace_path.open('a') as patient_log:
                for pid in sorted(rows):
                    row, delta = rows[pid], deltas[pid]
                    ward = controller.ward_of[pid]
                    patient_log.write(json.dumps({
                        'time_s': now - 1., 'patient_id': pid, 'ward': ward.id,
                        'priority': PRIORITIES[sim.patients[pid].priority],
                        'aoi_s': float(row.get('age_s', 0.)),
                        'latest_generation_s': float(row.get('latest_generation_s', now - row.get('age_s', 0.))),
                        'ap_id': row.get('ap_id'), 'ap_available': row.get('ap_available'),
                        'requested_ap_id': ap_targets.get(str(pid)),
                        'requested_ap_index': row.get('requested_ap_index'),
                        'handover_requests': row.get('handover_requests', 0),
                        'handover_confirmations': row.get('handover_confirmations', 0),
                        'handover_rejections': row.get('handover_rejections', 0),
                        'forced_reassociations': row.get('forced_reassociations', 0),
                        'handover_request_time_s': row.get('handover_request_time_s'),
                        'requested_ap_beacon_frames': row.get('requested_ap_beacon_frames', 0),
                        'seen_bssids': row.get('seen_bssids', {}),
                        'requested_bssid': row.get('requested_bssid'),
                        'requested_ap_predicted_rx_dbm': row.get('requested_ap_predicted_rx_dbm'),
                        'assoc_events': row.get('assoc_events', 0),
                        'deassoc_events': row.get('deassoc_events', 0),
                        'ap_has_station': row.get('ap_has_station'),
                        'application_pending_packets': row.get('application_pending_packets', 0),
                        'application_submitted': row.get('application_submitted', 0),
                        **{key: row.get(key, 0) for key in ('application_expired', 'expired_late_received',
                            'application_retry_attempts', 'application_retry_submitted', 'application_send_errors')},
                        'roam_pending': row.get('roam_pending', False),
                        'reassociate_action': pid in controller.reassociate,
                        'generated_total': row.get('generated', 0), 'received_total': row.get('received', 0),
                        'generated_delta': delta.get('generated', 0), 'received_delta': delta.get('received', 0),
                        'mac_retries_total': row.get('data_mpdu_retries', 0),
                        'mac_failed_total': row.get('mac_failed', 0),
                        'mac_final_failed_total': row.get('mac_final_failed', 0),
                        'packet_cap_drops_total': row.get('packet_cap_drops', 0),
                        'packet_cap': row.get('packet_cap', 0),
                        'arp_dropped_total': row.get('arp_dropped', 0),
                        'ip_dropped_total': row.get('ip_dropped', 0),
                        'queue_expired_total': row.get('queue_expired', 0),
                        'queue_dropped_total': row.get('queue_dropped', 0),
                        'queue_packets': row.get('mac_queue_packets'),
                        'sinr_samples_delta': delta.get('sinr_samples', 0),
                        'mean_sinr_linear_tick': (delta.get('sinr_sum_linear', 0.) /
                                                  delta.get('sinr_samples', 1)
                                                  if delta.get('sinr_samples', 0) else None),
                        'rx_signal_dbm_sum_delta': delta.get('rx_signal_dbm_sum', 0.),
                        'tx_power_dbm': controller.power[pid],
                        'ris_code': controller.codes[ward.id],
                        'sampling_interval_s': controller.patient_sampling_interval(pid),
                        'battery_j': controller.ledger.battery[pid],
                    }, separators=(',', ':'), allow_nan=False) + '\n')
            batteries = list(controller.ledger.battery.values())
            gen_total = sum(int(r['generated']) for r in rows.values())
            rx_total = sum(int(r['received']) for r in rows.values())
            sim_s = now - 1.
            cum_aoi = {pid: float(r['aoi_integral_s2']) / max(sim_s, 1e-9) for pid, r in rows.items()}
            weights = {pid: WEIGHTS[PRIORITIES[sim.patients[pid].priority]] for pid in rows}
            weighted = sum(cum_aoi[p] * weights[p] for p in rows) / sum(weights.values())
            row = {'time_s': sim_s, 'wall_s': time.monotonic() - started, 'rss_mib': rss_mib(), 'ns3_rss_mib': child_rss_mib(),
                   'tick_generated': window['generated'], 'tick_received': window['received'],
                   'tick_pdr': window['pdr'], 'tick_weighted_aoi_s': window['priority_weighted_aoi_s'],
                   'shared_training_reward': controller.shared_reward,
                   'generated': gen_total, 'received': rx_total, 'pdr': rx_total / max(1, gen_total),
                   'weighted_aoi_s': weighted, 'mean_aoi_s': float(np.mean(list(cum_aoi.values()))),
                   'battery_mean_j': float(np.mean(batteries)), 'battery_min_j': float(np.min(batteries)),
                   'enabled_sensors': int(sum(controller.enabled.values())),
                   'energy_spent_total_j': controller.ledger.totals['spent_j'],
                   'energy_unserved_total_j': controller.ledger.totals['unserved_j'],
                   'mean_tx_dbm': float(np.mean(list(controller.power.values()))),
                   'events_dropped': sum(int(s.get('events_dropped', 0)) for s in hospital.values()),
                   'intervals_s': sorted(set(round(v, 6) for v in controller.intervals.values())),
                   'patient_sampling_intervals_s': sorted(set(round(controller.patient_sampling_interval(pid), 6)
                                                               for pid in rows)),
                   'codes': controller.action()['ris_codes']}
            with trace_path.open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(row, separators=(',', ':')) + '\n')
            controller.tick_rows += 1
            live = {'mode': 'persistent-ns3-controller-in-loop', 'controller': args.controller,
                    'sampling_profile': args.sampling_profile, 'time_s': sim_s,
                    'generated': gen_total, 'received': rx_total, 'pdr': row['pdr'],
                    # The command centre labels mean_aoi_s "Mean current AoI": give the current age;
                    # the time-averaged server AoI is mean_server_aoi_s.
                    'mean_aoi_s': float(np.mean([float(r['age_s']) for r in rows.values()])),
                    'mean_server_aoi_s': row['mean_aoi_s'], 'priority_weighted_aoi_s': weighted,
                    'maximum_aoi_s': max(float(r.get('peak_age_s', 0.)) for r in rows.values()),
                    'goodput_bps': rx_total * settings.network.packet_bits / max(sim_s, 1e-9),
                    'mac_failed_data_attempts': sum(int(s.get('mac_failed_data_attempts', 0)) for s in hospital.values()),
                    'mac_final_data_failures': sum(int(s.get('mac_final_data_failures', 0)) for s in hospital.values()),
                    'mean_rx_sinr_linear': None, 'channel_group': None, 'channel_groups': len(hospital),
                    'telemetry_scope': 'all channel groups at one shared ns-3 barrier',
                    'patient_metrics': [{'id': pid, 'current_age_s': float(r['age_s']), 'mean_aoi_s': cum_aoi[pid],
                                         'peak_aoi_s': float(r.get('peak_age_s', 0.)), 'offered': int(r['generated']),
                                         'received': int(r['received']),
                                         'ap_id': r.get('ap_id'),
                                         'ap_available': bool(r.get('ap_available', False)),
                                         'assoc_events': int(r.get('assoc_events', 0)),
                                         'deassoc_events': int(r.get('deassoc_events', 0)),
                                         'handover_confirmations': int(r.get('handover_confirmations', 0)),
                                         'handover_rejections': int(r.get('handover_rejections', 0)),
                                         'goodput_bps': int(r['received']) * settings.network.packet_bits / max(sim_s, 1e-9),
                                         'sinr_mean_linear': (float(r['sinr_sum_linear']) / int(r['sinr_samples'])
                                                              if int(r.get('sinr_samples', 0)) else None),
                                         'tx_power_dbm': float(r.get('tx_power_dbm', 0.)),
                                         'enabled': bool(r.get('enabled', 1))} for pid, r in rows.items()],
                    'battery_metrics': list(energy_rows.values()),
                    'events': [{**e, 'time_s': max(0., float(e.get('server_receive_s') or e.get('generation_s')) - 1.),
                                'generation_s': max(0., float(e['generation_s']) - 1.),
                                'bed': e.get('patient_id'), 'delivered': e['event'] == 'received'}
                               for s in hospital.values() for e in s.get('events', [])][-500:],
                    'energy_source': 'Python RF/rectenna/battery ledger; radio energy from ns-3 per-attempt counters',
                   # Charging duty is applied by the calibrated Python
                   # RF/rectenna ledger, not by an ns-3 RF transmitter.  Expose
                   # the per-ward action so downstream telemetry cannot imply
                   # that ns-3 itself simulated charger RF packets.
                   'control_action': {'intervals_s': row['intervals_s'],
                                      'patient_sampling_intervals_s': row['patient_sampling_intervals_s'],
                                      'codes': row['codes'],
                                      'patient_ap_association': {str(k): int(v)
                                                                  for k, v in controller.association_targets.items()},
                                      'charging_fraction': {str(k): float(v)
                                                            for k, v in controller.duty.items()},
                                      'charging_model': 'Python RF propagation + calibrated rectenna ledger'},
                    'state_reset_boundary': 'none: persistent ns-3 processes, MAC/association state kept'}
            if (controller.tick_rows % args.live_telemetry_every_ticks == 0 or
                    sim_s >= args.duration):
                atomic_json(live_path, live)
        return cache['action']

    initial_sampling = None
    initial_thresholds = None
    initial_cooldowns = None
    if args.sampling_profile in {'priority-config', 'priority-adaptive'}:
        initial_sampling = {pid: patient_sampling_interval(settings.network,
            sim.patients[pid].priority, 1., args.sampling_profile, args.interval)
            for pid in sim.patients}
    if args.sampling_profile == 'priority-adaptive' and settings.network.adaptive_sampling:
        initial_thresholds = {}
        initial_cooldowns = {}
        for pid, patient in sim.patients.items():
            controls = patient_sampling_controls(settings.network, patient.priority, 1.)
            initial_thresholds[pid] = controls['threshold_s']
            initial_cooldowns[pid] = controls['cooldown_s']
    payload = run_channel_plan('persistent', args.channels, args.propagation, dict(controller.codes), 'pi4', args.seed,
                               args.duration, args.interval, False, args.binary, settings, objective='minimax',
                               packet_event_dir=event_dir, association_mode='balanced',
                               inactive_patients={pid for pid, on in controller.enabled.items() if not on},
                               patient_sampling_intervals=initial_sampling,
                               patient_sampling_thresholds=initial_thresholds,
                               patient_sampling_cooldowns=initial_cooldowns,
                               control_callback=callback, control_interval=args.control_interval,
                               stagger_fraction=args.stagger_fraction,
                               server_arp_prefill=args.server_arp_prefill,
                               redundant_min_rx_dbm=args.rssi_floor_dbm + args.rssi_margin_db,
                               duplicate_icu=args.icu_redundancy == 'duplicate',
                               failover_icu=args.icu_redundancy == 'failover',
                               failover_no_delivery_timeout_s=args.failover_no_delivery_timeout)
    arp_prefill_states = {bool(channel.get('server_arp_prefilled', False))
                          for channel in payload['per_channel']}
    if len(arp_prefill_states) > 1:
        raise RuntimeError('ns-3 channel groups disagree about server ARP prefill state')
    server_arp_prefilled = next(iter(arp_prefill_states), False)
    # Close the ledger over the last partial interval (last tick -> stop = 1 + duration + 0.25 s).
    stop = 1. + args.duration + .25
    final_counters = {int(x['patient_id']): {**x, 'sinr_samples': 0, 'sinr_sum_linear': 0.}
                      for channel in payload['per_channel'] for x in channel['per_patient_radio']}
    tail_dt = stop - controller.last_time
    if tail_dt > 1e-9:
        tail = {pid: {k: float(final_counters[pid].get(k, 0.)) - float(controller.previous.get(pid, {}).get(k, 0.))
                      for k in COUNTERS if k not in ('sinr_samples', 'sinr_sum_linear')} | {'sinr_samples': 0., 'sinr_sum_linear': 0.}
                for pid in final_counters}
        for pid, delta in tail.items():
            ward = controller.ward_of[pid]
            controller.ledger.step(pid, tail_dt, delta, controller.codes[ward.id], controller.duty[ward.id], stop - 1.)
    wall = time.monotonic() - started
    # Final per-patient record from the end-of-run counters (stop = 1 + duration + 0.25 s).
    final = {int(x['patient_id']): x for channel in payload['per_channel'] for x in channel['per_patient_radio']}
    horizon = args.duration + .25
    per_patient = []
    for pid, x in sorted(final.items()):
        priority = PRIORITIES[sim.patients[pid].priority]
        per_patient.append({'patient_id': pid, 'ward': int(x['ward']), 'priority': priority,
                            'base_priority': PRIORITIES[controller.base_priority[pid]],
                            'generated': x['generated'], 'received': x['received'],
                            **{key: x.get(key, 0) for key in ('application_pending_packets', 'application_expired',
                                'expired_late_received', 'application_retry_attempts', 'application_retry_submitted',
                                'application_submitted', 'application_send_errors', 'packet_cap_drops',
                                'service_queue_dropped', 'service_superseded')},
                            'ap_index': x.get('ap_index'),
                            'assoc_events': x['assoc_events'], 'deassoc_events': x['deassoc_events'],
                            'handover_confirmations': x.get('handover_confirmations', 0),
                            'handover_rejections': x.get('handover_rejections', 0),
                            'duplicate_packets_suppressed': x.get('duplicate_packets_suppressed', 0),
                            'redundant_copies_submitted': x.get('redundant_copies_submitted', 0),
                            'failover_packets_submitted': x.get('failover_packets_submitted', 0),
                            'failover_switches': x.get('failover_switches', 0),
                            **{key: x.get(key, 0) for key in (
                                'primary_receipts', 'backup_receipts', 'primary_probe_submitted',
                                'primary_send_errors', 'backup_send_errors',
                                'primary_mac_failed', 'backup_mac_failed',
                                'primary_mac_final_failed', 'backup_mac_final_failed',
                                'primary_data_mpdu_tx', 'backup_data_mpdu_tx',
                                'primary_data_mpdu_retries', 'backup_data_mpdu_retries',
                                'primary_tx_power_ratio_sum', 'backup_tx_power_ratio_sum',
                                'backup_reselections', 'backup_assoc_events')},
                            'primary_phy_tx_power_dbm': x.get('primary_phy_tx_power_dbm'),
                            'backup_phy_tx_power_dbm': x.get('backup_phy_tx_power_dbm'),
                            'primary_phy_state_s': x.get('primary_phy_state_s'),
                            'backup_phy_state_s': x.get('backup_phy_state_s'),
                            'failover_active_at_end': x.get('failover_active_at_end', False),
                            'primary_associated_at_end': x.get('primary_associated_at_end', False),
                            'backup_associated_at_end': x.get('backup_associated_at_end', False),
                            'pdr': x['received'] / max(1, x['generated']),
                            'mean_aoi_s': x['aoi_integral_s2'] / horizon, 'peak_aoi_s': x['peak_age_s'],
                            'data_mpdu_tx': x['data_mpdu_tx'], 'retries': x['data_mpdu_retries'],
                            'mean_tx_power_ratio': x['tx_power_ratio_sum'] / max(1, x['data_mpdu_tx']),
                            'mac_final_failed': x['mac_final_failed'], 'queue_expired': x['queue_expired'],
                            'queue_dropped': x['queue_dropped'], 'arp_dropped': x.get('arp_dropped'),
                            'ip_dropped': x.get('ip_dropped'), 'forced_reassociations': x.get('forced_reassociations'),
                            'assoc_events': x['assoc_events'],
                            'deassoc_events': x['deassoc_events'],
                            'battery_final_j': controller.ledger.battery[pid],
                            'battery_min_j': controller.ledger.min_battery[pid],
                            'energy_totals_j': dict(controller.ledger.patient_totals[pid]),
                            'battery_capacity_j': settings.network.battery_capacity_j,
                            'first_below_cold_start_s': controller.ledger.first_below_cold.get(pid)})
    sinr = {int(x['patient_id']): x for channel in payload['per_channel'] for x in channel['per_patient_sinr']}
    for row in per_patient:
        row['mean_sinr_linear'] = sinr.get(row['patient_id'], {}).get('mean_linear')
        row['sinr_samples'] = sinr.get(row['patient_id'], {}).get('samples', 0)
        row['rx_signal_dbm_at_nominal_power'] = controller.rssi_nominal.get(row['patient_id'])
        row['final_tx_power_dbm'] = controller.power[row['patient_id']]
    gen = sum(r['generated'] for r in per_patient); rx = sum(r['received'] for r in per_patient)
    weights = [WEIGHTS[r['priority']] for r in per_patient]
    totals = controller.ledger.totals
    result = {
        'mode': 'persistent-ns3-hospital-concurrent', 'controller': args.controller,
        'sampling_profile': args.sampling_profile, 'reward_profile': args.reward_profile,
        'shared_reward_final': controller.shared_reward, 'seed': args.seed,
        'adaptive_pending_expiry': settings.network.adaptive_pending_expiry,
        'pending_deadlines_s': list(settings.network.deadlines_s),
        'config': str(args.config.resolve()), 'duration_s': args.duration, 'base_interval_s': args.interval,
        'control_interval_s': args.control_interval, 'channel_groups': len(payload['per_channel']),
        'ris_policy': args.ris_policy, 'ris_code': args.ris_code,
        'ns3_attributes': list(args.ns3_attribute), 'beacon_loss_trigger': args.beacon_loss_trigger,
        'server_arp_prefilled': server_arp_prefilled,
        'tpc': args.tpc, 'tpc_rule': args.tpc_rule, 'rssi_floor_dbm': args.rssi_floor_dbm,
        'rssi_margin_db': args.rssi_margin_db, 'tx_target_sinr_linear': settings.network.tx_target_sinr, 'charger': args.charger,
        'checkpoint': str(args.checkpoint.resolve()) if args.checkpoint else None,
        'ticks': controller.tick_rows, 'watchdog_ticks': args.watchdog_ticks,
        'mahdrl_association': args.mahdrl_association,
        'mahdrl_packet_caps': args.mahdrl_packet_caps,
        'mahdrl_rate_allocation': args.mahdrl_rate_allocation,
        'mahdrl_service_allocation': args.mahdrl_service_allocation,
        'mahdrl_ap_activation': args.mahdrl_ap_activation,
        'ap_activation_safety_overrides': controller.ap_activation_overrides,
        'orphaned_mpdu_releases': sum(c.get('orphaned_mpdu_releases', 0) for c in payload['per_channel']),
        'pending_ba_unblocks': sum(c.get('pending_ba_unblocks', 0) for c in payload['per_channel']),
        'missing_ba_delba_responses': sum(c.get('missing_ba_delba_responses', 0) for c in payload['per_channel']),
        'watchdog_reassociations': controller.watchdog_actions,
        'association_consistency_repairs': controller.association_repairs,
        'controller_ticks_per_group': [c['controller_ticks'] for c in payload['per_channel']],
        'generated': gen, 'received': rx, 'pdr': rx / max(1, gen),
        'mean_aoi_s': float(np.mean([r['mean_aoi_s'] for r in per_patient])),
        'priority_weighted_aoi_s': float(sum(r['mean_aoi_s'] * w for r, w in zip(per_patient, weights)) / sum(weights)),
        'maximum_peak_aoi_s': max(r['peak_aoi_s'] for r in per_patient),
        'worst_patient_pdr': min(r['pdr'] for r in per_patient),
        'mac_failed_attempts_all_frames': payload['mac_failed_data_attempts'],
        'mac_final_failures': payload['mac_final_data_failures'],
        'assoc_events': sum(r['assoc_events'] for r in per_patient),
        'deassoc_events': sum(r['deassoc_events'] for r in per_patient),
        'duplicate_packets_suppressed': sum(r['duplicate_packets_suppressed'] for r in per_patient),
        'redundant_copies_submitted': sum(r['redundant_copies_submitted'] for r in per_patient),
        'failover_packets_submitted': sum(r['failover_packets_submitted'] for r in per_patient),
        'failover_switches': sum(r['failover_switches'] for r in per_patient),
        'mean_tx_power_ratio': float(np.mean([r['mean_tx_power_ratio'] for r in per_patient])),
        'energy': {**totals, 'residual_j': controller.ledger.residual_j(),
                   'battery_initial_total_j': controller.ledger.initial_total,
                   'battery_final_total_j': sum(controller.ledger.battery.values()),
                   'battery_final_min_j': min(controller.ledger.battery.values()),
                   'battery_final_mean_j': float(np.mean(list(controller.ledger.battery.values()))),
                   'battery_min_ever_j': min(controller.ledger.min_battery.values()),
                   'patients_below_cold_start': len(controller.ledger.first_below_cold),
                   'radio_data_energy_per_received_packet_uj': 1e6 * totals['radio_data_j'] / max(1, rx),
                   'sensor_energy_per_received_packet_uj': 1e6 * totals['spent_j'] / max(1, rx)},
        'dynamic_scenario': (None if controller.dynamics is None else {
            'shadowing_std_db': settings.network.dynamic_shadowing_std_db,
            'shadowing_tau_s': settings.network.dynamic_shadowing_tau_s,
            'update_s': settings.network.dynamic_update_s,
            'ap_failure_rate_per_s': settings.network.dynamic_ap_failure_rate_per_s,
            'ap_repair_s': list(settings.network.dynamic_ap_repair_s),
            'escalation_rate_per_s': settings.network.dynamic_escalation_rate_per_s,
            'escalation_s': list(settings.network.dynamic_escalation_s),
            'nakagami_m': settings.network.dynamic_nakagami_m,
            'ap_failure_events': controller.dynamics.failure_events,
            'escalation_events': controller.dynamics.escalation_events}),
        'ap_changes': dict(controller.ap_changes),
        'association_diagnostics': dict(controller.association_diagnostics),
        'residence_guard': args.residence_guard, 'ris_association_aware': args.ris_association_aware,
        'ap_change_log': controller.ap_change_log,
        'final_ris_codes': {str(k): int(v) for k, v in controller.codes.items()},
        'final_intervals_s': {str(k): v for k, v in controller.intervals.items()},
        'final_sampling_scales': {str(k): v for k, v in controller.sampling_scales.items()},
        'final_patient_sampling_intervals_s': {str(pid): controller.patient_sampling_interval(pid)
                                                for pid in controller.sim.patients},
        'wall_s': wall, 'python_cpu_s': time.process_time() - cpu0,
        'python_peak_rss_mib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        'ns3_children_cpu_s': resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
                              + resource.getrusage(resource.RUSAGE_CHILDREN).ru_stime,
        'ns3_children_peak_rss_mib': resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024,
        'simulated_s_per_wall_s': args.duration / wall,
        'tick_trace': str(trace_path), 'live_telemetry': str(live_path),
        'packet_event_csv': [c.get('packet_events_csv') for c in payload['per_channel']] if event_dir else [],
        'patient_trace': str(patient_trace_path.resolve()),
        'evidence_boundary': 'ns-3: packets, MAC, association, data-frame SINR, transmit power used; '
                             'Python model: RF harvest, ngspice-calibrated rectenna, battery; no hardware',
        'per_patient': per_patient}
    if event_dir:
        priority_by_patient = {pid: PRIORITIES[patient.priority] for pid, patient in sim.patients.items()}
        deadline_by_priority = {PRIORITIES[index]: float(value)
                                for index, value in enumerate(settings.network.deadlines_s)}
        deadline_result = analyze_packet_events(
            result['packet_event_csv'], priority_by_patient, deadline_by_priority, stop)
        result['deadline_validation'] = deadline_result
        result['deadline_validation_path'] = str(out.with_suffix('.deadlines.json'))
        atomic_json(out.with_suffix('.deadlines.json'), deadline_result)
    atomic_json(out, result)
    print(json.dumps({k: result[k] for k in ('controller', 'seed', 'pdr', 'priority_weighted_aoi_s', 'ticks',
                                             'wall_s', 'simulated_s_per_wall_s')} |
                     {'battery_final_min_j': result['energy']['battery_final_min_j'],
                      'residual_j': result['energy']['residual_j']}))
    return out


if __name__ == '__main__':
    import signal
    # SIGTERM -> SystemExit so the adapter's cleanup (and child termination) runs.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
